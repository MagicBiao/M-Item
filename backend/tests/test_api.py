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


# ---- 记录编辑约束 ----

def test_purchase_update_keeps_date_and_type():
    it = client.post("/api/items", json={"name": "记录约束测试"}).json()
    rec = client.post(f"/api/items/{it['id']}/purchases",
                      json={"price": 100, "record_date": "2025-05-05"}).json()
    # 日期留空 → 保留原值；record_type 传别的值也不生效
    r = client.put(f"/api/purchases/{rec['id']}",
                   json={"price": 200, "record_date": None, "record_type": "recharge"})
    assert r.status_code == 200
    full = client.get(f"/api/items/{it['id']}/full").json()
    assert full["purchases"][0]["record_date"] == "2025-05-05"
    assert full["purchases"][0]["record_type"] == "purchase"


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
    client.post(f"/api/items/{it['id']}/purchases",
                json={"record_type": "recharge", "price": 300})
    client.post(f"/api/items/{it['id']}/purchases",
                json={"record_type": "recharge", "price": 20})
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


# ---- 计划删除清理附件引用（P2-12）----

def test_plan_delete_clears_attachment_refs():
    import io
    from PIL import Image as PILImage
    plan = client.post("/api/plans", json={"title": "附件清理"}).json()
    buf = io.BytesIO()
    PILImage.new("RGB", (50, 50)).save(buf, "PNG")
    img = client.post("/api/images/upload",
                      files={"files": ("p.png", buf.getvalue(), "image/png")}).json()[0]
    client.post("/api/images/refs",
                json={"image_id": img["id"], "ref_type": "plan_attachment", "ref_id": plan["id"]})
    base = client.get("/api/images/stats").json()["orphan_count"]
    client.delete(f"/api/plans/{plan['id']}")
    assert client.get("/api/images/stats").json()["orphan_count"] == base + 1  # 计划删除后图片回到未使用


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
