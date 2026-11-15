"""M-Item API 冒烟测试：覆盖核心链路。

用法：先启动后端，再运行 python scripts/smoke_test.py [BASE_URL]
全部通过输出 ALL PASSED 并退出码 0；任何断言失败立即退出码 1。
"""
import io
import sys

import httpx
from PIL import Image as PILImage

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
# trust_env=False：本机 NO_PROXY 含 [::1] 等异常值时 httpx 解析会崩（v2 审阅环境备注），
# 本地回环地址本就不需要代理
client = httpx.Client(base_url=BASE, timeout=30, trust_env=False)

_passed = 0


def check(cond, msg):
    global _passed
    if not cond:
        print(f"FAIL: {msg}")
        sys.exit(1)
    _passed += 1
    print(f"  ok - {msg}")


def jpost(url, **kw):
    r = client.post(url, **kw)
    check(r.status_code < 400, f"POST {url} -> {r.status_code} {r.text[:200] if r.status_code >= 400 else ''}")
    return r.json() if r.content else {}


def jget(url, **kw):
    r = client.get(url, **kw)
    check(r.status_code < 400, f"GET {url} -> {r.status_code}")
    return r.json()


def jput(url, **kw):
    r = client.put(url, **kw)
    check(r.status_code < 400, f"PUT {url} -> {r.status_code} {r.text[:200] if r.status_code >= 400 else ''}")
    return r.json() if r.content else {}


def jdel(url, expect_fail=False):
    r = client.delete(url)
    if expect_fail:
        check(r.status_code == 400, f"DELETE {url} 正确拒绝 -> {r.json().get('detail')}")
    else:
        check(r.status_code < 400, f"DELETE {url} -> {r.status_code}")
        return r.json() if r.content else {}


print("== 1. 健康检查 ==")
h = jget("/api/health")
check(h["app"] == "M-Item", "应用名 M-Item")
check(jget("/api/auth/status")["enabled"] in (True, False), "auth status 可访问")

print("== 1.5 安全回归：路径穿越 / 上传限制 ==")
# 注：httpx 会把裸 ../ 规范化掉，服务端防护用 URL 编码变体验证（裸路径可用 curl --path-as-is 验证）
for p in ("/%2e%2e/%2e%2e/backend/app/main.py", "/..%2f..%2fbackend/app/main.py",
          "/%2e%2e%2f%2e%2e%2fbackend/app/main.py", "/files/%2e%2e/%2e%2e/backend/app/main.py",
          "/files/..%2f..%2fbackend%2fapp%2fmain.py"):
    r = client.get(p)
    check(r.status_code == 404, f"路径穿越被拦截 {p} -> {r.status_code}")
big = b"\x89PNG\r\n\x1a\n" + b"\x00" * (20 * 1024 * 1024)
r = client.post("/api/images/upload", files={"files": ("big.png", big, "image/png")})
check(r.status_code == 400, f"超过 20MB 上传被拒绝 -> {r.status_code}")

print("== 2. 分类/标签/位置 ==")
cat_root = jpost("/api/categories", json={"name": "数码"})
cat_pc = jpost("/api/categories", json={"name": "电脑", "parent_id": cat_root["id"], "icon": "Monitor"})
tree = jget("/api/categories/tree")
check(any(c["id"] == cat_root["id"] and c["children"] for c in tree), "分类树嵌套正确")

tag = jpost("/api/tags", json={"name": "常用", "color": "#409EFF"})
jpost("/api/tags", json={"name": "_hidden_test", "is_hidden": True})
check(any(t["is_hidden"] for t in jget("/api/tags")), "隐藏标签存在")

loc_home = jpost("/api/locations", json={"name": "家"})
loc_room = jpost("/api/locations", json={"name": "书房", "parent_id": loc_home["id"]})
loc_box = jpost("/api/locations", json={"name": "盒子A", "parent_id": loc_room["id"]})
ltree = jget("/api/locations/tree")
check(ltree[0]["code"].isdigit() and ltree[0]["children"][0]["children"][0]["code"].count("-") == 2,
      f"位置编号自动生成: {ltree[0]['code']} -> {ltree[0]['children'][0]['children'][0]['code']}")

