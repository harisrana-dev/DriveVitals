"""Each company gets its own live simulation and WebSocket stream."""

import asyncio

from sqlalchemy import func, select

from backend.api.live_fleets import CompanyFleetSupervisor
from backend.api.websocket.alerts import alerts_queue
from backend.api.websocket.dashboard import snapshot_queue
from backend.api.websocket.manager import WebSocketManager
from backend.api.websocket.trips import trips_queue
from backend.db.company_fleet import company_fleet_session
from backend.db.models.telemetry_sample import TelemetrySample
from backend.db.models.trip import Trip
from backend.db.session import engine
from tests.api.conftest import test_session_factory as db_session_factory
from tests.api.test_company_access import companies  # noqa: F401  (fixture)


class FakeSocket:
    def __init__(self):
        self.received = []

    async def accept(self):
        pass

    async def send_json(self, message):
        self.received.append(message)


async def test_broadcast_reaches_only_the_owning_company():
    manager = WebSocketManager()
    atlas, beacon = FakeSocket(), FakeSocket()
    await manager.connect(atlas, "atlas")
    await manager.connect(beacon, "beacon")

    await manager.broadcast({"n": 1}, "atlas")

    assert atlas.received == [{"n": 1}]
    assert beacon.received == []


def _drain(queue):
    items = []
    while not queue.empty():
        items.append(queue.get_nowait())
        queue.task_done()
    return items


async def _eventually(check, timeout=10.0):
    async with asyncio.timeout(timeout):
        while not await check():
            await asyncio.sleep(0.05)


def _vehicle(suffix):
    return {
        "registration_number": f"LIVE-{suffix}",
        "vin": f"VIN-LIVE-{suffix}",
        "manufacturer": "Example",
        "model": "Delivery truck",
        "year": 2024,
    }


async def test_company_vehicles_stream_live_into_their_own_fleet(companies):  # noqa: F811
    platform, atlas_id, beacon_id = companies
    atlas = await platform.login_as("Atlas")
    first = await atlas.request("POST", "/vehicles", 201, json=_vehicle("1"))
    for queue in (snapshot_queue, trips_queue, alerts_queue):
        _drain(queue)

    supervisor = CompanyFleetSupervisor(tick_seconds=0.1)

    async def trips_by_vehicle():
        async with company_fleet_session(atlas_id) as session:
            rows = await session.execute(select(Trip.vehicle_id, Trip.status))
            return dict(rows.tuples().all())

    async def sampled(vehicle_id):
        async with company_fleet_session(atlas_id) as session:
            return await session.scalar(
                select(func.count())
                .select_from(TelemetrySample)
                .where(TelemetrySample.vehicle_id == vehicle_id)
            ) > 0

    try:
        await supervisor.sync()
        await _eventually(lambda: sampled(first["vehicle_id"]))

        # A vehicle registered mid-run joins without aborting trips in flight.
        second = await atlas.request("POST", "/vehicles", 201, json=_vehicle("2"))
        await supervisor.sync()
        await _eventually(lambda: sampled(second["vehicle_id"]))

        assert await trips_by_vehicle() == {
            first["vehicle_id"]: "in_progress",
            second["vehicle_id"]: "in_progress",
        }
    finally:
        await supervisor.shutdown()

    published = _drain(snapshot_queue) + _drain(trips_queue) + _drain(alerts_queue)
    assert published
    assert {company_id for company_id, _ in published} == {atlas_id}

    # Nothing leaked into the other company or the shared legacy fleet.
    for session_factory in (lambda: company_fleet_session(beacon_id), db_session_factory):
        async with session_factory() as session:
            leaked = await session.scalar(
                select(func.count())
                .select_from(TelemetrySample)
                .where(TelemetrySample.vehicle_id.in_(
                    [first["vehicle_id"], second["vehicle_id"]]
                ))
            )
            assert leaked == 0

    await engine.dispose()
