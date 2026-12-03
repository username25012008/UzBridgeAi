import json
from fastapi import WebSocket


class Hub:
    def __init__(self) -> None:
        self.clients: dict[WebSocket, dict[str, str | None]] = {}

    async def connect(self, ws: WebSocket, user_id: str | None = None, role: str | None = None) -> None:
        await ws.accept()
        self.clients[ws] = {"user_id": user_id, "role": role}

    def disconnect(self, ws: WebSocket) -> None:
        self.clients.pop(ws, None)

    async def emit(
        self,
        event: str,
        data: dict,
        target_roles: tuple[str, ...] | None = None,
        target_user_ids: tuple[str, ...] | None = None,
    ) -> None:
        message = json.dumps({"event": event, "data": data}, default=str)
        dead: list[WebSocket] = []
        for ws, meta in list(self.clients.items()):
            role = meta.get("role")
            uid = meta.get("user_id")
            if target_user_ids and uid and uid not in target_user_ids:
                continue
            if target_roles and role and role not in target_roles:
                continue
            try:
                await ws.send_text(message)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.clients.pop(ws, None)


hub = Hub()
