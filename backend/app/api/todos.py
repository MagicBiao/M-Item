from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import Item, Todo
from app.schemas import TodoIn

router = APIRouter(prefix="/todos", tags=["todos"])


class TodoUpdate(BaseModel):
    title: str | None = None
    notes: str | None = None
    kind: Literal["want", "do"] | None = None  # v2 审阅 N10：约束取值
    item_id: int | None = None
    done: bool | None = None


@router.get("")
def list_todos(db: Session = Depends(get_db), kind: str | None = None,
               done: bool | None = None):
    q = db.query(Todo)
    if kind:
        q = q.filter(Todo.kind == kind)
    if done is not None:
        q = q.filter(Todo.done == done)
    todos = q.order_by(Todo.done, Todo.sort_order, Todo.id.desc()).all()
    items = {i.id: i for i in db.query(Item).filter(
        Item.id.in_({t.item_id for t in todos if t.item_id} or {0})).all()}
    return [
        {
            "id": t.id, "title": t.title, "notes": t.notes, "kind": t.kind,
            "done": t.done, "item_id": t.item_id,
            "item_name": items[t.item_id].name if t.item_id in items else None,
            "item_status": items[t.item_id].status if t.item_id in items else None,
            "created_at": t.created_at.isoformat() if t.created_at else None,
            "done_at": t.done_at.isoformat() if t.done_at else None,
        }
        for t in todos
    ]


def _validate_item_ref(db: Session, item_id: int | None):
    if item_id is not None and not db.get(Item, item_id):
        raise HTTPException(400, "关联的物品不存在")


@router.post("")
def create_todo(body: TodoIn, db: Session = Depends(get_db)):
    _validate_item_ref(db, body.item_id)
    todo = Todo(**body.model_dump())
    db.add(todo)
    db.commit()
    return {"id": todo.id}


@router.put("/{todo_id}")
def update_todo(todo_id: int, body: TodoUpdate, db: Session = Depends(get_db)):
    todo = db.get(Todo, todo_id)
    if not todo:
        raise HTTPException(404, "待办不存在")
    # exclude_unset：部分更新只改请求里出现的字段（勾选完成只发 {done:true}），
    # 否则缺省的 item_id=None 会把物品关联静默清空（v2 审阅 N1）
    data = body.model_dump(exclude_unset=True)
    if "item_id" in data:
        _validate_item_ref(db, data["item_id"])
        todo.item_id = data["item_id"]
    for k in ("title", "notes", "kind"):
        if data.get(k) is not None:
            setattr(todo, k, data[k])
    if data.get("done") is not None and data["done"] != todo.done:
        todo.done = data["done"]
        todo.done_at = datetime.now() if data["done"] else None
    db.commit()
    return {"ok": True}


@router.delete("/{todo_id}")
def delete_todo(todo_id: int, db: Session = Depends(get_db)):
    todo = db.get(Todo, todo_id)
    if not todo:
        raise HTTPException(404, "待办不存在")
    db.delete(todo)
    db.commit()
    return {"ok": True}
