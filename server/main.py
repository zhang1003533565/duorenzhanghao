"""闲鱼多账号协同接单中枢 - FastAPI 服务端入口。"""

from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from pathlib import Path
import random
from typing import Any, Dict, List, Optional
import uuid

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from adapters.base import BaseChannelAdapter, InboundMessage
from adapters.isv_webhook import AgisoWebhookAdapter, XianGuanJiaWebhookAdapter
from adapters.mock import MockChannelAdapter
from config import HOST, PORT
from database import db_cursor, init_db, now_iso, row_to_dict, rows_to_dicts
from notifier import send_offline_alert
from ws_manager import ws_manager

ADAPTERS: Dict[str, BaseChannelAdapter] = {
    "mock": MockChannelAdapter(),
    "agiso": AgisoWebhookAdapter(),
    "xianguanjia": XianGuanJiaWebhookAdapter(),
}


def get_adapter(channel_type: str) -> BaseChannelAdapter:
    return ADAPTERS.get(channel_type, ADAPTERS["mock"])


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="Xianyu-Hub 多账号协同接单中枢",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ------------------------- Pydantic 请求模型 -------------------------

class MemberCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=32)
    role: str = Field(default="agent")
    avatar: str = Field(default="👤")


class AccountCreate(BaseModel):
    nickname: str = Field(..., min_length=1, max_length=64)
    platform_uid: str = Field(default="")
    channel_type: str = Field(default="desktop_sync")
    app_key: str = Field(default="")
    app_secret: str = Field(default="")
    remark: str = Field(default="")


class AccountStatusUpdate(BaseModel):
    status: str = Field(..., pattern="^(online|offline|auth_expired)$")
    reason: str = Field(default="")


class ClaimRequest(BaseModel):
    member_id: str


class TransferRequest(BaseModel):
    from_member_id: str
    to_member_id: str


class ReplyRequest(BaseModel):
    member_id: str
    content: str = Field(..., min_length=1, max_length=2000)
    msg_type: str = Field(default="text")  # text | image
    media_url: str = Field(default="")


class QuickReplyCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=32)
    content: str = Field(..., min_length=1, max_length=1000)


class IngestMessageRequest(BaseModel):
    account_id: str
    buyer_id: str
    buyer_name: str
    buyer_avatar: str = Field(default="")
    account_avatar: str = Field(default="")
    content: str = Field(..., min_length=1, max_length=2000)
    msg_type: str = Field(default="text")
    media_url: str = Field(default="")
    item_id: str = Field(default="")
    item_title: str = Field(default="")
    item_price: str = Field(default="")
    item_image: str = Field(default="")
    sort_order: int = Field(default=999)


class HistoryMessageItem(BaseModel):
    sender_type: str = Field(..., pattern="^(buyer|agent|system)$")
    sender_name: str = Field(default="")
    content: str = Field(..., min_length=1, max_length=2000)
    read_status: str = Field(default="")  # 已读 | 未读 | ''


class ReadStateRequest(BaseModel):
    unread: bool = True


class SyncHistoryRequest(BaseModel):
    account_id: str
    buyer_id: str
    buyer_name: str
    buyer_avatar: str = Field(default="")
    account_avatar: str = Field(default="")
    item_id: str = Field(default="")
    item_title: str = Field(default="")
    item_price: str = Field(default="")
    item_image: str = Field(default="")
    messages: List[HistoryMessageItem] = Field(default_factory=list)


# ------------------------- 核心入站消息处理 -------------------------

def _enrich_conversation(cur, conv_id: str) -> Optional[Dict[str, Any]]:
    cur.execute(
        """
        SELECT c.*, a.nickname AS account_nickname, a.channel_type AS account_channel,
               a.avatar AS account_avatar,
               m.name AS claimed_by_name
        FROM conversations c
        LEFT JOIN accounts a ON c.account_id = a.id
        LEFT JOIN members m ON c.claimed_by = m.id
        WHERE c.id = ?
        """,
        (conv_id,),
    )
    return row_to_dict(cur.fetchone())


