"""本地多账号联调模拟器（Mock Adapter），用于无外部依赖时完整体验多账号推送与协同接单。"""

from typing import Any, Dict, Optional

from adapters.base import BaseChannelAdapter, InboundMessage, OutboundResult


class MockChannelAdapter(BaseChannelAdapter):
    channel_type = "mock"

    def parse_webhook(
        self,
        account_id: str,
        payload: Dict[str, Any],
        headers: Optional[Dict[str, str]] = None,
    ) -> InboundMessage:
        return InboundMessage(
            account_id=account_id,
            buyer_id=str(payload.get("buyer_id") or "buyer_demo_01"),
            buyer_name=str(payload.get("buyer_name") or "测试买家"),
            content=str(payload.get("content") or "你好，这个现在能接吗？"),
            msg_type=str(payload.get("msg_type") or "text"),
            media_url=str(payload.get("media_url") or ""),
            item_id=str(payload.get("item_id") or "item_demo_01"),
            item_title=str(payload.get("item_title") or "专业定制服务 / 快速交付"),
            item_price=str(payload.get("item_price") or "199.00"),
            item_image=str(payload.get("item_image") or ""),
        )

    async def send_reply(
        self,
        account: Dict[str, Any],
        conversation: Dict[str, Any],
        content: str,
        msg_type: str = "text",
        media_url: str = "",
    ) -> OutboundResult:
        return OutboundResult(
            ok=True,
            channel=self.channel_type,
            detail=f"Mock 通道已模拟发送给买家 {conversation.get('buyer_name')}",
        )
