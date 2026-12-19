"""SQLite 数据库初始化与基础操作封装。"""

from contextlib import contextmanager
from datetime import datetime
import sqlite3
from typing import Any, Dict, Generator, List, Optional

from config import DB_PATH


def now_iso() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


@contextmanager
def db_cursor() -> Generator[sqlite3.Cursor, None, None]:
    conn = get_connection()
    try:
        cur = conn.cursor()
        yield cur
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def rows_to_dicts(rows: List[sqlite3.Row]) -> List[Dict[str, Any]]:
    return [dict(r) for r in rows]


def row_to_dict(row: Optional[sqlite3.Row]) -> Optional[Dict[str, Any]]:
    return dict(row) if row is not None else None


def init_db() -> None:
    """初始化表结构并写入默认演示数据（仅在空库时写入）。"""
    with db_cursor() as cur:
        cur.executescript(
            """
            CREATE TABLE IF NOT EXISTS members (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'agent',
                avatar TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS accounts (
                id TEXT PRIMARY KEY,
                nickname TEXT NOT NULL,
                platform_uid TEXT NOT NULL DEFAULT '',
                avatar TEXT NOT NULL DEFAULT '',
                channel_type TEXT NOT NULL DEFAULT 'mock',
                status TEXT NOT NULL DEFAULT 'online',
                app_key TEXT NOT NULL DEFAULT '',
                app_secret TEXT NOT NULL DEFAULT '',
                remark TEXT NOT NULL DEFAULT '',
                last_heartbeat TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS conversations (
                id TEXT PRIMARY KEY,
                account_id TEXT NOT NULL,
                buyer_id TEXT NOT NULL,
                buyer_name TEXT NOT NULL,
                buyer_avatar TEXT NOT NULL DEFAULT '',
                item_id TEXT NOT NULL DEFAULT '',
                item_title TEXT NOT NULL DEFAULT '',
                item_price TEXT NOT NULL DEFAULT '',
                item_image TEXT NOT NULL DEFAULT '',
                claimed_by TEXT,
                status TEXT NOT NULL DEFAULT 'unclaimed',
                unread_count INTEGER NOT NULL DEFAULT 0,
                last_message TEXT NOT NULL DEFAULT '',
                last_message_at TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (account_id) REFERENCES accounts(id) ON DELETE CASCADE,
                FOREIGN KEY (claimed_by) REFERENCES members(id) ON DELETE SET NULL,
                UNIQUE(account_id, buyer_id, item_id)
            );

            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversation_id TEXT NOT NULL,
                sender_type TEXT NOT NULL,
                sender_name TEXT NOT NULL,
                msg_type TEXT NOT NULL DEFAULT 'text',
                content TEXT NOT NULL,
                media_url TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS quick_replies (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                content TEXT NOT NULL,
                sort_order INTEGER NOT NULL DEFAULT 0
            );
            """
        )

        # 兼容老库平滑增加头像、排序与已读状态列
        for ddl in (
            "ALTER TABLE accounts ADD COLUMN avatar TEXT NOT NULL DEFAULT ''",
            "ALTER TABLE conversations ADD COLUMN buyer_avatar TEXT NOT NULL DEFAULT ''",
            "ALTER TABLE conversations ADD COLUMN sort_order INTEGER NOT NULL DEFAULT 999",
            "ALTER TABLE messages ADD COLUMN read_status TEXT NOT NULL DEFAULT ''",
        ):
            try:
                cur.execute(ddl)
            except sqlite3.OperationalError:
                pass

        # 预置团队成员（方便开箱即用）
        cur.execute("SELECT COUNT(*) AS cnt FROM members")
        if cur.fetchone()["cnt"] == 0:
            ts = now_iso()
            cur.executemany(
                "INSERT INTO members (id, name, role, avatar, created_at) VALUES (?, ?, ?, ?, ?)",
                [
                    ("m_admin", "店长-主号", "admin", "👑", ts),
                    ("m_agent1", "客服-小李", "agent", "🎧", ts),
                    ("m_agent2", "客服-小王", "agent", "💬", ts),
                ],
            )

        # 预置两个桌面端闲鱼账号槽位（与 Electron 左侧默认窗口一一对应）
        cur.execute("SELECT COUNT(*) AS cnt FROM accounts")
        if cur.fetchone()["cnt"] == 0:
            ts = now_iso()
            cur.executemany(
                """
                INSERT INTO accounts
                    (id, nickname, platform_uid, channel_type, status, remark, last_heartbeat, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    ("acc_01", "闲鱼一号-主力", "", "desktop_sync", "offline", "桌面端独立窗口", ts, ts),
                    ("acc_02", "闲鱼二号-备用", "", "desktop_sync", "offline", "桌面端独立窗口", ts, ts),
                ],
            )

        # 预置快捷话术
        cur.execute("SELECT COUNT(*) AS cnt FROM quick_replies")
        if cur.fetchone()["cnt"] == 0:
            cur.executemany(
                "INSERT INTO quick_replies (title, content, sort_order) VALUES (?, ?, ?)",
                [
                    ("欢迎语", "您好，在的！请问具体需求是什么，发我一下我帮您看下排期和报价~", 1),
                    ("报价说明", "这个需求可以接，预计 24 小时内交付，拍下后我们马上安排处理。", 2),
                    ("引导下单", "您直接点击下方【我想要】拍下就行，拍好告诉我一声，立刻帮您安排！", 3),
                    ("合规提醒", "为了保障双方交易安全，我们全程在闲鱼平台内沟通和交付哦~", 4),
                ],
            )
