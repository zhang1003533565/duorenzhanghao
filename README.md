# Xianyu-Hub 闲鱼多账号协同接单中枢

面向团队内部使用的多闲鱼账号管理、实时消息推送与协同接单系统，支持 **Windows / macOS** 桌面端、Web 管理后台以及 **UniApp (Vue3)** 手机端。

## 项目结构

```text
xianyu-hub/
├── server/     # Python (uv) + FastAPI + WebSocket + SQLite 后端中枢
├── web/        # Web 全功能管理台与数据总览看板（由后端直接托管）
├── desktop/    # Electron 电脑多开壳（多号独立隔离登录 + 自动只读同步）
└── mobile/     # UniApp (Vue3) 团队手机接单 App（HBuilderX 打包 APK/IPA）
```

## 核心特性

- **多闲鱼号独立隔离多开**：Electron 为每个账号分配独立持久化 `partition`，Cookie 互不串号、重启免重登，真实检测登录在线/离线状态。
- **按需同步历史对话**：平时仅只读扫描左侧消息摘要（不触发闲鱼已读），当团队成员在 Web 或手机 App 点开某会话时，才联动桌面端同步展开并拉取完整历史气泡、头像、商品图及已读/未读状态。
- **多人协同与防冲突锁**：新消息通过 WebSocket 毫秒级推给所有在线团队成员，支持抢单认领锁（防多人重复回复）、转交队友、释放回池、快捷话术库。
- **数据总览看板**：实时展示在线账号数、待认领会话池、近 7 日消息趋势、各账号接单分布与成员回复绩效。
- **离线兜底提醒**：支持通过环境变量配置飞书 / 企业微信群机器人 Webhook。

---

## 快速开始（Windows / macOS 通用）

### 1. 启动后端服务（需安装 `uv`）

```bash
cd server
uv sync
uv run uvicorn main:app --host 0.0.0.0 --port 8000
```

启动后可直接访问 Web 管理台：`http://127.0.0.1:8000`

可选离线群通知环境变量：
```bash
# macOS / Linux
export FEISHU_WEBHOOK_URL="https://open.feishu.cn/open-apis/bot/v2/hook/xxx"
export WECOM_WEBHOOK_URL="https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=xxx"

# Windows PowerShell
$env:FEISHU_WEBHOOK_URL="https://open.feishu.cn/open-apis/bot/v2/hook/xxx"
```

### 2. 启动 Electron 电脑多开壳（需安装 Node.js）

```bash
cd desktop
npm install
npm start
```

### 3. 运行 / 打包手机端 App（HBuilderX）

1. 使用 **HBuilderX** 导入 `mobile/` 目录；
2. 在 App 内「我的设置」将服务器地址改为后端所在主机的局域网或公网 IP（例如 `http://192.168.1.100:8000`）；
3. 支持直接真机调试或通过 `发行 → 原生App-云打包` 生成安卓 APK / iOS 安装包。

---

## 运行测试

```bash
cd server
uv run pytest -v
```
