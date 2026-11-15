"""Pydantic 输入模型。响应一律由路由手工构造 dict，字段契约见 DESIGN.md。"""
from datetime import date
from typing import Literal, Optional

from pydantic import BaseModel, Field


class CategoryIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    parent_id: Optional[int] = None
    icon: Optional[str] = None
    icon_image_id: Optional[int] = None
    sort_order: int = 0


class TagIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    is_hidden: bool = False
    color: Optional[str] = None


class ItemIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    item_type: Literal["physical", "virtual"] = "physical"
    virtual_type: Optional[Literal["permanent", "onetime", "monthly", "yearly"]] = None
    category_id: Optional[int] = None
    location_id: Optional[int] = None
    purchase_date: Optional[date] = None
    purchase_price: Optional[float] = None
    pricing_method: Literal["none", "daily", "per_use"] = "none"
    warranty_end: Optional[date] = None
    sn_code: Optional[str] = None
    notes: str = ""
    use_count: int = 0
    auto_renew: bool = False
    renew_cycle: Optional[Literal["month", "year"]] = None
    renew_start_date: Optional[date] = None
    total_cost: float = 0.0
    tag_ids: list[int] = []


class StatusIn(BaseModel):
    status: Literal["in_use", "idle", "lent", "disabled", "sold", "fault", "scrapped"]
    display_date: Optional[date] = None  # 用户看到的日期（缺省=今天）
    notes: str = ""


class MoveIn(BaseModel):
    parent_id: Optional[int] = None  # None = 提升为顶层物品


class BatchIn(BaseModel):
    ids: list[int]
    action: Literal["status", "tag", "untag", "category", "location", "delete"]
    status: Optional[str] = None
    tag_ids: list[int] = []
    category_id: Optional[int] = None
    location_id: Optional[int] = None


class PurchaseIn(BaseModel):
    record_type: Literal["purchase", "recharge"] = "purchase"
    title: Optional[str] = None
    record_date: Optional[date] = None
    platform: Optional[str] = None
    account: Optional[str] = None
    price: float = 0.0
    discount: float = 0.0
    rebate: float = 0.0
    ecards_used: float = 0.0
    is_cod: bool = False
    shipping_fee: float = 0.0
    final_price: Optional[float] = None  # 传入则视为手动覆盖
    notes: str = ""


class SaleIn(BaseModel):
    sale_date: Optional[date] = None
    display_date: Optional[date] = None  # 状态变更显示日期
    channel: Optional[str] = None
    account: Optional[str] = None
    buyer_info: str = ""
    deal_price: float = 0.0
    is_cod: bool = False
    shipping_fee: float = 0.0
    commission: float = 0.0
    refunded_to_buyer: float = 0.0
    has_dispute: bool = False
    final_price: Optional[float] = None
    notes: str = ""


class UsageIn(BaseModel):
    action: Literal["status_change", "use_count"]
    record_date: Optional[date] = None
    display_date: Optional[date] = None
    from_status: Optional[str] = None
    to_status: Optional[str] = None
    count_delta: int = 0
    notes: str = ""


class ValueRecordIn(BaseModel):
    value_date: Optional[date] = None  # 确定价值的时间，缺省=今天
    value: float = Field(ge=0)
    notes: str = ""


class TodoIn(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    notes: str = ""
    kind: Literal["want", "do"] = "do"
    item_id: Optional[int] = None
    done: bool = False


class PlanIn(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    content: str = ""
    status: Literal["active", "done", "archived"] = "active"


class PlanTaskIn(BaseModel):
    content: str = Field(min_length=1)
    done: bool = False


class RefIn(BaseModel):
    image_id: int
    ref_type: Literal[
        "item_photo", "item_proof", "item_invoice",
        "category_icon", "location_image", "plan_attachment",
    ]
    ref_id: int


class SettingsIn(BaseModel):
    image: Optional[dict] = None
    appearance: Optional[dict] = None
    dashboard: Optional[dict] = None  # 总览卡片顺序等个性化配置


class PasswordIn(BaseModel):
    old_password: Optional[str] = None
    new_password: str = Field(min_length=6, max_length=100)


class LoginIn(BaseModel):
    password: str
