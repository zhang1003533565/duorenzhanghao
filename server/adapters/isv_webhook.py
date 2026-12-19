"""
正规第三方 ISV 服务商（阿奇索 / 闲管家）Webhook 适配器。
用于合规接收新订单/买家备注/状态变更推送，并预留标准出站发货或回复调用口。
"""

import hashlib
import json
from typing import Any, Dict, Optional

from adapters.base import BaseChannelAdapter, InboundMessage, OutboundResult


class AgisoWebhookAdapter(BaseChannelAdapter):
    """阿奇索开放平台 (open.agiso.com) Webhook 解析与验签模板。"""

    channel_type = "agiso"

    @staticmethod
    def verify_sign(payload: Dict[str, Any], app_secret: str, sign: str) -> bool:
        """通用 MD5 签名校验示例（请以阿奇索开放平台后台对应版本文档为准）。"""
        if not app_secret or not sign:
            return True  # 未配置密钥时默认跳过，生产环境请务必配置 app_secret
        raw = json.dumps(payload, separators=(",", ":"), ensure_ascii=False, sort_keys=True)
        expected = hashlib.md5((raw + app_secret).encode("utf-8")).hexdigest().lower()
        return expected == sign.lower()

    def parse_webhook(
        self,
        account_id: str,
        payload: Dict[str, Any],
        headers: Optional[Dict[str, str]] = None,
    ) -> InboundMessage:
        tid = str(payload.get("Tid") or payload.get("tid") or "")
        buyer_nick = str(payload.get("BuyerNick") or payload.get("buyer_nick") or "闲鱼买家")
        buyer_msg = str(payload.get("BuyerMessage") or payload.get("Remark") or "").strip()
        order_status = str(payload.get("OrderStatus") or payload.get("status") or "新订单通知")
        item_title = str(payload.get("ItemTitle") or payload.get("title") or "闲鱼商品")
        price = str(payload.get("Payment") or payload.get("price") or "")

        content = f"【阿奇索订单推送】状态：{order_status}"
        if tid:
            content += f" | 订单号：{tid}"
        if buyer_msg:
            content += f"\n买家备注：{buyer_msg}"

        return InboundMessage(
            account_id=account_id,
            buyer_id=f"agiso_{buyer_nick}",
            buyer_name=buyer_nick,
            content=content,
            msg_type="order",
            item_id=tid or str(payload.get("ItemId") or ""),
            item_title=item_title,
            item_price=price,
        )

    async def send_reply(
        self,
        account: Dict[str, Any],
        conversation: Dict[str, Any],
        content: str,
        msg_type: str = "text",
        media_url: str = "",
    ) -> OutboundResult:
        # 生产接入：在此调用阿奇索开放平台发货/发消息接口（需配置账号的 app_key / app_secret / token）
        return OutboundResult(
            ok=True,
            channel=self.channel_type,
            detail="已记录回复（请在此处补充阿奇索官方出站 API 调用凭证）",
        )


class XianGuanJiaWebhookAdapter(BaseChannelAdapter):
    """闲管家开放平台 (open.goofish.pro) Webhook 解析与 MD5 验签模板。"""

    channel_type = "xianguanjia"

    @staticmethod
    def verify_sign(
        app_key: str,
        body_raw: str,
        timestamp: str,
        app_secret: str,
        sign: str,
    ) -> bool:
        """闲管家标准 MD5 签名校验：md5(appKey,md5(body),timestamp,appSecret)。"""
        if not app_secret or not sign:
            return True
        body_md5 = hashlib.md5(body_raw.encode("utf-8")).hexdigest().lower()
        sign_str = f"{app_key},{body_md5},{timestamp},{app_secret}"
        expected = hashlib.md5(sign_str.encode("utf-8")).hexdigest().lower()
        return expected == sign.lower()

    def parse_webhook(
        self,
        account_id: str,
        payload: Dict[str, Any],
        headers: Optional[Dict[str, str]] = None,
    ) -> InboundMessage:
        order_no = str(payload.get("order_no") or payload.get("orderId") or "")
        buyer_nick = str(payload.get("buyer_nick") or payload.get("buyerName") or "闲鱼买家")
        status_text = str(payload.get("order_status") or payload.get("event") or "订单变更")
        item_title = str(payload.get("product_title") or payload.get("itemTitle") or "闲鱼商品")
        price = str(payload.get("pay_amount") or payload.get("price") or "")
        remark = str(payload.get("buyer_remark") or "").strip()

        content = f"【闲管家推送】{status_text}"
        if order_no:
            content += f" | 单号：{order_no}"
        if remark:
            content += f"\n买家留言：{remark}"

        return InboundMessage(
            account_id=account_id,
            buyer_id=f"xgj_{buyer_nick}",
            buyer_name=buyer_nick,
            content=content,
            msg_type="order",
            item_id=str(payload.get("product_id") or order_no),
            item_title=item_title,
            item_price=price,
        )

    async def send_reply(
        self,
        account: Dict[str, Any],
        conversation: Dict[str, Any],
        content: str,
        msg_type: str = "text",
        media_url: str = "",
    ) -> OutboundResult:
        # 生产接入：在此调用 https://open.goofish.pro 对应业务接口（如发货/改价）
        return OutboundResult(
            ok=True,
            channel=self.channel_type,
            detail="已记录回复（请在此处补充闲管家官方出站 API 调用）",
        )
