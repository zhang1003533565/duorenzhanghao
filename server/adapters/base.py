"""标准通道适配器基类与统一数据结构。"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Dict, Optional


@dataclass
class InboundMessage:
    """外部通道进入本中枢的标准化消息结构。"""

    account_id: str
    buyer_id: str
    buyer_name: str
    content: str
    msg_type: str = "text"  # text | image | order | unsupported
    media_url: str = ""
    item_id: str = ""
    item_title: str = ""
    item_price: str = ""
    item_image: str = ""


@dataclass
class OutboundResult:
    """向外发送回复消息后的回执。"""

    ok: bool
    channel: str
    detail: str = ""


class BaseChannelAdapter(ABC):
    """所有账号通道（ISV Webhook / Mock / 自定义合法通道）都需实现此接口。"""

    channel_type: str = "base"

    @abstractmethod
    async def send_reply(
        self,
        account: Dict[str, Any],
        conversation: Dict[str, Any],
        content: str,
        msg_type: str = "text",
        media_url: str = "",
    ) -> OutboundResult:
        """将团队成员在 App 中输入的回复，通过对应通道发给外部买家。"""

    def parse_webhook(
        self,
        account_id: str,
        payload: Dict[str, Any],
        headers: Optional[Dict[str, str]] = None,
    ) -> InboundMessage:
        """将外部 Webhook 报文解析为标准 InboundMessage。"""
        raise NotImplementedError