async def ingest_inbound_message(inbound: InboundMessage) -> Dict[str, Any]:
    """统一入站管道：落库 + 实时推送到团队 App + 必要时触发离线提醒。"""
    ts = now_iso()
    with db_cursor() as cur:
        cur.execute("SELECT * FROM accounts WHERE id = ?", (inbound.account_id,))
        account = row_to_dict(cur.fetchone())
        if not account:
            raise HTTPException(status_code=404, detail=f"账号不存在: {inbound.account_id}")

        cur.execute(
            """
            SELECT * FROM conversations
            WHERE account_id = ? AND buyer_id = ? AND item_id = ?
            """,
            (inbound.account_id, inbound.buyer_id, inbound.item_id),
        )
        conv = row_to_dict(cur.fetchone())

        if conv is None:
            conv_id = f"conv_{uuid.uuid4().hex[:10]}"
            cur.execute(
                """
                INSERT INTO conversations
                    (id, account_id, buyer_id, buyer_name, item_id, item_title, item_price,
                     item_image, claimed_by, status, unread_count, last_message, last_message_at, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL, 'unclaimed', 1, ?, ?, ?)
                """,
                (
                    conv_id,
                    inbound.account_id,
                    inbound.buyer_id,
                    inbound.buyer_name,
                    inbound.item_id,
                    inbound.item_title,
                    inbound.item_price,
                    inbound.item_image,
                    inbound.content[:120],
                    ts,
                    ts,
                ),
            )
        else:
            conv_id = conv["id"]
            # 幂等防重：若该会话最新一条买家消息内容与当前入站内容完全一致，直接跳过重复写入与重复推送
            cur.execute(
                "SELECT * FROM messages WHERE conversation_id = ? AND sender_type = 'buyer' ORDER BY id DESC LIMIT 1",
                (conv_id,),
            )
            last_buyer_msg = row_to_dict(cur.fetchone())
            if last_buyer_msg and last_buyer_msg["content"] == inbound.content:
                return {
                    "conversation": _enrich_conversation(cur, conv_id),
                    "message": last_buyer_msg,
                    "delivered_ws": 0,
                    "deduplicated": True,
                }

            new_status = "unclaimed" if conv["status"] == "closed" else conv["status"]
            cur.execute(
                """
                UPDATE conversations
                SET buyer_name = ?, unread_count = unread_count + 1,
                    last_message = ?, last_message_at = ?, status = ?
                WHERE id = ?
                """,
                (inbound.buyer_name, inbound.content[:120], ts, new_status, conv_id),
            )

        cur.execute(
            """
            INSERT INTO messages
                (conversation_id, sender_type, sender_name, msg_type, content, media_url, created_at)
            VALUES (?, 'buyer', ?, ?, ?, ?, ?)
            """,
            (
                conv_id,
                inbound.buyer_name,
                inbound.msg_type,
                inbound.content,
                inbound.media_url,
                ts,
            ),
        )
        msg_id = cur.lastrowid

        cur.execute("SELECT * FROM messages WHERE id = ?", (msg_id,))
        message_dict = row_to_dict(cur.fetchone())
        enriched_conv = _enrich_conversation(cur, conv_id)

    event = {
        "event": "new_message",
        "conversation": enriched_conv,
        "message": message_dict,
    }

    # 广播给所有在线团队成员（未认领的大家都能看到并抢单；已认领的同步刷新列表）
    delivered = await ws_manager.broadcast(event)

    # 若无人在线或会话未认领且配置了外部群机器人，则推送离线提醒
    if delivered == 0 or (enriched_conv and enriched_conv["claimed_by"] is None):
        await send_offline_alert(
            title=f"[{enriched_conv['account_nickname']}] 新消息 - {inbound.buyer_name}",
            body=f"商品：{inbound.item_title or '未关联商品'}\n内容：{inbound.content}",
            target_member_id=enriched_conv.get("claimed_by") if enriched_conv else None,
        )

    return {"conversation": enriched_conv, "message": message_dict, "delivered_ws": delivered}


# ------------------------- 基础与成员接口 -------------------------

@app.get("/api/health")
async def health():
    return {
        "status": "ok",
        "online_members": ws_manager.online_member_ids(),
        "time": now_iso(),
    }


@app.get("/api/members")
async def list_members():
    online = set(ws_manager.online_member_ids())
    with db_cursor() as cur:
        cur.execute("SELECT * FROM members ORDER BY created_at ASC")
        items = rows_to_dicts(cur.fetchall())
    for item in items:
        item["online"] = item["id"] in online
    return {"items": items}


