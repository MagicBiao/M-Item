"""MCP（AI 接入）测试：工具行为 + HTTP 端点鉴权（不依赖外部网络）。

工具测试直接调用 FastMCP 工具函数（与 HTTP 传输无关）；
HTTP 测试用 TestClient 触发 lifespan（MCP 会话管理器随应用启动）。
"""
import asyncio
import json

from fastapi.testclient import TestClient
from mcp.server.fastmcp.exceptions import ToolError

from app.main import app
from app.mcp_server import mcp

MCP_HEADERS = {"Accept": "application/json, text/event-stream"}

INITIALIZE = {
    "jsonrpc": "2.0", "id": 1, "method": "initialize",
    "params": {
        "protocolVersion": "2025-06-18", "capabilities": {},
        "clientInfo": {"name": "pytest", "version": "1.0"},
    },
}

# 普通 API（设置页令牌接口等）用的客户端：不需要 lifespan
client = TestClient(app)


def _call(name: str, arguments: dict | None = None):
    """调用 MCP 工具并解析返回值（文本内容时反序列化为 dict/list）。"""
    result = asyncio.run(mcp.call_tool(name, arguments or {}))
    if isinstance(result, list):
        content = result[0]
        return json.loads(content.text)
    return result


def _token() -> str:
    return client.get("/api/settings/mcp").json()["token"]


def test_mcp_tools_registered():
    names = {t.name for t in asyncio.run(mcp.list_tools())}
    assert {"list_items", "get_item", "create_item", "update_item", "set_item_status",
            "attach_item", "detach_item", "delete_item", "add_recharge", "add_valuation",
            "get_overview"} <= names
    assert "add_sale" not in names  # 售出记录已并入价值记录


def test_mcp_create_item_is_idle_and_attach_locks_status():
    item = _call("create_item", {"name": "MCP 测试物品", "purchase_price": 99})
    assert item["status"] == "idle"
    parent = _call("create_item", {"name": "MCP 测试主物品"})
    attached = _call("attach_item", {"item_id": item["id"], "parent_id": parent["id"]})
    assert attached["status"] == "child"
    # 子物品状态不可修改
    try:
        _call("set_item_status", {"item_id": item["id"], "status": "in_use"})
        raise AssertionError("子物品状态应被拒绝")
    except ToolError as e:
        assert "子物品" in str(e)
    # 解除挂靠恢复闲置
    assert _call("detach_item", {"item_id": item["id"]})["status"] == "idle"
    assert _call("delete_item", {"item_id": item["id"]})["deleted"] == 1
    assert _call("delete_item", {"item_id": parent["id"]})["deleted"] == 1


def test_mcp_price_and_valuation_flow():
    item = _call("create_item", {"name": "MCP 价格测试", "purchase_price": 1000,
                                 "discount": 100, "rebate": 50, "is_cod": True,
                                 "shipping_fee": 20})
    assert item["final_price"] == 870
    detail = _call("get_item", {"item_id": item["id"]})
    assert detail["price"]["final_price"] == 870
    assert detail["price"]["is_cod"] is True
    # 价值记录（合并售出）：内容 + 价格
    rec = _call("add_valuation", {"item_id": item["id"], "value": 800,
                                  "content": "闲鱼市场价"})
    assert rec["current_value"] == 800 and rec["delta"] == -70
    detail = _call("get_item", {"item_id": item["id"]})
    assert detail["valuations"][0]["content"] == "闲鱼市场价"
    assert detail["value"]["current_value"] == 800
    # 充值记录只允许订阅型虚拟物品
    physical_recharge = None
    try:
        _call("add_recharge", {"item_id": item["id"], "price": 10})
    except ToolError as e:
        physical_recharge = str(e)
    assert physical_recharge and "虚拟物品" in physical_recharge
    _call("delete_item", {"item_id": item["id"]})


def test_mcp_http_auth_flow():
    """HTTP 端点鉴权全流程：令牌、重置、开关。

    注意：MCP 会话管理器每个进程只能启动一次（生产即一次启动），
    因此所有需要真实传输的断言都放在同一个 TestClient 生命周期内。
    """
    token = _token()
    # 无令牌 / 错令牌 → 401（鉴权在传输层之前，无需启动会话管理器）
    for headers in ({}, {"Authorization": "Bearer wrong-token"}):
        r = client.post("/mcp", json=INITIALIZE, headers={**MCP_HEADERS, **headers})
        assert r.status_code == 401

    with TestClient(app) as c:
        # 正确令牌 → initialize 成功
        r = c.post("/mcp", json=INITIALIZE,
                   headers={**MCP_HEADERS, "Authorization": f"Bearer {token}"})
        assert r.status_code == 200, r.text
        assert "protocolVersion" in r.text

        # 重置令牌：旧令牌 401，新令牌可用
        new = client.post("/api/settings/mcp/rotate").json()["token"]
        assert new and new != token
        r = client.post("/mcp", json=INITIALIZE,
                        headers={**MCP_HEADERS, "Authorization": f"Bearer {token}"})
        assert r.status_code == 401
        r = c.post("/mcp", json=INITIALIZE,
                   headers={**MCP_HEADERS, "Authorization": f"Bearer {new}"})
        assert r.status_code == 200, r.text

        # 设置页关闭 MCP → 403；重新开启
        assert client.put("/api/settings/mcp", json={"enabled": False}).status_code == 200
        try:
            r = client.post("/mcp", json=INITIALIZE,
                            headers={**MCP_HEADERS, "Authorization": f"Bearer {new}"})
            assert r.status_code == 403
        finally:
            client.put("/api/settings/mcp", json={"enabled": True})