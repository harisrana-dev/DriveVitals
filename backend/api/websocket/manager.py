from fastapi import WebSocket


class WebSocketManager:
    """
    Manages active WebSocket connections.

    Responsible for:
        - accepting connections
        - removing disconnected clients
        - delivering messages to one company's clients

    Every connection belongs to exactly one company and only ever
    receives that company's messages.
    """

    def __init__(self) -> None:
        self._connections: dict[WebSocket, str] = {}

    async def connect(
        self,
        websocket: WebSocket,
        company_id: str,
    ) -> None:
        await websocket.accept()

        self._connections[websocket] = company_id

    def disconnect(
        self,
        websocket: WebSocket,
    ) -> None:
        self._connections.pop(websocket, None)

    async def broadcast(
        self,
        message: dict,
        company_id: str,
    ) -> None:
        # Snapshot the recipients: clients can connect or disconnect
        # while a send is awaiting.
        recipients = [
            websocket
            for websocket, owner in self._connections.items()
            if owner == company_id
        ]

        for websocket in recipients:

            try:

                await websocket.send_json(
                    message
                )

            except Exception:

                self.disconnect(
                    websocket
                )

    @property
    def connection_count(
        self,
    ) -> int:
        return len(
            self._connections
        )
