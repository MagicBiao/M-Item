"""API 层关键回归：路径穿越、引用校验、记录编辑约束、包年充值汇总。"""
from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.core.config import FRONTEND_DIST
from app.main import app

client = TestClient(app)


def test_health():
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json()["app"] == "M-Item"


# ---- P0：SPA 与 /files 路径穿越 ----
# 注意：httpx 客户端会把裸 ../ 规范化掉，因此用 URL 编码变体测试服务端防护

def test_spa_path_traversal_blocked():
    for path in (
        "/%2e%2e/%2e%2e/backend/app/main.py",
        "/..%2f..%2fbackend/app/main.py",
        "/%2e%2e%2f%2e%2e%2fbackend/app/main.py",
        "/assets/%2e%2e/%2e%2e/backend/app/main.py",
    ):
        r = client.get(path)
        assert r.status_code == 404, f"{path} -> {r.status_code}"
        assert b"SQLite format" not in r.content


def test_files_path_traversal_blocked():
    r = client.get("/files/%2e%2e/%2e%2e/backend/app/main.py")
    assert r.status_code == 404
    r = client.get("/files/..%2f..%2fbackend%2fapp%2fmain.py")
    assert r.status_code == 404


@pytest.mark.skipif(not FRONTEND_DIST.exists(), reason="无前端构建产物")
def test_spa_serves_index_for_routes():
    r = client.get("/items")
    assert r.status_code == 200
    assert b"<!doctype html" in r.content.lower()


# ---- 引用校验 ----

def test_item_with_unknown_tag_rejected():
    r = client.post("/api/items", json={"name": "校验测试", "tag_ids": [99999]})
    assert r.status_code == 400 and "标签" in r.json()["detail"]


def test_ref_to_missing_target_rejected():
    # 先上传一张小图
    import io
    from PIL import Image as PILImage
    buf = io.BytesIO()
    PILImage.new("RGB", (60, 40)).save(buf, "PNG")
    img = client.post("/api/images/upload",
                      files={"files": ("t.png", buf.getvalue(), "image/png")}).json()[0]
    r = client.post("/api/images/refs",
                    json={"image_id": img["id"], "ref_type": "item_photo", "ref_id": 99999})
    assert r.status_code == 400


def test_category_with_missing_icon_image_rejected():
    r = client.post("/api/categories", json={"name": "坏图标", "icon_image_id": 99999})
    assert r.status_code == 400


# ---- 价格与记录 ----

def test_final_price_auto_and_manual():
    # 自动：价格 − 优惠 − 返利 + 到付运费
    it = client.post("/api/items", json={
        "name": "价格测试", "purchase_price": 1000, "discount": 100, "rebate": 50,
        "is_cod": True, "shipping_fee": 20}).json()
    full = client.get(f"/api/items/{it['id']}/full").json()
    assert full["item"]["final_price"] == 870
    assert full["item"]["final_price_manual"] is False
    assert full["value"]["initial_value"] == 870
    # 手动最终价优先
    it2 = client.post("/api/items", json={
        "name": "手动最终价", "purchase_price": 500, "final_price": 450}).json()
    full2 = client.get(f"/api/items/{it2['id']}/full").json()
    assert full2["item"]["final_price"] == 450
    assert full2["item"]["final_price_manual"] is True


def test_recharge_update_keeps_date_and_recalculates():
    it = client.post("/api/items", json={"name": "充值约束", "item_type": "virtual",
                                         "virtual_type": "monthly",
                                         "renew_start_date": "2026-01-01"}).json()
    rec = client.post(f"/api/items/{it['id']}/recharges",
                      json={"price": 100, "record_date": "2025-05-05"}).json()
    # 日期留空 → 保留原值；改价格后总成本同步重算
    r = client.put(f"/api/recharges/{rec['id']}", json={"price": 200, "record_date": None})
    assert r.status_code == 200
    full = client.get(f"/api/items/{it['id']}/full").json()
    assert full["recharges"][0]["record_date"] == "2025-05-05"
    assert full["item"]["total_cost"] == 200
    # 实物不允许充值记录
    physical = client.post("/api/items", json={"name": "实物不能充值"}).json()
    r = client.post(f"/api/items/{physical['id']}/recharges", json={"price": 10})
    assert r.status_code == 400


def test_delete_recharge_recalculates_total_cost():
    """删除充值记录后总成本必须回算（autoflush=False 下不能把已删记录算进去）。"""
    it = client.post("/api/items", json={"name": "删充值回算", "item_type": "virtual",
                                         "virtual_type": "yearly",
                                         "renew_start_date": "2026-01-01"}).json()
    r1 = client.post(f"/api/items/{it['id']}/recharges", json={"price": 300}).json()
    client.post(f"/api/items/{it['id']}/recharges", json={"price": 20})
    assert client.get(f"/api/items/{it['id']}/full").json()["item"]["total_cost"] == 320
    client.delete(f"/api/recharges/{r1['id']}")
    assert client.get(f"/api/items/{it['id']}/full").json()["item"]["total_cost"] == 20


