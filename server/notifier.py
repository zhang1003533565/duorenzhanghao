"""离线消息通知模块：当 App 不在线或收到未认领新消息/掉线告警时触发。"""

import logging
from typing import Optional
import httpx

from config import FEISHU_WEBHOOK_URL, WECOM_WEBHOOK_URL

logger = logging.getLogger("xianyu_hub.notifier")


async def send_offline_alert(title: str, body: str, target_member_id: Optional[str] = None) -> None:
    """
    扩展点：
    1. 如配置了飞书/企业微信 Webhook，则同步发送群提醒。
    2. 后续打包正式 App 时，可在此接入 UniPush 2.0 / 极光推送（JPush），
       实现手机锁屏/杀后台状态下的厂商离线推送。
    """
    text = f"【闲鱼接单中枢】{title}\n{body}"
    if target_member_id:
        text += f"\n指派成员：{target_member_id}"

    async with httpx.AsyncClient(timeout=5.0) as client:
        if FEISHU_WEBHOOK_URL:
            try:
                await client.post(
                    FEISHU_WEBHOOK_URL,
                    json={"msg_type": "text", "content": {"text": text}},
                )
            except Exception as exc:
                logger.warning("飞书通知发送失败: %s", exc)

        if WECOM_WEBHOOK_URL:
            try:
                await client.post(
                    WECOM_WEBHOOK_URL,
                    json={"msgtype": "text", "text": {"content": text}},
                )
            except Exception as exc:
                logger.warning("企业微信通知发送失败: %s", exc)
