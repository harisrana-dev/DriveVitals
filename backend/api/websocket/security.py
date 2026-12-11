import asyncio

from fastapi import WebSocket
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.security import authenticate_session
from backend.db.models.user import User
from backend.db.session import async_session_factory

WS_AUTH_REJECT_CODE = 4401
WS_AUTH_REJECT_REASON = (
    "Unauthenticated: missing, invalid or expired session token"
)


async def authenticate_ws(
    websocket: WebSocket,
    session: AsyncSession,
) -> User | None:
    """Resolve the authenticated user from a WebSocket ``?token=`` query.

    This is a read-only helper: it never raises or closes the socket itself
    so the caller decides how to react. It returns ``None`` when no token is
    present, when the token is invalid/expired/revoked, or when the owning
    user is missing or inactive.
    """
    token = websocket.query_params.get("token")
    user = await authenticate_session(session, token)
    if user is None or user.company_id is None or user.role == "truck":
        return None
    return user


async def receive_until_session_ends(websocket: WebSocket) -> None:
    """Recheck authorization for established fleet streams."""
    recheck_seconds = 15
    loop = asyncio.get_running_loop()
    deadline = loop.time() + recheck_seconds
    while True:
        try:
            await asyncio.wait_for(websocket.receive_text(), max(0, deadline - loop.time()))
        except TimeoutError:
            pass
        if loop.time() < deadline:
            continue
        async with async_session_factory() as session:
            user = await authenticate_ws(websocket, session)
        if user is None:
            await websocket.close(code=WS_AUTH_REJECT_CODE, reason=WS_AUTH_REJECT_REASON)
            return
        deadline = loop.time() + recheck_seconds