def test_valuation_merges_sale_and_shows_delta():
    it = client.post("/api/items", json={"name": "价值记录测试",
                                         "purchase_price": 300}).json()
    assert client.post(f"/api/items/{it['id']}/valuations",
                       json={"value": 270, "content": "闲鱼市场价",
                             "value_date": "2026-01-01"}).status_code == 200
    full = client.get(f"/api/items/{it['id']}/full").json()
    assert full["valuations"][0]["content"] == "闲鱼市场价"
    assert full["value"]["current_value"] == 270
    assert full["value"]["delta"] == -30  # 当前 270 vs 初始 300
    # 改成上涨
    rec_id = full["valuations"][0]["id"]
    client.put(f"/api/valuations/{rec_id}",
               json={"value": 320, "content": "行情上涨"})
    full = client.get(f"/api/items/{it['id']}/full").json()
    assert full["value"]["current_value"] == 320 and full["value"]["delta"] == 20


def test_item_partial_update_keeps_derived_fields():
    """只提交部分字段时不能把使用次数等派生字段重置（审阅 P2-7）。"""
    it = client.post("/api/items", json={"name": "部分更新"}).json()
    client.post(f"/api/items/{it['id']}/usages", json={"action": "use_count", "count_delta": 3})
    assert client.put(f"/api/items/{it['id']}", json={"name": "改名"}).status_code == 200
    full = client.get(f"/api/items/{it['id']}/full").json()
    assert full["item"]["name"] == "改名"
    assert full["item"]["use_count"] == 3


def test_usage_status_change_validates_status():
    it = client.post("/api/items", json={"name": "状态校验"}).json()
    for bad in ("child", "bogus"):
        r = client.post(f"/api/items/{it['id']}/usages",
                        json={"action": "status_change", "to_status": bad})
        assert r.status_code == 400
    assert client.get(f"/api/items/{it['id']}/full").json()["item"]["status"] == "idle"


def test_usage_status_change_honors_record_date():
    """补录历史状态时，记录日期（实际操作日）不能被忽略（审阅 P1-7）。"""
    it = client.post("/api/items", json={"name": "补录状态"}).json()
    client.post(f"/api/items/{it['id']}/usages",
                json={"action": "status_change", "to_status": "lent",
                      "record_date": "2025-03-01", "display_date": "2025-03-02"})
    recs = client.get(f"/api/items/{it['id']}/full").json()["usages"]
    assert recs[0]["record_date"] == "2025-03-01"
    assert recs[0]["display_date"] == "2025-03-02"


def test_usage_action_change_rejected():
    it = client.post("/api/items", json={"name": "使用记录约束"}).json()
    client.post(f"/api/items/{it['id']}/usages", json={"action": "use_count", "count_delta": 2})
    full = client.get(f"/api/items/{it['id']}/full").json()
    rec_id = full["usages"][0]["id"]
    r = client.put(f"/api/usages/{rec_id}", json={"action": "status_change"})
    assert r.status_code == 400
    # 次数与备注仍可编辑（次数会同步回退重算）
    r2 = client.put(f"/api/usages/{rec_id}", json={"action": "use_count", "count_delta": 3, "notes": "修正"})
    assert r2.status_code == 200
    assert client.get(f"/api/items/{it['id']}/full").json()["item"]["use_count"] == 3


def test_usage_status_change_edit_rejected():
    it = client.post("/api/items", json={"name": "状态记录约束"}).json()
    client.post(f"/api/items/{it['id']}/usages",
                json={"action": "status_change", "to_status": "lent"})
    full = client.get(f"/api/items/{it['id']}/full").json()
    rec_id = full["usages"][0]["id"]
    r = client.put(f"/api/usages/{rec_id}",
                   json={"action": "status_change", "to_status": "idle"})
    assert r.status_code == 400
    # 备注和日期仍可编辑
    r2 = client.put(f"/api/usages/{rec_id}",
                    json={"action": "status_change", "notes": "改备注"})
    assert r2.status_code == 200


# ---- 包年充值汇总（P2-15 后端口径）----

def test_yearly_recharge_sums_total_cost():
    it = client.post("/api/items", json={"name": "包年充值测试", "item_type": "virtual",
                                         "virtual_type": "yearly",
                                         "renew_start_date": str(date.today())}).json()
    client.post(f"/api/items/{it['id']}/recharges", json={"price": 300})
    client.post(f"/api/items/{it['id']}/recharges", json={"price": 20})
    full = client.get(f"/api/items/{it['id']}/full").json()
    assert full["item"]["total_cost"] == 320


# ---- 批量删除父子同选去重（P2-14）----

def test_batch_delete_parent_and_child_count():
    parent = client.post("/api/items", json={"name": "批量父"}).json()
    child = client.post("/api/items", json={"name": "批量子"},
                        params={"parent_item_id": parent["id"]}).json()
    r = client.post("/api/items/batch",
                    json={"ids": [parent["id"], child["id"]], "action": "delete"}).json()
    assert r["count"] == 2  # 只删一次，不重复计数


# ---- 状态规则（v1.2）：新建闲置 / 挂靠变 child 且状态锁定 ----

