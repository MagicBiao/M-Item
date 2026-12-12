"""填充演示数据（可重复运行前先清空 data/mitem.db）。"""
import io
import sys

import httpx
from PIL import Image, ImageDraw

c = httpx.Client(base_url=sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000",
                 timeout=30, trust_env=False)


def img_data(color):
    im = Image.new("RGB", (1600, 1200), color)
    d = ImageDraw.Draw(im)
    d.ellipse([500, 350, 1100, 850], fill=tuple(min(255, x + 60) for x in color))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=90)
    return buf.getvalue()


cat_digital = c.post("/api/categories", json={"name": "数码设备", "icon": "Iphone"}).json()["id"]
cat_pc = c.post("/api/categories", json={"name": "电脑配件", "parent_id": cat_digital, "icon": "Cpu"}).json()["id"]
cat_tool = c.post("/api/categories", json={"name": "工具", "icon": "Scissor"}).json()["id"]
cat_sub = c.post("/api/categories", json={"name": "订阅服务", "icon": "CreditCard"}).json()["id"]

loc_home = c.post("/api/locations", json={"name": "家"}).json()["id"]
loc_desk = c.post("/api/locations", json={"name": "书房桌面", "parent_id": loc_home}).json()["id"]
loc_shelf = c.post("/api/locations", json={"name": "货架一", "parent_id": loc_home}).json()["id"]
loc_box = c.post("/api/locations", json={"name": "零件盒", "parent_id": loc_shelf}).json()["id"]

t1 = c.post("/api/tags", json={"name": "常用", "color": "#4F6EF2"}).json()["id"]
t2 = c.post("/api/tags", json={"name": "贵重"}).json()["id"]


def add_item(**kw):
    return c.post("/api/items", json=kw).json()["id"]


def set_status(item_id, status):
    """新建物品默认闲置；演示数据里把常用物品设为对应状态，让总览更有代表性。"""
    c.post(f"/api/items/{item_id}/status", json={"status": status})


def add_photo(item_id, color):
    r = c.post("/api/images/upload", files={"files": ("demo.jpg", img_data(color), "image/jpeg")})
    image_id = r.json()[0]["id"]
    c.post("/api/images/refs", json={"image_id": image_id, "ref_type": "item_photo", "ref_id": item_id})


def add_value(item_id, when, value, content):
    """价值记录：时间 + 内容 + 价格（v1.2 起合并了原售出记录）。"""
    c.post(f"/api/items/{item_id}/valuations",
           json={"value_date": when, "value": value, "content": content})


laptop = add_item(name="MacBook Pro 14", category_id=cat_digital, location_id=loc_desk,
                  purchase_date="2024-03-15", purchase_price=14999, pricing_method="daily",
                  tag_ids=[t1, t2], warranty_end="2027-03-15", sn_code="C02XY1234567",
                  model="Mac14,5", notes="M3 Pro 18G/512G，主要开发用")
set_status(laptop, "in_use")
add_photo(laptop, (60, 90, 200))
add_value(laptop, "2026-06-01", 9800, "闲鱼市场价")
add_value(laptop, "2026-11-20", 9200, "新款发布，价格走低")

phone = add_item(name="iPhone 15", category_id=cat_digital, location_id=loc_desk,
                 purchase_date="2023-10-01", purchase_price=5999, discount=300,
                 rebate=50, pricing_method="daily", tag_ids=[t2])
set_status(phone, "sold")
add_photo(phone, (240, 90, 90))
add_value(phone, "2026-10-08", 3200, "出闲鱼")

ram = add_item(name="金士顿 DDR5 内存条", purchase_price=899, pricing_method="none",
               category_id=cat_pc, purchase_date="2024-04-01")
c.post(f"/api/items/{ram}/move", json={"parent_id": laptop})
add_photo(ram, (90, 180, 90))

drill = add_item(name="电动螺丝刀套装", category_id=cat_tool, location_id=loc_box,
                 purchase_date="2022-06-20", purchase_price=329, pricing_method="per_use")
c.post(f"/api/items/{drill}/status", json={"status": "idle"})
for _ in range(7):
    c.post(f"/api/items/{drill}/usages", json={"action": "use_count", "count_delta": 1})
add_photo(drill, (230, 170, 60))

gpt = add_item(name="ChatGPT Plus", item_type="virtual", virtual_type="monthly",
               category_id=cat_sub, purchase_date="2026-08-12", renew_start_date="2026-08-12")
set_status(gpt, "in_use")
c.post(f"/api/items/{gpt}/recharges", json={"title": "会员一个月", "price": 140, "record_date": "2026-08-12"})
c.post(f"/api/items/{gpt}/recharges", json={"title": "API 充值", "price": 50, "record_date": "2026-08-25"})

pan = add_item(name="网盘年卡", item_type="virtual", virtual_type="onetime",
               category_id=cat_sub, renew_start_date="2026-09-20")
set_status(pan, "in_use")
c.post(f"/api/items/{pan}/recharges", json={"title": "年卡一口价", "price": 298, "record_date": "2025-09-20"})

add_item(name="Unraid OS Key", item_type="virtual", virtual_type="permanent",
         purchase_price=399, purchase_date="2025-06-01", pricing_method="daily", category_id=cat_sub)

kb = add_item(name="HHKB 键盘", category_id=cat_digital, location_id=loc_shelf,
              purchase_date="2021-01-10", purchase_price=1888, is_cod=True, shipping_fee=15,
              pricing_method="daily", model="PD-KB400W")
c.post(f"/api/items/{kb}/status", json={"status": "lent"})
add_photo(kb, (140, 140, 150))
add_value(kb, "2026-05-01", 1500, "闲鱼市场价")

c.post("/api/images/upload", files={"files": ("orphan_demo.jpg", img_data((150, 150, 150)), "image/jpeg")})

c.post("/api/todos", json={"title": "卖掉闲置的旧手机", "kind": "do", "item_id": phone})
c.post("/api/todos", json={"title": "给 NAS 加内存", "kind": "do"})
c.post("/api/todos", json={"title": "换一台 4K 显示器", "kind": "want"})

print("demo ok, items:", len(c.get("/api/items", params={"page_size": 100}).json()["items"]))
