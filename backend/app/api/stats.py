"""总览统计：状态分布、资产价值、分类价值、续费提醒、最近动态、图片统计。"""
from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.items import _thumb_map
from app.core.database import get_db
from app.models import Category, Image, Item, SaleRecord, Todo
from app.services import values
from app.services.images import find_orphans

router = APIRouter(prefix="/stats", tags=["stats"])


@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db)):
    items = db.query(Item).all()
    status_counts = {s: 0 for s in
                     ["in_use", "idle", "lent", "disabled", "sold", "fault", "scrapped"]}
    type_counts = {"physical": 0, "virtual": 0}
    for it in items:
        status_counts[it.status] = status_counts.get(it.status, 0) + 1
        type_counts[it.item_type] = type_counts.get(it.item_type, 0) + 1

    # 当前价值统一走 values.effective_cost_map（价值记录 > 购买记录 > 充值汇总 > 购买价）
    costs = values.effective_cost_map(db, items)
    effective_cost = costs.get

    # 资产价值仅统计实物（未售出/未报废）；虚拟物品投入单独统计（含全部虚拟物品的花费）
    asset_value = round(
        sum(effective_cost(i.id) for i in items
            if i.item_type == "physical" and i.status not in ("sold", "scrapped")), 2)
    virtual_value = round(
        sum(effective_cost(i.id) for i in items if i.item_type == "virtual"), 2)

    # 售出金额：物品当前处于"售出"状态时，取其最新一条未归档售出记录
    # （改回其他状态不再计入；多次售出只计最新一条，避免重复累计虚高）
    sold_value = 0.0
    sold_items = {i.id: i for i in items if i.status == "sold"}
    if sold_items:
        rows = (
            db.query(SaleRecord)
            .filter(SaleRecord.archived == False,  # noqa: E712
                    SaleRecord.item_id.in_(sold_items.keys()))
            .order_by(SaleRecord.sale_date.desc(), SaleRecord.id.desc())
            .all()
        )
        counted: set[int] = set()
        for r in rows:
            if r.item_id in counted:
                continue
            counted.add(r.item_id)
            sold_value += r.final_price if r.final_price is not None else values.sale_final_price(r)
    sold_value = round(sold_value, 2)

    # 分类价值 Top（仅实物，未售出/未报废）
    cat_value: dict[int, float] = {}
    for it in items:
        if it.status in ("sold", "scrapped") or not it.category_id or it.item_type != "physical":
            continue
        cat_value[it.category_id] = cat_value.get(it.category_id, 0) + effective_cost(it.id)
    cats = {c.id: c for c in db.query(Category).all()}
    top_categories = sorted(
        [{"name": cats[cid].name if cid in cats else "未分类", "value": round(v, 2)}
         for cid, v in cat_value.items()],
        key=lambda x: -x["value"])[:8]

    # 最新物品：最近编辑的 4 个实物
    latest = db.query(Item).filter(Item.item_type == "physical")\
        .order_by(Item.updated_at.desc()).limit(4).all()
    lthumbs = _thumb_map(db, [i.id for i in latest])
    latest_items = [
        {"id": i.id, "name": i.name, "status": i.status,
         "category_name": cats.get(i.category_id).name if cats.get(i.category_id) else None,
         "thumb_url": lthumbs.get(i.id),
         "updated_at": i.updated_at.isoformat() if i.updated_at else None}
        for i in latest
    ]

    # 物品价值排行：当前持有（未售出/未报废）实物中价值最高的 5 个
    ranked = sorted(
        (i for i in items if i.item_type == "physical" and i.status not in ("sold", "scrapped")),
        key=lambda x: -effective_cost(x.id))[:5]
    rthumbs = _thumb_map(db, [i.id for i in ranked])
    top_items = [
        {"id": i.id, "name": i.name, "status": i.status,
         "value": round(effective_cost(i.id), 2), "thumb_url": rthumbs.get(i.id)}
        for i in ranked
    ]

    # 续费/到期提醒：仅限在用状态的虚拟物品。包月按月提醒，包年按年提醒，单次按到期日提醒（含已过期）
    subscriptions = []
    for it in items:
        if it.item_type != "virtual" or it.status != "in_use":
            continue
        if it.virtual_type not in ("onetime", "monthly", "yearly"):
            continue
        nxt = values.next_renewal(it)
        if not nxt:
            continue
        subscriptions.append({
            "id": it.id, "name": it.name, "kind": it.virtual_type,
            "next_date": nxt.isoformat(), "days_left": (nxt - date.today()).days,
            "total_cost": it.total_cost,
        })
    subscriptions.sort(key=lambda x: x["days_left"])

    recent = []
    for r in values.recent_usage(db, 12):
        item = db.get(Item, r.item_id)
        recent.append({
            "id": r.id, "item_id": r.item_id,
            "item_name": item.name if item else "已删除",
            "item_type": item.item_type if item else "physical",
            "action": r.action, "from_status": r.from_status, "to_status": r.to_status,
            "count_delta": r.count_delta, "display_date": r.display_date.isoformat(),
            "notes": r.notes,
        })

    open_todos = db.query(Todo).filter(Todo.done == False).count()  # noqa: E712
    todo_sample = [
        {"id": t.id, "title": t.title, "kind": t.kind, "item_id": t.item_id}
        for t in db.query(Todo).filter(Todo.done == False)  # noqa: E712
        .order_by(Todo.id.desc()).limit(6).all()
    ]

    img_sizes = db.query(Image.size).all()
    orphans = find_orphans(db)

    return {
        "status_counts": status_counts,
        "type_counts": type_counts,
        "item_count": len(items),
        "asset_value": asset_value,
        "virtual_value": virtual_value,
        "sold_value": sold_value,
        "top_categories": top_categories,
        "latest_items": latest_items,
        "top_items": top_items,
        "subscriptions": subscriptions[:10],
        "recent_usage": recent,
        "open_todos": open_todos,
        "todo_sample": todo_sample,
        "image_stats": {
            "count": len(img_sizes),
            "total_size": sum(s for s, in img_sizes),
            "orphan_count": len(orphans),
        },
    }
