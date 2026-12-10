import asyncio
import os

from contextlib import asynccontextmanager

from fastapi import (
    FastAPI,
)

from fastapi.middleware.cors import (
    CORSMiddleware,
)

from backend.application.runtime import (
    DriveVitalsRuntime,
)

from backend.api.websocket.dashboard import (
    router as dashboard_router,
    snapshot_queue,
    snapshot_worker,
)

from backend.api.websocket.trips import (
    router as trips_router,
    trips_queue,
    trips_worker,
)

from backend.api.websocket.alerts import (
    router as alerts_router,
    alerts_queue,
    alerts_worker,
)

from backend.api.v1 import (
    api_router,
)

from backend.api.live_fleets import (
    CompanyFleetSupervisor,
    connect_live_publishers,
)

from backend.api.simulation_state import (
    init_simulation_controller,
    simulation_controller,
)

from backend.api.v1.services.admin_bootstrap import (
    AdminBootstrapConfigError,
    bootstrap_admin,
)

from backend.api.v1.services.digital_twin_service import (
    DigitalTwinService,
)

from backend.db.repositories import (
    AssignmentRepository,
    DriverRepository,
    RouteRepository,
    ScenarioRepository,
    VehicleRepository,
)

from backend.db.persistence_service import (
    PersistenceService,
)

from backend.db.models.company import (
    LEGACY_COMPANY_ID,
)

from backend.db.session import (
    async_session_factory,
)

persistence_service = PersistenceService()

runtime = (
    DriveVitalsRuntime(
        persistence_service=persistence_service
    )
)

simulation_controller = init_simulation_controller(runtime)

snapshot_worker_task: asyncio.Task | None = None

trips_worker_task: asyncio.Task | None = None

alerts_worker_task: asyncio.Task | None = None


@asynccontextmanager
async def lifespan(
    app: FastAPI,
):

    global snapshot_worker_task
    global trips_worker_task
    global alerts_worker_task

    # --------------------------------------------------------------
    # Provision the first platform administrator from deployment configuration.
    # --------------------------------------------------------------

    try:
        async with async_session_factory() as session:
            result = await bootstrap_admin(session)
        if result.created and result.email:
            print(
                f"Bootstrap admin created: {result.email}"
            )
        elif result.reason == "bootstrap_email_in_use":
            print("Set BOOTSTRAP_ADMIN_EMAIL to a dedicated address to provision a super admin.")
    except AdminBootstrapConfigError as exc:
        print(
            "Admin bootstrap configuration error: "
            f"{exc}"
        )
        raise

    # --------------------------------------------------------------
    # Publish the legacy fleet's live output to its WebSocket clients
    # --------------------------------------------------------------

    snapshot_publisher = connect_live_publishers(
        runtime,
        LEGACY_COMPANY_ID,
    )

    # --------------------------------------------------------------
    # Reconcile legacy duplicate pending maintenance records. Safe to
    # run on every boot: it only removes exact duplicate pending
    # projections per (vehicle_id, maintenance_type).
    # --------------------------------------------------------------

    try:
        await persistence_service.reconcile_maintenance_duplicates()
    except Exception:
        print(
            "Maintenance reconciliation failed at startup"
        )

    # --------------------------------------------------------------
    # Start background workers
    # --------------------------------------------------------------

    snapshot_worker_task = (
        asyncio.create_task(
            snapshot_worker()
        )
    )

    trips_worker_task = (
        asyncio.create_task(
            trips_worker()
        )
    )

    alerts_worker_task = (
        asyncio.create_task(
            alerts_worker()
        )
    )

    # --------------------------------------------------------------
    # Start DriveVitals runtime (default fleet, auto-start preserved.
    # The SimulationController owns the run task so a scenario launch can
    # stop and replace it.)
    # --------------------------------------------------------------

    await simulation_controller.start_default()

    # --------------------------------------------------------------
    # Simulate every other company's fleet.
    # --------------------------------------------------------------

    company_fleets = CompanyFleetSupervisor()
    company_fleets_task = asyncio.create_task(
        company_fleets.run()
    )

    print("DriveVitals runtime started")

    yield

    company_fleets_task.cancel()
    try:
        await company_fleets_task
    except asyncio.CancelledError:
        pass
    await company_fleets.shutdown()

    # --------------------------------------------------------------
    # Stop DriveVitals runtime
    # --------------------------------------------------------------

    simulation_controller.shutdown()

    # Mark any scenario/run still flagged "running" as stopped so the
    # persisted Digital Twin lifecycle tracks reality.
    try:
        async with async_session_factory() as session:
            svc = DigitalTwinService(
                session,
                DriverRepository(session),
                VehicleRepository(session),
                RouteRepository(session),
                AssignmentRepository(session),
                ScenarioRepository(session),
                controller=simulation_controller,
            )
            await svc.complete_active_runs()
    except Exception:
        print("Digital Twin run completion failed at shutdown")

    # --------------------------------------------------------------
    # Stop background workers
    # --------------------------------------------------------------

    if snapshot_worker_task is not None:

        snapshot_worker_task.cancel()

        try:

            await snapshot_worker_task

        except asyncio.CancelledError:

            pass

    if trips_worker_task is not None:

        trips_worker_task.cancel()

        try:

            await trips_worker_task

        except asyncio.CancelledError:

            pass

    if alerts_worker_task is not None:

        alerts_worker_task.cancel()

        try:

            await alerts_worker_task

        except asyncio.CancelledError:

            pass

    # --------------------------------------------------------------
    # Unsubscribe dashboard publisher
    # --------------------------------------------------------------

    runtime.snapshot_stream.unsubscribe(
        snapshot_publisher
    )

    print("DriveVitals runtime stopped")


app = FastAPI(
    title="DriveVitals API",
    lifespan=lifespan,
)

# Comma-separated list of allowed browser origins. Defaults to the
# Dockerized Vite dev server on its standard port.
cors_origins = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ORIGINS", "http://localhost:5173"
    ).split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=False,
    allow_methods=[
        "GET",
        "POST",
        "PUT",
        "PATCH",
        "DELETE",
        "OPTIONS",
    ],
    allow_headers=[
        "*",
    ],
)


app.include_router(
    dashboard_router
)

app.include_router(
    trips_router
)

app.include_router(
    alerts_router
)

app.include_router(
    api_router
)


@app.get("/")
async def root() -> dict:

    return {
        "name": "DriveVitals",
        "status": "running",
    }