print("== 3. 物品 + 购买记录 + 价值 ==")
item = jpost("/api/items", json={
    "name": "MacBook Pro", "category_id": cat_pc["id"], "location_id": loc_box["id"],
    "purchase_date": "2025-01-01", "purchase_price": 10000,
    "pricing_method": "daily", "tag_ids": [tag["id"]], "sn_code": "C02TEST1234",
})
child = jpost("/api/items", json={"name": "外接内存条", "purchase_price": 800}, params={"parent_item_id": item["id"]})
pur = jpost(f"/api/items/{item['id']}/purchases", json={
    "platform": "京东", "account": "main", "price": 10000, "discount": 500,
    "rebate": 100, "ecards_used": 200, "is_cod": False, "shipping_fee": 20,
})
check(pur["final_price"] == 9220, f"购买最终价自动计算 10000-500-100-200+20=9220, got {pur['final_price']}")
jput(f"/api/purchases/{pur['id']}", json={
    "record_type": "purchase", "price": 10000, "discount": 500, "rebate": 100,
    "ecards_used": 200, "shipping_fee": 20, "record_date": "2025-01-01", "final_price": 9000,
})
full = jget(f"/api/items/{item['id']}/full")
check(full["purchases"][0]["final_price"] == 9000 and full["purchases"][0]["final_price_manual"],
      "最终价可手动覆盖")
val = jget(f"/api/items/{item['id']}/value")
check(val["cost"] == 9000 and val["method"] == "daily" and val["days"] and val["daily_price"] > 0,
      f"日均价计算: cost={val['cost']} days={val['days']} daily={val['daily_price']}")

print("== 4. 使用记录 ==")
jpost(f"/api/items/{item['id']}/usages", json={"action": "use_count", "count_delta": 3, "display_date": "2025-02-01"})
full = jget(f"/api/items/{item['id']}/full")
check(full["item"]["use_count"] == 3, "use_count 累加")
jpost(f"/api/items/{item['id']}/usages", json={"action": "status_change", "to_status": "lent",
                                               "display_date": "2025-03-01", "notes": "借给同事"})
full = jget(f"/api/items/{item['id']}/full")
check(full["item"]["status"] == "lent" and full["usages"][0]["display_date"] == "2025-03-01",
      "状态变更写入使用记录（记录日期与显示日期分离）")

print("== 4.5 价值记录 ==")
jpost(f"/api/items/{item['id']}/valuations", json={"value_date": "2026-01-01", "value": 7500, "notes": "电池老化贬值"})
jpost(f"/api/items/{item['id']}/valuations", json={"value_date": "2026-06-01", "value": 7000, "notes": "屏幕划痕再贬值"})
full = jget(f"/api/items/{item['id']}/full")
check(len(full["valuations"]) == 2, "价值记录列表")
val = jget(f"/api/items/{item['id']}/value")
check(val["cost"] == 7000, f"价值计算使用最新价值记录 7000, got {val['cost']}")
check(val["daily_price"] and abs(val["daily_price"] - 7000 / val["days"]) < 0.01, "日均价基于最新价值记录")
listed = jget("/api/items", params={"keyword": "MacBook"})
check(listed["items"][0]["final_cost"] == 7000, "列表价格列使用最新价值记录")
vr = full["valuations"][0]
jput(f"/api/valuations/{vr['id']}", json={"value_date": "2026-06-01", "value": 6800, "notes": "再贬"})
check(jget(f"/api/items/{item['id']}/value")["cost"] == 6800, "编辑价值记录生效")
jdel(f"/api/valuations/{full['valuations'][1]['id']}")
check(jget(f"/api/items/{item['id']}/value")["cost"] == 6800, "删除旧记录后使用剩余最新记录 6800")

print("== 5. 售出级联（主/子物品）==")
r = client.post(f"/api/items/{child['id']}/sales", json={"deal_price": 100})
check(r.status_code == 400, "子物品禁止直接售出")
jpost(f"/api/items/{item['id']}/sales", json={
    "channel": "闲鱼", "account": "main", "buyer_info": "张三 138xxxx 京A12345",
    "deal_price": 8500, "is_cod": False, "shipping_fee": 15, "commission": 60,
    "refunded_to_buyer": 100, "has_dispute": True,
})
full = jget(f"/api/items/{item['id']}/full")
sale = full["sales"][0]
check(sale["final_price"] == 8500 - 15 - 60 - 100, f"售出最终价自动计算, got {sale['final_price']}")
check(full["item"]["status"] == "sold", "主物品置为售出")
child_full = jget(f"/api/items/{child['id']}/full")
check(child_full["item"]["status"] == "sold" and child_full["sold_via_parent"],
      "子物品随主物品售出并记录来源")
child_list = jget("/api/items", params={"parent": "top"})
check(all(i["id"] != child["id"] for i in child_list["items"]), "顶层过滤 parent=top")

print("== 6. 虚拟物品：包月 / 单次 / 永久 ==")
from datetime import date, timedelta


def _add_months(d, months):
    """与后端 values._add_months 相同的月末截断逻辑，用于动态推算期望值。"""
    def dim(y, m):
        if m == 2:
            leap = y % 4 == 0 and (y % 100 != 0 or y % 400 == 0)
            return 29 if leap else 28
        return [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][m - 1]
    y = d.year + (d.month - 1 + months) // 12
    m = (d.month - 1 + months) % 12 + 1
    from datetime import date as _date
    return _date(y, m, min(d.day, dim(y, m)))


