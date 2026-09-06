"""M-Item 数据模型。

约定：
- 状态常量统一在 STATUS_* / *_TYPES 中定义，数据库存字符串。
- 金额一律 Float（家庭自用精度足够）。
- 图片引用统一走 image_refs 表（image_id + ref_type + ref_id），
  这是图床"孤儿检测/清理"的唯一依据。
"""
from datetime import date, datetime

from sqlalchemy import (
    Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text,
    UniqueConstraint, func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

# ---- 常量 ----
ITEM_STATUSES = ["in_use", "idle", "lent", "disabled", "sold", "fault", "scrapped"]
UNAVAILABLE_STATUSES = ["sold", "fault", "scrapped"]  # 不可用：日均价算到这里为止
ITEM_TYPES = ["physical", "virtual"]
VIRTUAL_TYPES = ["permanent", "onetime", "monthly", "yearly"]  # 永久 / 单次（到期提醒）/ 包月 / 包年
PRICING_METHODS = ["none", "daily", "per_use"]
RECORD_TYPES = ["purchase", "recharge"]
RENEW_CYCLES = ["month", "year"]
USAGE_ACTIONS = ["status_change", "use_count"]
TODO_KINDS = ["want", "do"]
PLAN_STATUSES = ["active", "done", "archived"]

# ref_type 约定（image_refs.ref_type）
REF_ITEM_PHOTO = "item_photo"        # 物品图片
REF_ITEM_PROOF = "item_proof"        # 购买凭证（图片）
REF_ITEM_INVOICE = "item_invoice"    # 购买凭证（发票 PDF 等文件）
REF_CATEGORY_ICON = "category_icon"  # 分类图标
REF_LOCATION_IMAGE = "location_image"  # 位置图片
REF_PLAN_ATTACH = "plan_attachment"  # 计划附件
ITEM_REF_TYPES = [REF_ITEM_PHOTO, REF_ITEM_PROOF, REF_ITEM_INVOICE]


class Category(Base):
    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id"), nullable=True)
    icon: Mapped[str | None] = mapped_column(String(64), nullable=True)  # element-plus 图标名
    icon_image_id: Mapped[int | None] = mapped_column(ForeignKey("images.id"), nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class Tag(Base):
    __tablename__ = "tags"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    is_hidden: Mapped[bool] = mapped_column(Boolean, default=False)  # 隐藏标签：供功能内部标记
    color: Mapped[str | None] = mapped_column(String(16), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class Item(Base):
    __tablename__ = "items"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    item_type: Mapped[str] = mapped_column(String(20), default="physical")   # physical/virtual
    virtual_type: Mapped[str | None] = mapped_column(String(20), nullable=True)  # buyout/subscription
    status: Mapped[str] = mapped_column(String(20), default="in_use")

    parent_item_id: Mapped[int | None] = mapped_column(ForeignKey("items.id"), nullable=True)
    sold_via_parent_id: Mapped[int | None] = mapped_column(ForeignKey("items.id"), nullable=True)
    category_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id"), nullable=True)
    location_id: Mapped[int | None] = mapped_column(ForeignKey("locations.id"), nullable=True)

    purchase_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    purchase_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    pricing_method: Mapped[str] = mapped_column(String(20), default="none")  # none/daily/per_use
    warranty_end: Mapped[date | None] = mapped_column(Date, nullable=True)
    sn_code: Mapped[str | None] = mapped_column(String(200), nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    use_count: Mapped[int] = mapped_column(Integer, default=0)

    # 续费制虚拟物品（token / 会员）
    auto_renew: Mapped[bool] = mapped_column(Boolean, default=False)
    renew_cycle: Mapped[str | None] = mapped_column(String(10), nullable=True)  # month/year
    renew_start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    total_cost: Mapped[float] = mapped_column(Float, default=0.0)  # 总成本（可随充值记录自动汇总）

    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )

    tags = relationship("Tag", secondary="item_tags", lazy="selectin")


class ItemTag(Base):
    __tablename__ = "item_tags"
    __table_args__ = (UniqueConstraint("item_id", "tag_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("items.id"))
    tag_id: Mapped[int] = mapped_column(ForeignKey("tags.id"))


class Location(Base):
    __tablename__ = "locations"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("locations.id"), nullable=True)
    code: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)  # 如 2-2-10-1
    image_id: Mapped[int | None] = mapped_column(ForeignKey("images.id"), nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class Image(Base):
    __tablename__ = "images"

    id: Mapped[int] = mapped_column(primary_key=True)
    stored_name: Mapped[str] = mapped_column(String(300), unique=True)  # 相对 files/ 的路径
    thumb_name: Mapped[str | None] = mapped_column(String(300), nullable=True)
    original_name: Mapped[str] = mapped_column(String(300), default="")
    mime: Mapped[str] = mapped_column(String(100), default="")
    ext: Mapped[str] = mapped_column(String(16), default="")
    size: Mapped[int] = mapped_column(Integer, default=0)
    width: Mapped[int] = mapped_column(Integer, default=0)
    height: Mapped[int] = mapped_column(Integer, default=0)
    taken_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)  # EXIF 拍摄时间
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    is_system: Mapped[bool] = mapped_column(Boolean, default=False)  # 系统图片：不可删除，不参与孤儿统计与清理
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class ImageRef(Base):
    """图片引用：图床中每张图被谁使用。无任何引用 = 孤儿，可清理。"""
    __tablename__ = "image_refs"
    __table_args__ = (UniqueConstraint("image_id", "ref_type", "ref_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    image_id: Mapped[int] = mapped_column(ForeignKey("images.id"), index=True)
    ref_type: Mapped[str] = mapped_column(String(40), index=True)
    ref_id: Mapped[int] = mapped_column(Integer, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class PurchaseRecord(Base):
    """购买记录（record_type=purchase）与虚拟物品充值记录（record_type=recharge）通用。"""
    __tablename__ = "purchase_records"

    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("items.id"), index=True)
    record_type: Mapped[str] = mapped_column(String(20), default="purchase")
    title: Mapped[str | None] = mapped_column(String(200), nullable=True)  # 充值描述，如"会员一年"
    record_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    platform: Mapped[str | None] = mapped_column(String(100), nullable=True)
    account: Mapped[str | None] = mapped_column(String(100), nullable=True)  # 哪个号买的
    price: Mapped[float] = mapped_column(Float, default=0.0)
    discount: Mapped[float] = mapped_column(Float, default=0.0)
    rebate: Mapped[float] = mapped_column(Float, default=0.0)       # 返利/红包e卡返还
    ecards_used: Mapped[float] = mapped_column(Float, default=0.0)  # 使用的e卡金额
    is_cod: Mapped[bool] = mapped_column(Boolean, default=False)    # 是否到付
    shipping_fee: Mapped[float] = mapped_column(Float, default=0.0)
    final_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    final_price_manual: Mapped[bool] = mapped_column(Boolean, default=False)
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class SaleRecord(Base):
    """售出记录。子物品不能直接售出（见 api/records.py 校验）。"""
    __tablename__ = "sale_records"

    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("items.id"), index=True)
    sale_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    channel: Mapped[str | None] = mapped_column(String(100), nullable=True)   # 平台渠道
    account: Mapped[str | None] = mapped_column(String(100), nullable=True)   # 哪个号卖的
    buyer_info: Mapped[str] = mapped_column(Text, default="")                 # 对方信息（长文本整贴）
    deal_price: Mapped[float] = mapped_column(Float, default=0.0)             # 成交价
    is_cod: Mapped[bool] = mapped_column(Boolean, default=False)              # 到付时运费不计入
    shipping_fee: Mapped[float] = mapped_column(Float, default=0.0)
    commission: Mapped[float] = mapped_column(Float, default=0.0)             # 平台抽成
    refunded_to_buyer: Mapped[float] = mapped_column(Float, default=0.0)      # 到手刀等退款
    has_dispute: Mapped[bool] = mapped_column(Boolean, default=False)
    final_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    final_price_manual: Mapped[bool] = mapped_column(Boolean, default=False)
    notes: Mapped[str] = mapped_column(Text, default="")
    archived: Mapped[bool] = mapped_column(Boolean, default=False)  # 挂为子物品时归档
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class UsageRecord(Base):
    """使用记录：record_date=操作这条记录的日期，display_date=用户看到的日期。"""
    __tablename__ = "usage_records"

    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("items.id"), index=True)
    record_date: Mapped[date] = mapped_column(Date)
    display_date: Mapped[date] = mapped_column(Date)
    action: Mapped[str] = mapped_column(String(20))  # status_change / use_count
    from_status: Mapped[str | None] = mapped_column(String(20), nullable=True)
    to_status: Mapped[str | None] = mapped_column(String(20), nullable=True)
    count_delta: Mapped[int] = mapped_column(Integer, default=0)
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class ValueRecord(Base):
    """价值记录：人为确定物品在某个时间的价值，备注解释价值变动原因。

    物品价值计算使用最新一条价值记录；没有价值记录时回落到购买价格链路。
    """
    __tablename__ = "value_records"

    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("items.id"), index=True)
    value_date: Mapped[date] = mapped_column(Date)
    value: Mapped[float] = mapped_column(Float)
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class Todo(Base):
    """想要/待办。item_id 关联物品可快速跳转。"""
    __tablename__ = "todos"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(300))
    notes: Mapped[str] = mapped_column(Text, default="")
    kind: Mapped[str] = mapped_column(String(10), default="do")  # want/do
    done: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    item_id: Mapped[int | None] = mapped_column(ForeignKey("items.id"), nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    done_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class Plan(Base):
    """计划：任务清单 + markdown 编辑区 + 关联物品。"""
    __tablename__ = "plans"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(300))
    content: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(20), default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )


class PlanTask(Base):
    __tablename__ = "plan_tasks"

    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("plans.id"), index=True)
    content: Mapped[str] = mapped_column(Text, default="")
    done: Mapped[bool] = mapped_column(Boolean, default=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)


class PlanItemLink(Base):
    __tablename__ = "plan_item_links"
    __table_args__ = (UniqueConstraint("plan_id", "item_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("plans.id"), index=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("items.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class Setting(Base):
    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(String(50), primary_key=True)
    value: Mapped[str] = mapped_column(Text, default="{}")  # JSON
