"""面向团队成员手机 App 的 WebSocket 连接管理与实时消息推送中心。"""

from typing import Any, Dict, List, Set
from fastapi import WebSocket


class ConnectionManager:
    """支持同一成员多设备在线，也支持向所有在线团队成员广播新消息/状态变更。"""

    def __init__(self) -> None:
        self._connections: Dict[str, Set[WebSocket]] = {}

    async def connect(self, member_id: str, websocket: WebSocket) -> None:
        await websocket.accept()
        self._connections.setdefault(member_id, set()).add(websocket)

    def disconnect(self, member_id: str, websocket: WebSocket) -> None:
        conns = self._connections.get(member_id)
        if not conns:
            return
        conns.discard(websocket)
        if not conns:
            self._connections.pop(member_id, None)

    def online_member_ids(self) -> List[str]:
        return list(self._connections.keys())

    async def send_to_member(self, member_id: str, payload: Dict[str, Any]) -> int:
        """向指定成员的所有在线终端推送事件，返回成功送达的连接数。"""
        conns = list(self._connections.get(member_id, ()))
        delivered = 0
        dead: List[WebSocket] = []
        for ws in conns:
            try:
                await ws.send_json(payload)
                delivered += 1
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(member_id, ws)
        return delivered

    async def broadcast(self, payload: Dict[str, Any]) -> int:
        """向全部在线团队成员广播事件（用于新单抢单、会话状态变更、账号掉线告警）。"""
        delivered = 0
        for member_id in list(self._connections.keys()):
            delivered += await self.send_to_member(member_id, payload)
        return delivered


ws_manager = ConnectionManager()
