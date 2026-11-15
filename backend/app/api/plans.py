"""计划：任务清单 + markdown 内容 + 关联物品（含购入/售出小计）。"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.items import _sale_map, _thumb_map
from app.core.database import get_db
from app.models import ImageRef, Item, Plan, PlanItemLink, PlanTask, REF_PLAN_ATTACH
from app.schemas import PlanIn, PlanTaskIn
from app.services.values import cost_map

router = APIRouter(prefix="/plans", tags=["plans"])


class TaskUpdate(BaseModel):
    content: str | None = None
    done: bool | None = None


class TaskReorder(BaseModel):
    task_ids: list[int]


class LinkItemIn(BaseModel):
    item_id: int


def plan_summary(db: Session, plan: Plan) -> dict:
    tasks = db.query(PlanTask).filter(PlanTask.plan_id == plan.id).count()
    done = db.query(PlanTask).filter(PlanTask.plan_id == plan.id, PlanTask.done == True).count()  # noqa: E712
    links = db.query(PlanItemLink).filter(PlanItemLink.plan_id == plan.id).count()
    return {"tasks": tasks, "tasks_done": done, "items": links}


@router.get("")
def list_plans(db: Session = Depends(get_db), status: str | None = None):
    q = db.query(Plan)
    if status:
        q = q.filter(Plan.status == status)
    plans = q.order_by(Plan.updated_at.desc()).all()
    return [{**{
        "id": p.id, "title": p.title, "status": p.status,
        "created_at": p.created_at.isoformat() if p.created_at else None,
        "updated_at": p.updated_at.isoformat() if p.updated_at else None,
    }, **plan_summary(db, p)} for p in plans]


@router.post("")
def create_plan(body: PlanIn, db: Session = Depends(get_db)):
    plan = Plan(**body.model_dump())
    db.add(plan)
    db.commit()
    return {"id": plan.id}


@router.get("/{plan_id}/full")
def plan_full(plan_id: int, db: Session = Depends(get_db)):
    plan = db.get(Plan, plan_id)
    if not plan:
        raise HTTPException(404, "计划不存在")
    tasks = db.query(PlanTask).filter(PlanTask.plan_id == plan_id)\
        .order_by(PlanTask.sort_order, PlanTask.id).all()
    links = db.query(PlanItemLink).filter(PlanItemLink.plan_id == plan_id).all()
    item_ids = [l.item_id for l in links]
    items = db.query(Item).filter(Item.id.in_(item_ids or [0])).all()
    thumbs = _thumb_map(db, item_ids)
    costs = cost_map(db, item_ids)
    sales = _sale_map(db, item_ids)
    item_rows = [
        {
            "link_id": next(l.id for l in links if l.item_id == it.id),
            "id": it.id, "name": it.name, "status": it.status, "item_type": it.item_type,
            "thumb_url": thumbs.get(it.id),
            "cost": costs.get(it.id), "sale_price": sales.get(it.id),
        }
        for it in sorted(items, key=lambda x: item_ids.index(x.id))
    ]
    purchase_sum = round(sum(c or 0 for c in costs.values()), 2)
    sale_sum = round(sum(s or 0 for s in sales.values()), 2)
    return {
        "plan": {
            "id": plan.id, "title": plan.title, "content": plan.content,
            "status": plan.status,
            "created_at": plan.created_at.isoformat() if plan.created_at else None,
            "updated_at": plan.updated_at.isoformat() if plan.updated_at else None,
        },
        "tasks": [
            {"id": t.id, "content": t.content, "done": t.done, "sort_order": t.sort_order}
            for t in tasks
        ],
        "items": item_rows,
        "totals": {
            "purchase_sum": purchase_sum, "sale_sum": sale_sum,
            "diff": round(sale_sum - purchase_sum, 2),
        },
    }


@router.put("/{plan_id}")
def update_plan(plan_id: int, body: PlanIn, db: Session = Depends(get_db)):
    plan = db.get(Plan, plan_id)
    if not plan:
        raise HTTPException(404, "计划不存在")
    for k, v in body.model_dump().items():
        setattr(plan, k, v)
    db.commit()
    return {"ok": True}


@router.delete("/{plan_id}")
def delete_plan(plan_id: int, db: Session = Depends(get_db)):
    plan = db.get(Plan, plan_id)
    if not plan:
        raise HTTPException(404, "计划不存在")
    db.query(PlanTask).filter(PlanTask.plan_id == plan_id).delete()
    db.query(PlanItemLink).filter(PlanItemLink.plan_id == plan_id).delete()
    # 清理计划附件引用，否则这些图片永远不算孤儿、无法清理
    db.query(ImageRef).filter(
        ImageRef.ref_type == REF_PLAN_ATTACH, ImageRef.ref_id == plan_id).delete()
    db.delete(plan)
    db.commit()
    return {"ok": True}


# ---- 计划内任务 ----

@router.post("/{plan_id}/tasks")
def add_task(plan_id: int, body: PlanTaskIn, db: Session = Depends(get_db)):
    if not db.get(Plan, plan_id):
        raise HTTPException(404, "计划不存在")
    order = db.query(PlanTask).filter(PlanTask.plan_id == plan_id).count()
    task = PlanTask(plan_id=plan_id, content=body.content, done=body.done, sort_order=order)
    db.add(task)
    db.commit()
    return {"id": task.id}


@router.put("/tasks/{task_id}")
def update_task(task_id: int, body: TaskUpdate, db: Session = Depends(get_db)):
    task = db.get(PlanTask, task_id)
    if not task:
        raise HTTPException(404, "任务不存在")
    if body.content is not None:
        task.content = body.content
    if body.done is not None:
        task.done = body.done
    db.commit()
    return {"ok": True}


@router.post("/{plan_id}/tasks/reorder")
def reorder_tasks(plan_id: int, body: TaskReorder, db: Session = Depends(get_db)):
    for idx, tid in enumerate(body.task_ids):
        db.query(PlanTask).filter(PlanTask.id == tid, PlanTask.plan_id == plan_id).update(
            {"sort_order": idx}, synchronize_session=False)
    db.commit()
    return {"ok": True}


@router.delete("/tasks/{task_id}")
def delete_task(task_id: int, db: Session = Depends(get_db)):
    task = db.get(PlanTask, task_id)
    if not task:
        raise HTTPException(404, "任务不存在")
    db.delete(task)
    db.commit()
    return {"ok": True}


# ---- 计划关联物品 ----

@router.post("/{plan_id}/items")
def link_item(plan_id: int, body: LinkItemIn, db: Session = Depends(get_db)):
    if not db.get(Plan, plan_id):
        raise HTTPException(404, "计划不存在")
    if not db.get(Item, body.item_id):
        raise HTTPException(400, "物品不存在")
    exists = db.query(PlanItemLink).filter_by(plan_id=plan_id, item_id=body.item_id).first()
    if not exists:
        db.add(PlanItemLink(plan_id=plan_id, item_id=body.item_id))
        db.commit()
    return {"ok": True}


@router.delete("/{plan_id}/items/{item_id}")
def unlink_item(plan_id: int, item_id: int, db: Session = Depends(get_db)):
    db.query(PlanItemLink).filter_by(plan_id=plan_id, item_id=item_id).delete()
    db.commit()
    return {"ok": True}
