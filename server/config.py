"""服务端基础配置（支持通过环境变量覆盖）。"""

from pathlib import Path
import os

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

DB_PATH = os.getenv("XIANYU_HUB_DB", str(DATA_DIR / "xianyu_hub.db"))
HOST = os.getenv("XIANYU_HUB_HOST", "0.0.0.0")
PORT = int(os.getenv("XIANYU_HUB_PORT", "8000"))

# 可选：离线/新单提醒推送到飞书或企业微信群机器人
FEISHU_WEBHOOK_URL = os.getenv("FEISHU_WEBHOOK_URL", "")
WECOM_WEBHOOK_URL = os.getenv("WECOM_WEBHOOK_URL", "")

# 可选：正规 ISV 服务商 Webhook 验签密钥（也可按账号单独配置）
DEFAULT_AGISO_SECRET = os.getenv("AGISO_APP_SECRET", "")
DEFAULT_XIANGUANJIA_SECRET = os.getenv("XIANGUANJIA_APP_SECRET", "")