def expect_periodic(start, step):
    """包月/包年提醒日：按后端边界推进规则动态计算期望值（不再写死日期）。"""
    t = date.today()
    if start > t:
        return start
    m0 = (t.year - start.year) * 12 + (t.month - start.month)
    boundaries = m0 // step
    last = _add_months(start, boundaries * step)
    total = boundaries * step if last >= t else (boundaries + 1) * step
    return _add_months(start, total)


# 包月：开始日期取 45 天前，期望下次续费日按整月推进动态计算
monthly_start = (date.today() - timedelta(days=45)).isoformat()
sub = jpost("/api/items", json={"name": "GPT 会员", "item_type": "virtual",
                                "virtual_type": "monthly", "renew_start_date": monthly_start})
jpost(f"/api/items/{sub['id']}/purchases", json={"record_type": "recharge", "title": "会员一个月",
                                                 "price": 140, "record_date": monthly_start})
jpost(f"/api/items/{sub['id']}/purchases", json={"record_type": "recharge", "title": "充值 50 元 token",
                                                 "price": 50})
sub_full = jget(f"/api/items/{sub['id']}/full")
check(sub_full["item"]["total_cost"] == 190, f"包月总成本自动汇总 190, got {sub_full['item']['total_cost']}")
expect = expect_periodic(date.today() - timedelta(days=45), 1).isoformat()
check(sub_full["value"]["next_renewal"] == expect,
      f"包月下次续费日 {expect}, got {sub_full['value']['next_renewal']}")

onetime = jpost("/api/items", json={"name": "年费会员码", "item_type": "virtual",
                                    "virtual_type": "onetime",
                                    "renew_start_date": (date.today() + timedelta(days=15)).isoformat()})
ot_full = jget(f"/api/items/{onetime['id']}/full")
ot_expect = (date.today() + timedelta(days=15)).isoformat()
check(ot_full["value"]["next_renewal"] == ot_expect, f"单次到期日提醒 {ot_expect}, got {ot_full['value']['next_renewal']}")

yearly = jpost("/api/items", json={"name": "Office 包年", "item_type": "virtual",
                                   "virtual_type": "yearly",
                                   "renew_start_date": (date.today() - timedelta(days=500)).isoformat()})
y_full = jget(f"/api/items/{yearly['id']}/full")
y_expect = expect_periodic(date.today() - timedelta(days=500), 12).isoformat()
check(y_full["value"]["next_renewal"] == y_expect,
      f"包年下次提醒 {y_expect}, got {y_full['value']['next_renewal']}")

key = jpost("/api/items", json={"name": "Unraid Key", "item_type": "virtual",
                                "virtual_type": "permanent", "purchase_price": 399,
                                "pricing_method": "daily", "purchase_date": "2025-06-01"})
key_full = jget(f"/api/items/{key['id']}/full")
check(key_full["value"]["next_renewal"] is None, "永久类型无提醒日")
check(key["id"] > 0, "永久虚拟物品创建")

jpost(f"/api/items/{key['id']}/status", json={"status": "disabled"})
check(jget(f"/api/items/{key['id']}/full")["item"]["status"] == "disabled", "停用状态设置")
dash_mid = jget("/api/stats/dashboard")
check(all(s["id"] != key["id"] for s in dash_mid["subscriptions"]), "停用虚拟物品不再续费提醒")
jpost(f"/api/items/{key['id']}/status", json={"status": "in_use"})

print("== 7. 图片管线 ==")
buf = io.BytesIO()
PILImage.new("RGB", (4000, 3000), (120, 160, 220)).save(buf, "JPEG", quality=95)
r = client.post("/api/images/upload", files={"files": ("test.jpg", buf.getvalue(), "image/jpeg")})
check(r.status_code < 400, f"上传成功 {r.text[:150] if r.status_code >= 400 else ''}")
img = r.json()[0]
check(img["width"] == 1920 and img["ext"] == ".webp", f"统一处理 1920px WebP, got {img['width']}x{img['height']} {img['ext']}")
check(img["thumb_url"] and img["thumb_url"] != img["url"], "生成缩略图")
jpost("/api/images/refs", json={"image_id": img["id"], "ref_type": "item_photo", "ref_id": item["id"]})
stats = jget("/api/images/stats")
check(stats["orphan_count"] == 0, "引用后无孤儿")
cleanup = jpost("/api/images/cleanup", json={})
check(cleanup["deleted"] == 0, "清理不影响已引用图片")
ref_id = jget(f"/api/items/{item['id']}/full")["images"]["photos"][0]["ref_id"]
jdel(f"/api/images/refs/{ref_id}")
stats = jget("/api/images/stats")
check(stats["orphan_count"] == 1, "移除引用后成为孤儿")
jpost("/api/images/cleanup", json={})
check(jget("/api/images/stats")["orphan_count"] == 0, "孤儿清理成功")

