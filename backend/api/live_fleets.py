"""Live simulation and WebSocket publishing, one fleet per company.

The legacy fleet is simulated by the runtime ``api/main.py`` owns. Every
other company gets its own runtime from :class:`CompanyFleetSupervisor`,
reading and writing only that company's schema and publishing only to that
company's WebSocket clients.

Companies have no way to define drivers or routes yet, so each registered
vehicle is paired with a simulated driver and one of the default routes.
"""

import asyncio
import logging
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import select

from backend.api.websocket.alerts import alerts_queue
from backend.api.websocket.dashboard import snapshot_queue
from backend.api.websocket.snapshot_publisher import DashboardSnapshotPublisher
from backend.api.websocket.trip_publisher import TripSnapshotPublisher
from backend.api.websocket.trips import trips_queue
from backend.application.runtime import DriveVitalsRuntime
from backend.application.simulation_controller import SimulationController
from backend.db.company_fleet import company_fleet_session
from backend.db.models.company import LEGACY_COMPANY_ID, Company
from backend.db.models.vehicle import Vehicle
from backend.db.persistence_service import PersistenceService
from backend.db.repositories import DriverRepository
from backend.db.session import async_session_factory
from backend.fleet.config.fleet_factory import FleetConfiguration, FleetFactory
from backend.fleet.models.assignment import Assignment
from backend.fleet.models.driver import BehaviorProfile, Driver
from backend.fleet.models.vehicle import Vehicle as FleetVehicle
from backend.trips.services.trip_builder import TripBuilder
from backend.trips.store.trip_store import TripStore

logger = logging.getLogger(__name__)


class CompanyQueue:
    """Tags everything put on a shared broadcast queue with its company."""

    def __init__(self, queue: asyncio.Queue, company_id: str) -> None:
        self._queue = queue
        self._company_id = company_id

    def put_nowait(self, item) -> None:
        self._queue.put_nowait((self._company_id, item))


def connect_live_publishers(
    runtime: DriveVitalsRuntime,
    company_id: str,
) -> DashboardSnapshotPublisher:
    """Route a runtime's live output to one company's WebSocket clients.

    Must be called before the runtime first runs. Returns the dashboard
    subscriber so the caller can unsubscribe it.
    """
    dashboard_queue = CompanyQueue(snapshot_queue, company_id)

    if runtime.persistence_service is not None:
        runtime.persistence_service.set_alert_event_callback(
            CompanyQueue(alerts_queue, company_id).put_nowait
        )

    snapshot_publisher = DashboardSnapshotPublisher(
        queue=dashboard_queue,
        builder=runtime.dashboard_builder,
    )
    runtime.snapshot_stream.subscribe(snapshot_publisher)

    trip_publisher = TripSnapshotPublisher(
        queue=CompanyQueue(trips_queue, company_id),
        builder=TripBuilder(),
        store=TripStore(),
    )

    def _trip_flush(summary, context, runtime_state, all_events, trip) -> None:
        trip_publisher.publish(
            summary, context, runtime_state, all_events, trip
        )
        # Re-label the completed vehicle as TRIP COMPLETED so the frontend
        # can render the ACTIVE -> TRIP COMPLETED -> OFFLINE lifecycle.
        snapshot = runtime.dashboard_builder.mark_trip_completed(
            vehicle_id=summary.vehicle_id,
            completed_at=datetime.now(timezone.utc),
        )
        if snapshot is not None:
            dashboard_queue.put_nowait(snapshot)

    def _trip_update(snapshots, now) -> None:
        trip_publisher.publish_active(snapshots, timestamp=now)

    runtime.set_trip_flush_callback(_trip_flush)
    runtime.set_trip_update_callback(_trip_update)

    return snapshot_publisher


@dataclass
class _CompanyFleet:
    runtime: DriveVitalsRuntime
    controller: SimulationController
    vehicle_ids: set[str]