@app.post("/api/members")
async def create_member(req: MemberCreate):
    member_id = f"m_{uuid.uuid4().hex[:8]}"
    ts = now_iso()
    with db_cursor() as cur:
        cur.execute(
            "INSERT INTO members (id, name, role, avatar, created_at) VALUES (?, ?, ?, ?, ?)",
            (member_id, req.name, req.role, req.avatar, ts),
        )
        cur.execute("SELECT * FROM members WHERE id = ?", (member_id,))
        member = row_to_dict(cur.fetchone())
    return {"item": member}


# ------------------------- 闲鱼账号管理接口 -------------------------

@app.get("/api/accounts")
async def list_accounts():
    with db_cursor() as cur:
        cur.execute(
            """
            SELECT a.*,
                   (SELECT COUNT(*) FROM conversations c WHERE c.account_id = a.id AND c.unread_count > 0) AS unread_conversations
            FROM accounts a
            ORDER BY a.created_at ASC
            """
        )
        items = rows_to_dicts(cur.fetchall())
    # 不向前端暴露 app_secret 明文
    for item in items:
        item["has_secret"] = bool(item.pop("app_secret", ""))
    return {"items": items}


@app.post("/api/accounts")
async def create_account(req: AccountCreate):
    acc_id = f"acc_{uuid.uuid4().hex[:8]}"
    ts = now_iso()
    with db_cursor() as cur:
        cur.execute(
            """
            INSERT INTO accounts
                (id, nickname, platform_uid, channel_type, status, app_key, app_secret, remark, last_heartbeat, created_at)
            VALUES (?, ?, ?, ?, 'offline', ?, ?, ?, ?, ?)
            """,
            (
                acc_id,
                req.nickname,
                req.platform_uid,
                req.channel_type,
                req.app_key,
                req.app_secret,
                req.remark,
                ts,
                ts,
            ),
        )
        cur.execute("SELECT * FROM accounts WHERE id = ?", (acc_id,))
        acc = row_to_dict(cur.fetchone())
    acc.pop("app_secret", None)
    await ws_manager.broadcast({"event": "account_status", "account": acc})
    return {
        "item": acc,
        "webhook_url": f"/api/webhooks/{req.channel_type}/{acc_id}",
    }


@app.patch("/api/accounts/{account_id}/status")
async def update_account_status(account_id: str, req: AccountStatusUpdate):
    ts = now_iso()
    with db_cursor() as cur:
        cur.execute("SELECT * FROM accounts WHERE id = ?", (account_id,))
        acc = row_to_dict(cur.fetchone())
        if not acc:
            raise HTTPException(status_code=404, detail="账号不存在")
        cur.execute(
            "UPDATE accounts SET status = ?, last_heartbeat = ? WHERE id = ?",
            (req.status, ts, account_id),
        )
        cur.execute("SELECT * FROM accounts WHERE id = ?", (account_id,))
        updated = row_to_dict(cur.fetchone())
    updated.pop("app_secret", None)

    await ws_manager.broadcast(
        {"event": "account_status", "account": updated, "reason": req.reason}
    )
    if req.status != "online":
        await send_offline_alert(
            title=f"账号状态告警：{updated['nickname']}",
            body=f"当前状态：{req.status}\n原因：{req.reason or '心跳中断/授权过期，请及时重新扫码授权'}",
        )
    return {"item": updated}