# 系统图片保护：不计孤儿、清理跳过、禁止删除
sys_buf = io.BytesIO()
PILImage.new("RGB", (600, 400), (90, 200, 120)).save(sys_buf, "PNG")
sys_img = client.post("/api/images/upload",
                      files={"files": ("sys.png", sys_buf.getvalue(), "image/png")}).json()[0]
jpost(f"/api/images/{sys_img['id']}/system", json={"is_system": True})
check(jget("/api/images/stats")["orphan_count"] == 0, "系统图片不计入孤儿")
r = jpost("/api/images/cleanup", json={"image_ids": [sys_img["id"]]})
check(r["deleted"] == 0, "清理跳过系统图片")
r = client.delete(f"/api/images/{sys_img['id']}")
check(r.status_code == 400, "系统图片禁止删除")

# 图标模式
buf2 = io.BytesIO()
PILImage.new("RGB", (1000, 700), (255, 180, 80)).save(buf2, "PNG")
icon = client.post("/api/images/upload", params={"mode": "icon"},
                   files={"files": ("icon.png", buf2.getvalue(), "image/png")}).json()[0]
check(icon["width"] == 256 and icon["height"] == 256, "图标模式方形裁切 256px")

print("== 8. 待办 / 计划 ==")
todo = jpost("/api/todos", json={"title": "卖掉旧显示器", "kind": "do", "item_id": item["id"]})
jput(f"/api/todos/{todo['id']}", json={"done": True})
todos = jget("/api/todos", params={"done": False})
check(all(t["id"] != todo["id"] for t in todos), "待办完成过滤")
want = jpost("/api/todos", json={"title": "买新空调", "kind": "want"})
check(want["id"] > 0, "想要创建")

plan = jpost("/api/plans", json={"title": "给朋友装机的计划", "content": "# 需求\n游戏为主，预算 8000"})
jpost(f"/api/plans/{plan['id']}/tasks", json={"content": "买机箱"})
jpost(f"/api/plans/{plan['id']}/tasks", json={"content": "买电源", "done": True})
jpost(f"/api/plans/{plan['id']}/items", json={"item_id": item["id"]})
pfull = jget(f"/api/plans/{plan['id']}/full")
check(len(pfull["tasks"]) == 2 and pfull["totals"]["purchase_sum"] == 6800,
      f"计划任务+关联物品金额小计（价值记录覆盖购入价）, got {pfull['totals']}")

print("== 9. 批量操作 / 保护规则 ==")
b = jpost("/api/items/batch", json={"ids": [sub["id"], key["id"]], "action": "tag", "tag_ids": [tag["id"]]})
check(b["count"] == 2, "批量打标签")
b = jpost("/api/items/batch", json={"ids": [key["id"]], "action": "status", "status": "idle"})
check(b["count"] == 1, "批量改状态")
jdel(f"/api/categories/{cat_pc['id']}", expect_fail=True)  # 分类下有物品
jdel(f"/api/locations/{loc_room['id']}", expect_fail=True)  # 位置下有物品
key_full = jget(f"/api/items/{key['id']}/full")
jpost(f"/api/items/{key['id']}/move", json={"parent_id": item["id"]})
kf = jget(f"/api/items/{key['id']}/full")
check(kf["item"]["parent_item_id"] == item["id"], "物品挂靠")
jpost(f"/api/items/{key['id']}/move", json={"parent_id": None})
r = client.post(f"/api/items/{item['id']}/move", json={"parent_id": child["id"]})
check(r.status_code == 400, "禁止挂靠到自己子物品（防环）")

print("== 10. 总览 / 备份 / 设置 ==")
dash = jget("/api/stats/dashboard")
check(dash["status_counts"]["sold"] >= 2 and dash["asset_value"] >= 0, f"总览统计 ok: {dash['status_counts']}")
check(len(dash["subscriptions"]) >= 1, "续费提醒")
s = jput("/api/settings", json={"image": {"max_edge": 1600, "quality": 80, "thumb_edge": 480},
                                "appearance": {"theme_color": "#4F6EF2", "dark": False}})
s = jget("/api/settings")
check(s["image"]["max_edge"] == 1600, "设置读写")
jput("/api/settings", json={"image": {"max_edge": 1920, "quality": 82, "thumb_edge": 480}})
r = client.get("/api/settings/backup")
check(r.status_code == 200 and len(r.content) > 0, "数据库备份下载")

print("== 11. 删除清理 ==")
jdel(f"/api/items/{item['id']}")
check(client.get(f"/api/items/{item['id']}",).status_code == 404, "删除物品后 404")

print(f"\nALL PASSED ({_passed} checks)")
