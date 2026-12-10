import asyncio

from dataclasses import asdict

from fastapi import (
    APIRouter,
    WebSocket,
    WebSocketDisconnect,
)

from backend.api.dependencies import (
    websocket_manager,
)

from backend.api.websocket.security import (
    WS_AUTH_REJECT_CODE,
    WS_AUTH_REJECT_REASON,
    authenticate_ws,
    receive_until_session_ends,
)

from backend.dashboard.schemas.dashboard_payload import (
    DashboardSnapshot,
)

from backend.db.session import (
    async_session_factory,
)


router = APIRouter()


snapshot_queue: asyncio.Queue[
    tuple[str, DashboardSnapshot]
] = asyncio.Queue()


def _to_iso(value) -> str | None:
    if value is None:
        return None
    return value.isoformat()


def _serialize(
    snapshot: DashboardSnapshot,
) -> dict:
    data = asdict(snapshot)
    data["timestamp"] = _to_iso(
        snapshot.timestamp
    )
    for v in data["vehicles"]:
        v["last_updated_at"] = _to_iso(
            v["last_updated_at"]
        )
        v["trip_started_at"] = _to_iso(
            v["trip_started_at"]
        )
    return data




async def snapshot_worker() -> None:
    """
    Broadcast frontend-ready dashboard snapshots.
    """

    while True:

        company_id, dashboard_snapshot = await (
            snapshot_queue.get()
        )

        try:

            payload = {
                "type": "dashboard_snapshot",
                "data": _serialize(
                    dashboard_snapshot
                ),
            }

            await websocket_manager.broadcast(
                payload,
                company_id,
            )

        finally:

            snapshot_queue.task_done()


@router.websocket(
    "/ws/dashboard"
)
async def dashboard_websocket(
    websocket: WebSocket,
) -> None:

    # Authenticate with a short-lived DB session and release it before the
    # long-lived receive loop. See trips.py for the rationale.
    async with async_session_factory() as session:
        user = await authenticate_ws(
            websocket,
            session,
        )

    if user is None:

        await websocket.close(
            code=WS_AUTH_REJECT_CODE,
            reason=WS_AUTH_REJECT_REASON,
        )

        return

    await (
        websocket_manager.connect(
            websocket,
            user.company_id,
        )
    )

    print(
        "Dashboard connected"
    )

    try:

        await receive_until_session_ends(websocket)

    except WebSocketDisconnect:
        pass

    finally:

        websocket_manager.disconnect(
            websocket
        )

        print(
            "Dashboard disconnected"
        )