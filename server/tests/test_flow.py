"""端到端核心链路测试：多账号接入、WebSocket 实时推送、多人抢单协同锁、转交与回复。"""

import os
from pathlib import Path
import sys

# 确保测试使用独立临时数据库，不污染正式数据
SERVER_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SERVER_DIR))


def test_multi_agent_realtime_push_and_claim_lock(tmp_path):
    os.environ["XIANYU_HUB_DB"] = str(tmp_path / "test_hub.db")

    # 延迟导入以加载临时 DB 路径
    import config
    import database

    config.DB_PATH = str(tmp_path / "test_hub.db")
    database.DB_PATH = str(tmp_path / "test_hub.db")

    from fastapi.testclient import TestClient
    import main

    with TestClient(main.app) as client:
        # 1. 基础健康检查与预置数据
        assert client.get("/api/health").status_code == 200
        assert len(client.get("/api/members").json()["items"]) >= 3
        assert len(client.get("/api/accounts").json()["items"]) >= 2

        # 2. 两位客服同时建立 WebSocket 连接
        with client.websocket_connect("/ws/m_agent1") as ws1, client.websocket_connect(
            "/ws/m_agent2"
        ) as ws2:
            # 消费上线 presence 广播
            ws1.receive_json()
            ws1.receive_json()
            ws2.receive_json()

            # 3. 桌面端入站买家消息，两位在线客服均应收到实时推送
            sim_resp = client.post(
                "/api/conversations/ingest",
                json={
                    "account_id": "acc_01",
                    "buyer_id": "xy_测试买家A",
                    "buyer_name": "测试买家A",
                    "content": "请问今天能接单吗？",
                },
            )
            assert sim_resp.status_code == 200
            conv_id = sim_resp.json()["conversation"]["id"]

            evt1 = ws1.receive_json()
            evt2 = ws2.receive_json()
            assert evt1["event"] == "new_message"
            assert evt2["event"] == "new_message"
            assert evt1["message"]["content"] == "请问今天能接单吗？"

            # 4. 客服1 抢单认领 -> 成功；客服2 再抢或尝试回复 -> 409 冲突拦截
            claim1 = client.post(f"/api/conversations/{conv_id}/claim", json={"member_id": "m_agent1"})
            assert claim1.status_code == 200

            claim2 = client.post(f"/api/conversations/{conv_id}/claim", json={"member_id": "m_agent2"})
            assert claim2.status_code == 409

            blocked_reply = client.post(
                f"/api/conversations/{conv_id}/reply",
                json={"member_id": "m_agent2", "content": "我也来回一句"},
            )
            assert blocked_reply.status_code == 409

            # 5. 客服1 正常回复 -> 成功
            ok_reply = client.post(
                f"/api/conversations/{conv_id}/reply",
                json={"member_id": "m_agent1", "content": "可以接单，您发下需求"},
            )
            assert ok_reply.status_code == 200

            # 6. 转交给客服2 后，客服2 可以正常回复
            transfer = client.post(
                f"/api/conversations/{conv_id}/transfer",
                json={"from_member_id": "m_agent1", "to_member_id": "m_agent2"},
            )
            assert transfer.status_code == 200

            reply2 = client.post(
                f"/api/conversations/{conv_id}/reply",
                json={"member_id": "m_agent2", "content": "收到，我来继续跟进"},
            )
            assert reply2.status_code == 200

        # 7. 验证 Web 数据看板统计接口与页面托管
        stats_resp = client.get("/api/stats/overview")
        assert stats_resp.status_code == 200
        stats = stats_resp.json()
        assert stats["kpi"]["accounts_total"] >= 2
        assert stats["kpi"]["messages_total"] >= 3
        assert len(stats["trend_7d"]) == 7

        web_resp = client.get("/")
        assert web_resp.status_code == 200
        assert "Xianyu-Hub" in web_resp.text

        # 9. 验证历史对话批量同步与去重
        hist_payload = {
            "account_id": "acc_01",
            "buyer_id": "xy_历史买家",
            "buyer_name": "历史买家",
            "item_title": "闲鱼商品历史测试",
            "item_price": "188.00",
            "messages": [
                {"sender_type": "buyer", "sender_name": "历史买家", "content": "第一句咨询"},
                {"sender_type": "agent", "sender_name": "我方", "content": "第一句回复"},
                {"sender_type": "buyer", "sender_name": "历史买家", "content": "好的我拍下了"},
            ],
        }
        h1 = client.post("/api/conversations/sync-history", json=hist_payload)
        assert h1.status_code == 200
        assert h1.json()["inserted"] == 3
        h2 = client.post("/api/conversations/sync-history", json=hist_payload)
        assert h2.status_code == 200
        assert h2.json()["inserted"] == 0