@app.delete("/api/accounts/{account_id}")
async def delete_account(account_id: str):
    with db_cursor() as cur:
        cur.execute("DELETE FROM accounts WHERE id = ?", (account_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="账号不存在")
    return {"ok": True}


# ------------------------- 会话与协同接单接口 -------------------------

@app.get("/api/conversations")
async def list_conversations(
    account_id: Optional[str] = None,
    status: Optional[str] = None,
    claimed_by: Optional[str] = None,
    unread_only: bool = False,
):
    conditions: List[str] = []
    params: List[Any] = []
    if account_id:
        conditions.append("c.account_id = ?")
        params.append(account_id)
    if status:
        conditions.append("c.status = ?")
        params.append(status)
    if claimed_by:
        conditions.append("c.claimed_by = ?")
        params.append(claimed_by)
    if unread_only:
        conditions.append("c.unread_count > 0")

    where_sql = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    with db_cursor() as cur:
        cur.execute(
            f"""
            SELECT c.*, a.nickname AS account_nickname, a.channel_type AS account_channel,
                   a.avatar AS account_avatar,
                   m.name AS claimed_by_name
            FROM conversations c
            LEFT JOIN accounts a ON c.account_id = a.id
            LEFT JOIN members m ON c.claimed_by = m.id
            {where_sql}
            ORDER BY c.sort_order ASC, c.last_message_at DESC
            """,
            params,
        )
        items = rows_to_dicts(cur.fetchall())
    return {"items": items}


@app.post("/api/conversations/mark-all-read")
async def mark_all_conversations_read():
    """一键将所有会话标为已读。"""
    with db_cursor() as cur:
        cur.execute("UPDATE conversations SET unread_count = 0 WHERE unread_count > 0")
    await ws_manager.broadcast({"event": "conversation_updated", "conversation": None})
    return {"ok": True}


@app.post("/api/conversations/{conv_id}/read-state")
async def set_conversation_read_state(conv_id: str, req: ReadStateRequest):
    """手动将单条会话标为未读或已读。"""
    with db_cursor() as cur:
        cur.execute("SELECT id FROM conversations WHERE id = ?", (conv_id,))
        if not cur.fetchone():
            raise HTTPException(status_code=404, detail="会话不存在")
        cur.execute(
            "UPDATE conversations SET unread_count = ? WHERE id = ?",
            (1 if req.unread else 0, conv_id),
        )
        conv = _enrich_conversation(cur, conv_id)
    await ws_manager.broadcast({"event": "conversation_updated", "conversation": conv})
    return {"conversation": conv}


@app.get("/api/conversations/{conv_id}/messages")
async def get_conversation_messages(
    conv_id: str,
    clear_unread: bool = True,
    request_sync: bool = False,
):
    with db_cursor() as cur:
        conv = _enrich_conversation(cur, conv_id)
        if not conv:
            raise HTTPException(status_code=404, detail="会话不存在")
        if clear_unread and conv["unread_count"] > 0:
            cur.execute("UPDATE conversations SET unread_count = 0 WHERE id = ?", (conv_id,))
            conv["unread_count"] = 0
        cur.execute(
            "SELECT * FROM messages WHERE conversation_id = ? ORDER BY id ASC",
            (conv_id,),
        )
        msgs = rows_to_dicts(cur.fetchall())

    # 仅当成员主动打开会话时，通知桌面端按需点开对应闲鱼对话并同步完整历史记录
    if request_sync:
        await ws_manager.broadcast(
            {
                "event": "sync_conversation_request",
                "account_id": conv["account_id"],
                "conversation_id": conv["id"],
                "buyer_name": conv["buyer_name"],
            }
        )
    return {"conversation": conv, "messages": msgs}


@app.post("/api/conversations/{conv_id}/claim")
async def claim_conversation(conv_id: str, req: ClaimRequest):
    """原子认领会话（防多人并发抢单冲突）。"""
    with db_cursor() as cur:
        cur.execute("SELECT * FROM members WHERE id = ?", (req.member_id,))
        member = row_to_dict(cur.fetchone())
        if not member:
            raise HTTPException(status_code=404, detail="成员不存在")

        cur.execute(
            """
            UPDATE conversations
            SET claimed_by = ?, status = 'claimed'
            WHERE id = ? AND (claimed_by IS NULL OR claimed_by = ?)
            """,
            (req.member_id, conv_id, req.member_id),
        )
        if cur.rowcount == 0:
            existing = _enrich_conversation(cur, conv_id)
            if not existing:
                raise HTTPException(status_code=404, detail="会话不存在")
            raise HTTPException(
                status_code=409,
                detail=f"该会话已被 {existing.get('claimed_by_name') or existing.get('claimed_by')} 认领",
            )
        conv = _enrich_conversation(cur, conv_id)

    await ws_manager.broadcast({"event": "conversation_updated", "conversation": conv})
    return {"conversation": conv}


@app.post("/api/conversations/{conv_id}/transfer")
async def transfer_conversation(conv_id: str, req: TransferRequest):
    """将已认领的会话转交给另一位团队成员。"""
    with db_cursor() as cur:
        cur.execute("SELECT * FROM members WHERE id = ?", (req.to_member_id,))
        target = row_to_dict(cur.fetchone())
        if not target:
            raise HTTPException(status_code=404, detail="目标成员不存在")

        cur.execute("SELECT * FROM conversations WHERE id = ?", (conv_id,))
        conv = row_to_dict(cur.fetchone())
        if not conv:
            raise HTTPException(status_code=404, detail="会话不存在")
        if conv["claimed_by"] and conv["claimed_by"] != req.from_member_id:
            raise HTTPException(status_code=403, detail="只有当前接单人可以转交该会话")

        cur.execute(
            "UPDATE conversations SET claimed_by = ?, status = 'claimed' WHERE id = ?",
            (req.to_member_id, conv_id),
        )
        ts = now_iso()
        cur.execute(
            """
            INSERT INTO messages (conversation_id, sender_type, sender_name, msg_type, content, created_at)
            VALUES (?, 'system', '系统', 'text', ?, ?)
            """,
            (conv_id, f"会话已转交给 {target['name']}", ts),
        )
        updated = _enrich_conversation(cur, conv_id)

    await ws_manager.broadcast({"event": "conversation_updated", "conversation": updated})
    return {"conversation": updated}


@app.post("/api/conversations/{conv_id}/release")
async def release_conversation(conv_id: str, req: ClaimRequest):
    """释放会话回到公共待认领池。"""
    with db_cursor() as cur:
        cur.execute("SELECT * FROM conversations WHERE id = ?", (conv_id,))
        conv = row_to_dict(cur.fetchone())
        if not conv:
            raise HTTPException(status_code=404, detail="会话不存在")
        if conv["claimed_by"] and conv["claimed_by"] != req.member_id:
            raise HTTPException(status_code=403, detail="只能释放自己认领的会话")
        cur.execute(
            "UPDATE conversations SET claimed_by = NULL, status = 'unclaimed' WHERE id = ?",
            (conv_id,),
        )
        updated = _enrich_conversation(cur, conv_id)

    await ws_manager.broadcast({"event": "conversation_updated", "conversation": updated})
    return {"conversation": updated}


@app.post("/api/conversations/{conv_id}/reply")
async def reply_conversation(conv_id: str, req: ReplyRequest):
    """团队成员回复买家：校验协同锁 -> 通过通道适配器出站 -> 落库并同步各端。"""
    ts = now_iso()
    with db_cursor() as cur:
        cur.execute("SELECT * FROM members WHERE id = ?", (req.member_id,))
        member = row_to_dict(cur.fetchone())
        if not member:
            raise HTTPException(status_code=404, detail="成员不存在")

        conv = _enrich_conversation(cur, conv_id)
        if not conv:
            raise HTTPException(status_code=404, detail="会话不存在")

        # 协同锁校验：已被他人认领则禁止重复回复；未认领则自动归属当前回复人
        if conv["claimed_by"] and conv["claimed_by"] != req.member_id:
            raise HTTPException(
                status_code=409,
                detail=f"该会话正由 {conv.get('claimed_by_name') or conv['claimed_by']} 跟进，请勿重复回复",
            )
        if not conv["claimed_by"]:
            cur.execute(
                "UPDATE conversations SET claimed_by = ?, status = 'claimed' WHERE id = ?",
                (req.member_id, conv_id),
            )

        cur.execute("SELECT * FROM accounts WHERE id = ?", (conv["account_id"],))
        account = row_to_dict(cur.fetchone())

    adapter = get_adapter(account["channel_type"])
    outbound = await adapter.send_reply(
        account=account,
        conversation=conv,
        content=req.content,
        msg_type=req.msg_type,
        media_url=req.media_url,
    )
    if not outbound.ok:
        raise HTTPException(status_code=502, detail=f"通道发送失败: {outbound.detail}")

    with db_cursor() as cur:
        cur.execute(
            """
            INSERT INTO messages
                (conversation_id, sender_type, sender_name, msg_type, content, media_url, created_at)
            VALUES (?, 'agent', ?, ?, ?, ?, ?)
            """,
            (conv_id, member["name"], req.msg_type, req.content, req.media_url, ts),
        )
        msg_id = cur.lastrowid
        cur.execute(
            """
            UPDATE conversations
            SET last_message = ?, last_message_at = ?, unread_count = 0
            WHERE id = ?
            """,
            (f"[{member['name']}] {req.content[:100]}", ts, conv_id),
        )
        cur.execute("SELECT * FROM messages WHERE id = ?", (msg_id,))
        msg_dict = row_to_dict(cur.fetchone())
        updated_conv = _enrich_conversation(cur, conv_id)

    await ws_manager.broadcast(
        {"event": "new_message", "conversation": updated_conv, "message": msg_dict}
    )
    return {"conversation": updated_conv, "message": msg_dict, "outbound": outbound.__dict__}


# ------------------------- 快捷话术接口 -------------------------

@app.get("/api/quick-replies")
async def list_quick_replies():
    with db_cursor() as cur:
        cur.execute("SELECT * FROM quick_replies ORDER BY sort_order ASC, id ASC")
        items = rows_to_dicts(cur.fetchall())
    return {"items": items}


@app.post("/api/quick-replies")
async def create_quick_reply(req: QuickReplyCreate):
    with db_cursor() as cur:
        cur.execute(
            "INSERT INTO quick_replies (title, content, sort_order) VALUES (?, ?, 99)",
            (req.title, req.content),
        )
        cur.execute("SELECT * FROM quick_replies WHERE id = ?", (cur.lastrowid,))
        item = row_to_dict(cur.fetchone())
    return {"item": item}


@app.delete("/api/quick-replies/{reply_id}")
async def delete_quick_reply(reply_id: int):
    with db_cursor() as cur:
        cur.execute("DELETE FROM quick_replies WHERE id = ?", (reply_id,))
    return {"ok": True}


# ------------------------- Webhook 接入与本地模拟 -------------------------

@app.post("/api/conversations/sync-history")
async def sync_conversation_history(req: SyncHistoryRequest):
    """批量同步某个会话的历史对话记录（去重合并，供桌面端只读同步右侧聊天记录使用）。"""
    ts = now_iso()
    if not req.messages:
        return {"inserted": 0}

    with db_cursor() as cur:
        cur.execute("SELECT * FROM accounts WHERE id = ?", (req.account_id,))
        if not cur.fetchone():
            raise HTTPException(status_code=404, detail=f"账号不存在: {req.account_id}")

        if req.account_avatar:
            cur.execute("UPDATE accounts SET avatar = ? WHERE id = ?", (req.account_avatar, req.account_id))

        cur.execute(
            "SELECT * FROM conversations WHERE account_id = ? AND buyer_id = ? ORDER BY last_message_at DESC LIMIT 1",
            (req.account_id, req.buyer_id),
        )
        conv = row_to_dict(cur.fetchone())
        last_text = req.messages[-1].content[:120]

        if conv is None:
            conv_id = f"conv_{uuid.uuid4().hex[:10]}"
            cur.execute(
                """
                INSERT INTO conversations
                    (id, account_id, buyer_id, buyer_name, buyer_avatar, item_id, item_title, item_price,
                     item_image, claimed_by, status, unread_count, last_message, last_message_at, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, 'unclaimed', 0, ?, ?, ?)
                """,
                (
                    conv_id,
                    req.account_id,
                    req.buyer_id,
                    req.buyer_name,
                    req.buyer_avatar,
                    req.item_id,
                    req.item_title,
                    req.item_price,
                    req.item_image,
                    last_text,
                    ts,
                    ts,
                ),
            )
        else:
            conv_id = conv["id"]
            # 同步历史记录时不改动 last_message_at，避免左侧会话列表乱跳
            cur.execute(
                """
                UPDATE conversations
                SET buyer_name = ?,
                    buyer_avatar = CASE WHEN ? != '' THEN ? ELSE buyer_avatar END,
                    item_title = CASE WHEN ? != '' THEN ? ELSE item_title END,
                    item_price = CASE WHEN ? != '' THEN ? ELSE item_price END,
                    item_image = CASE WHEN ? != '' THEN ? ELSE item_image END
                WHERE id = ?
                """,
                (
                    req.buyer_name,
                    req.buyer_avatar,
                    req.buyer_avatar,
                    req.item_title,
                    req.item_title,
                    req.item_price,
                    req.item_price,
                    req.item_image,
                    req.item_image,
                    conv_id,
                ),
            )

        cur.execute(
            "SELECT id, sender_type, content, read_status FROM messages WHERE conversation_id = ?",
            (conv_id,),
        )
        existing_map = {(r["sender_type"], r["content"]): (r["id"], r["read_status"]) for r in cur.fetchall()}

        inserted = 0
        updated_status = 0
        for m in req.messages:
            text = m.content.strip()
            if not text:
                continue
            key = (m.sender_type, text)
            if key in existing_map:
                msg_id, old_rs = existing_map[key]
                if m.read_status and m.read_status != old_rs:
                    cur.execute("UPDATE messages SET read_status = ? WHERE id = ?", (m.read_status, msg_id))
                    updated_status += 1
                continue
            sender_name = m.sender_name or (req.buyer_name if m.sender_type == "buyer" else "我方")
            cur.execute(
                """
                INSERT INTO messages
                    (conversation_id, sender_type, sender_name, msg_type, content, media_url, read_status, created_at)
                VALUES (?, ?, ?, 'text', ?, '', ?, ?)
                """,
                (conv_id, m.sender_type, sender_name, text, m.read_status, ts),
            )
            existing_map[key] = (cur.lastrowid, m.read_status)
            inserted += 1

        enriched = _enrich_conversation(cur, conv_id)

    if inserted > 0 or updated_status > 0:
        await ws_manager.broadcast({"event": "conversation_updated", "conversation": enriched})
    return {"inserted": inserted, "updated_status": updated_status, "conversation": enriched}


@app.post("/api/conversations/ingest")
async def ingest_desktop_message(req: IngestMessageRequest):
    """桌面端只读同步入站接口：接收真实闲鱼窗口的新消息、头像与商品图并广播给团队。"""
    if req.account_avatar:
        with db_cursor() as cur:
            cur.execute("UPDATE accounts SET avatar = ? WHERE id = ?", (req.account_avatar, req.account_id))
    inbound = InboundMessage(
        account_id=req.account_id,
        buyer_id=req.buyer_id,
        buyer_name=req.buyer_name,
        content=req.content,
        msg_type=req.msg_type,
        media_url=req.media_url,
        item_id=req.item_id,
        item_title=req.item_title,
        item_price=req.item_price,
        item_image=req.item_image,
    )
    res = await ingest_inbound_message(inbound)
    if res.get("conversation"):
        cid = res["conversation"]["id"]
        with db_cursor() as cur:
            cur.execute(
                """
                UPDATE conversations
                SET buyer_avatar = CASE WHEN ? != '' THEN ? ELSE buyer_avatar END,
                    item_image = CASE WHEN ? != '' THEN ? ELSE item_image END,
                    sort_order = ?
                WHERE id = ?
                """,
                (req.buyer_avatar, req.buyer_avatar, req.item_image, req.item_image, req.sort_order, cid),
            )
            res["conversation"] = _enrich_conversation(cur, cid)
    return res


# ------------------------- 数据看板统计接口 -------------------------

@app.get("/api/stats/overview")
async def get_stats_overview():
    """供 Web 管理端数据看板使用：账号汇总、成员绩效、近 7 日消息趋势。"""
    today_prefix = datetime.now().strftime("%Y-%m-%d")
    online_set = set(ws_manager.online_member_ids())

    with db_cursor() as cur:
        cur.execute("SELECT COUNT(*) AS total, SUM(CASE WHEN status='online' THEN 1 ELSE 0 END) AS online FROM accounts")
        acc_row = dict(cur.fetchone())

        cur.execute(
            """
            SELECT COUNT(*) AS total,
                   SUM(CASE WHEN status='unclaimed' THEN 1 ELSE 0 END) AS unclaimed,
                   SUM(CASE WHEN status='claimed' THEN 1 ELSE 0 END) AS claimed,
                   SUM(unread_count) AS unread_total
            FROM conversations
            """
        )
        conv_row = dict(cur.fetchone())

        cur.execute(
            """
            SELECT COUNT(*) AS total,
                   SUM(CASE WHEN substr(created_at, 1, 10) = ? THEN 1 ELSE 0 END) AS today_total,
                   SUM(CASE WHEN sender_type='buyer' THEN 1 ELSE 0 END) AS buyer_msgs,
                   SUM(CASE WHEN sender_type='agent' THEN 1 ELSE 0 END) AS agent_msgs
            FROM messages
            """,
            (today_prefix,),
        )
        msg_row = dict(cur.fetchone())

        # 按闲鱼账号统计
        cur.execute(
            """
            SELECT a.id, a.nickname, a.channel_type, a.status,
                   COUNT(DISTINCT c.id) AS conversation_count,
                   COALESCE(SUM(c.unread_count), 0) AS unread_count,
                   (SELECT COUNT(*) FROM messages m
                    JOIN conversations c2 ON m.conversation_id = c2.id
                    WHERE c2.account_id = a.id) AS message_count
            FROM accounts a
            LEFT JOIN conversations c ON c.account_id = a.id
            GROUP BY a.id
            ORDER BY conversation_count DESC, a.created_at ASC
            """
        )
        by_account = rows_to_dicts(cur.fetchall())

        # 按团队成员绩效统计
        cur.execute(
            """
            SELECT m.id, m.name, m.role, m.avatar,
                   (SELECT COUNT(*) FROM conversations c WHERE c.claimed_by = m.id) AS claimed_count,
                   (SELECT COUNT(*) FROM messages msg WHERE msg.sender_type='agent' AND msg.sender_name = m.name) AS reply_count
            FROM members m
            ORDER BY reply_count DESC, claimed_count DESC
            """
        )
        by_member = rows_to_dicts(cur.fetchall())
        for item in by_member:
            item["online"] = item["id"] in online_set

        # 近 7 天每日消息趋势
        days = [(datetime.now() - timedelta(days=i)).strftime("%Y-%m-%d") for i in range(6, -1, -1)]
        cur.execute(
            """
            SELECT substr(created_at, 1, 10) AS day,
                   SUM(CASE WHEN sender_type='buyer' THEN 1 ELSE 0 END) AS buyer_count,
                   SUM(CASE WHEN sender_type='agent' THEN 1 ELSE 0 END) AS agent_count
            FROM messages
            WHERE substr(created_at, 1, 10) >= ?
            GROUP BY day
            """,
            (days[0],),
        )
        day_map = {r["day"]: dict(r) for r in cur.fetchall()}
        trend = [
            {
                "day": d[5:],
                "buyer_count": day_map.get(d, {}).get("buyer_count", 0) or 0,
                "agent_count": day_map.get(d, {}).get("agent_count", 0) or 0,
            }
            for d in days
        ]

    return {
        "kpi": {
            "accounts_total": acc_row["total"] or 0,
            "accounts_online": acc_row["online"] or 0,
            "conversations_total": conv_row["total"] or 0,
            "conversations_unclaimed": conv_row["unclaimed"] or 0,
            "conversations_claimed": conv_row["claimed"] or 0,
            "unread_total": conv_row["unread_total"] or 0,
            "messages_total": msg_row["total"] or 0,
            "messages_today": msg_row["today_total"] or 0,
            "online_members_count": len(online_set),
        },
        "by_account": by_account,
        "by_member": by_member,
        "trend_7d": trend,
    }


# ------------------------- Web 管理端页面托管 -------------------------

WEB_INDEX = Path(__file__).resolve().parent.parent / "web" / "index.html"


@app.get("/", include_in_schema=False)
async def serve_web_dashboard():
    if WEB_INDEX.exists():
        return FileResponse(str(WEB_INDEX))
    return {"message": "Xianyu-Hub API is running. Visit /docs for API docs."}


# ------------------------- 手机 App 实时推送 WebSocket -------------------------

@app.websocket("/ws/{member_id}")
async def websocket_endpoint(websocket: WebSocket, member_id: str):
    await ws_manager.connect(member_id, websocket)
    await ws_manager.broadcast(
        {"event": "member_presence", "online_members": ws_manager.online_member_ids()}
    )
    try:
        while True:
            data = await websocket.receive_text()
            if data == "ping":
                await websocket.send_json({"event": "pong", "time": now_iso()})
    except WebSocketDisconnect:
        ws_manager.disconnect(member_id, websocket)
        await ws_manager.broadcast(
            {"event": "member_presence", "online_members": ws_manager.online_member_ids()}
        )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host=HOST, port=PORT, reload=True)