def test_new_item_defaults_to_idle():
    it = client.post("/api/items", json={"name": "新建即闲置"}).json()
    full = client.get(f"/api/items/{it['id']}/full").json()
    assert full["item"]["status"] == "idle"


def test_attach_locks_child_status_and_detach_restores_idle():
    parent = client.post("/api/items", json={"name": "主物品"}).json()
    child = client.post("/api/items", json={"name": "待挂靠物品"}).json()
    # 挂靠前可自由改状态
    assert client.post(f"/api/items/{child['id']}/status",
                       json={"status": "lent"}).status_code == 200
    # 挂靠后状态清空为 child
    assert client.post(f"/api/items/{child['id']}/move",
                       json={"parent_id": parent["id"]}).status_code == 200
    full = client.get(f"/api/items/{child['id']}/full").json()
    assert full["item"]["status"] == "child"
    assert full["item"]["parent_item_id"] == parent["id"]
    # 子物品状态不可单独修改（单条与使用记录两条路径都拒绝）
    r = client.post(f"/api/items/{child['id']}/status", json={"status": "in_use"})
    assert r.status_code == 400 and "子物品" in r.json()["detail"]
    r = client.post(f"/api/items/{child['id']}/usages",
                    json={"action": "status_change", "to_status": "in_use"})
    assert r.status_code == 400
    # 批量改状态跳过子物品
    r = client.post("/api/items/batch", json={
        "ids": [child["id"]], "action": "status", "status": "fault"}).json()
    assert r["count"] == 0 and r["skipped"] == 1
    # 解除挂靠恢复闲置
    assert client.post(f"/api/items/{child['id']}/move", json={"parent_id": None}).status_code == 200
    assert client.get(f"/api/items/{child['id']}/full").json()["item"]["status"] == "idle"


def test_create_child_via_parent_param_is_child_status():
    parent = client.post("/api/items", json={"name": "父"}).json()
    child = client.post("/api/items", json={"name": "直建子物品"},
                        params={"parent_item_id": parent["id"]}).json()
    assert client.get(f"/api/items/{child['id']}/full").json()["item"]["status"] == "child"


def test_plan_feature_removed():
    assert client.get("/api/plans").status_code == 404
    # 有前端构建产物时 SPA 兜底只有 GET，POST 会由路由层返回 405；两者都说明接口已不存在
    assert client.post("/api/plans", json={"title": "x"}).status_code in (404, 405)
    # 计划附件引用类型也已下线
    assert client.post("/api/images/refs", json={
        "image_id": 1, "ref_type": "plan_attachment", "ref_id": 1}).status_code == 422


# ---- 待办部分更新不丢关联（v2 审阅 N1）----

def test_todo_partial_update_keeps_item_link():
    it = client.post("/api/items", json={"name": "待办关联物品"}).json()
    td = client.post("/api/todos", json={"title": "有关联的待办", "item_id": it["id"]}).json()
    # 前端勾选完成只发 {done: true}
    assert client.put(f"/api/todos/{td['id']}", json={"done": True}).status_code == 200
    row = next(t for t in client.get("/api/todos", params={"done": True}).json()
               if t["id"] == td["id"])
    assert row["item_id"] == it["id"] and row["item_name"] == "待办关联物品"
    # 显式传 null 才解除关联；kind 传非法值被拒绝
    client.put(f"/api/todos/{td['id']}", json={"item_id": None, "done": False})
    row = next(t for t in client.get("/api/todos").json() if t["id"] == td["id"])
    assert row["item_id"] is None
    assert client.put(f"/api/todos/{td['id']}", json={"kind": "haha"}).status_code == 422


# ---- 登录限速（P1-6）与改密轮换 secret（P1-5）----

def test_login_rate_limit_and_secret_rotation():
    client.post("/api/settings/password", json={"new_password": "test-pass-123"})
    client.post("/api/settings/auth", json={"enabled": True})  # 密码已存在，可开启
    tok = client.post("/api/auth/login", json={"password": "test-pass-123"}).json()["token"]
    assert tok
    try:
        # 正常登录可用
        assert client.get("/api/settings",
                          headers={"Authorization": f"Bearer {tok}"}).status_code == 200
        # 改密轮换 token_secret：旧 token 立即失效（P1-5）
        r = client.post("/api/settings/password",
                        json={"old_password": "test-pass-123", "new_password": "test-pass-456"},
                        headers={"Authorization": f"Bearer {tok}"})
        assert r.status_code == 200
        assert client.get("/api/settings",
                          headers={"Authorization": f"Bearer {tok}"}).status_code == 401
        tok2 = client.post("/api/auth/login", json={"password": "test-pass-456"}).json()["token"]
        assert tok2

        # 连续失败 5 次触发限速（P1-6）
        for _ in range(5):
            r = client.post("/api/auth/login", json={"password": "wrong-pass"})
            assert r.status_code == 401
        r = client.post("/api/auth/login", json={"password": "test-pass-456"})
        assert r.status_code == 429  # 锁定期内正确密码也拒绝
    finally:
        client.post("/api/settings/auth", json={"enabled": False},
                    headers={"Authorization": f"Bearer {tok2}"} if tok2 else {})