class CompanyFleetSupervisor:
    """Keeps one simulation running per company that has active vehicles.

    Polls for newly registered vehicles and adds them to the company's
    simulation. As with the legacy fleet, a run ends once every trip has
    completed; registering another vehicle (or restarting the server)
    starts a new one.
    """

    def __init__(
        self,
        interval_seconds: float = 5.0,
        tick_seconds: float = 1.0,
    ) -> None:
        self._interval_seconds = interval_seconds
        self._tick_seconds = tick_seconds
        self._fleets: dict[str, _CompanyFleet] = {}

    async def run(self) -> None:
        while True:
            try:
                await self.sync()
            except Exception:
                logger.exception("Company fleet sync failed")
            await asyncio.sleep(self._interval_seconds)

    async def sync(self) -> None:
        async with async_session_factory() as session:
            company_ids = (await session.scalars(
                select(Company.company_id)
                .where(Company.company_id != LEGACY_COMPANY_ID)
            )).all()

        for company_id in company_ids:
            # One broken company must not stop the others from updating.
            try:
                await self._sync_company(company_id)
            except Exception:
                logger.exception("Fleet sync failed for company %s", company_id)

    async def shutdown(self) -> None:
        for fleet in self._fleets.values():
            await fleet.controller.stop()
        self._fleets.clear()

    async def _sync_company(self, company_id: str) -> None:
        async with company_fleet_session(company_id) as session:
            vehicles = (await session.scalars(
                select(Vehicle)
                .where(Vehicle.status == "active")
                .order_by(Vehicle.created_at, Vehicle.vehicle_id)
            )).all()

        fleet = self._fleets.get(company_id)
        known = fleet.vehicle_ids if fleet else set()
        added = [v for v in vehicles if v.vehicle_id not in known]

        if not added:
            return

        if fleet is not None and fleet.controller.running:
            if not fleet.runtime.streaming:
                return  # still starting up; pick these up next time
            await fleet.runtime.join_fleet(
                await self._build_config(company_id, added)
            )
            fleet.vehicle_ids.update(v.vehicle_id for v in added)
            # The last trip may have finished while the vehicles were
            # being added, in which case start a fresh run below.
            if fleet.controller.running:
                return

        config = await self._build_config(company_id, vehicles)

        if fleet is None:
            runtime = DriveVitalsRuntime(
                tick_seconds=self._tick_seconds,
                persistence_service=PersistenceService(
                    lambda: company_fleet_session(company_id)
                ),
            )
            connect_live_publishers(runtime, company_id)
            fleet = _CompanyFleet(runtime, SimulationController(runtime), set())

        await fleet.controller.stop()
        fleet.runtime.configure_fleet(config)
        await fleet.controller.start_default()

        fleet.vehicle_ids = {v.vehicle_id for v in vehicles}
        self._fleets[company_id] = fleet

    async def _build_config(
        self,
        company_id: str,
        vehicles: list[Vehicle],
    ) -> FleetConfiguration:
        default_routes = FleetFactory.from_config().routes
        profiles = list(BehaviorProfile)
        drivers, routes, assignments = [], {}, []

        async with company_fleet_session(company_id) as session:
            repository = DriverRepository(session)
            for vehicle in vehicles:
                # Derived from the vehicle so restarts reuse the same driver.
                key = uuid.uuid5(uuid.NAMESPACE_OID, vehicle.vehicle_id)
                driver = await repository.get(str(key))
                if driver is None:
                    driver = await repository.create(
                        str(key),
                        "Simulated",
                        f"Driver {vehicle.registration_number}"[:50],
                        license_number=f"SIM-{key.hex[:26]}",
                        behavior_profile=profiles[key.int % len(profiles)].value,
                    )
                route = default_routes[key.int % len(default_routes)]

                drivers.append(Driver(
                    driver_id=driver.driver_id,
                    name=f"{driver.first_name} {driver.last_name}",
                    behavior_profile=BehaviorProfile(driver.behavior_profile),
                ))
                routes[route.route_id] = route
                assignments.append(Assignment(
                    assignment_id=str(key),
                    driver_id=driver.driver_id,
                    vehicle_id=vehicle.vehicle_id,
                    route_id=route.route_id,
                ))
            await session.commit()

        return FleetConfiguration(
            vehicles=[
                FleetVehicle(
                    vehicle_id=v.vehicle_id,
                    make=v.manufacturer,
                    model=v.model,
                    year=v.year,
                    fuel_efficiency_factor=v.fuel_efficiency_factor,
                    acceleration_response=v.acceleration_response,
                    tank_capacity_liters=v.tank_capacity_liters,
                    display_name=v.display_name,
                )
                for v in vehicles
            ],
            drivers=drivers,
            routes=list(routes.values()),
            assignments=assignments,
        )
