"""MCP（Model Context Protocol）服务：让 AI 客户端直接接入管理 M-Item。

部署形态：与本服务同端口，Streamable HTTP 传输，端点 `/mcp`（无需额外进程或端口）。
鉴权：长期令牌（settings.mcp.token），请求头 `Authorization: Bearer <token>`；
    可在「设置 → AI 接入（MCP）」查看、复制、重置令牌或临时关闭服务。
实现：工具直接走数据库与服务层（与 Web API 共用同一套业务规则与数据口径），
    不经过 HTTP 回环，因此状态级联、子物品状态锁、价值计算等行为完全一致。

连接示例（Claude Desktop / DSH / Cursor 等支持 Streamable HTTP 的客户端）：
    URL:  http://<主机>:9000/mcp
    Header: Authorization: Bearer <令牌>
"""
import contextlib
import hmac
import json
import logging
from datetime import date

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from mcp.server.fastmcp.server import StreamableHTTPASGIApp
from mcp.server.transport_security import TransportSecuritySettings
from starlette.routing import Route

from app.core import database as db_module
from app.core.config import APP_NAME, APP_NAME_ZH, VERSION
from app.models import (
    Category, ImageRef, Item, ItemTag, Location, RechargeRecord, Tag, Todo,
    UsageRecord, ValueRecord, ITEM_STATUSES, USER_SETTABLE_STATUSES,
)
from app.services import cascade, values
from app.services.presenters import item_rows
from app.services.settings import ensure_mcp_token, get_setting

logger = logging.getLogger("mitem.mcp")

MCP_PATH = "/mcp"

INSTRUCTIONS = f"""M-Item（{APP_NAME_ZH}）是个人物品管理系统，版本 {VERSION}。

约定：
- 状态：in_use=在用、idle=闲置、lent=借出、disabled=停用、fault=故障、scrapped=报废、
  sold=售出、child=子物品（系统状态，用户不可修改）。
- 新建物品默认 idle（闲置）；物品挂靠后状态变为 child 且不可单独修改，解除挂靠恢复 idle。
- 价格：价格（purchase_price）− 优惠（discount）− 返利（rebate）+ 到付运费（is_cod 时计入
  shipping_fee）= 最终价（final_price，即初始价值），最终价可留空自动计算。
- 价值：当前价值 = 最新一条价值记录的价格；没有记录时 = 最终价。
  价值记录合并了原售出记录，参数为 时间、内容（如"闲鱼市场价""出闲鱼""送人"）、价格。
- 只有单次/包月/包年虚拟物品有充值记录（add_recharge），总成本自动汇总。
- 金额单位为人民币元；日期格式 YYYY-MM-DD。
- 写操作请先查询确认目标 id；删除是递归删除（含子物品与全部记录），务必谨慎。
"""


# ---------- 基础设施 ----------

@contextlib.contextmanager
def _db():
    """每个工具调用一个短会话：成功提交、异常回滚，避免长事务与连接泄漏。"""
    db = db_module.SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def _get_item(db, item_id: int) -> Item:
    item = db.get(Item, item_id)
    if not item:
        raise ToolError(f"物品 {item_id} 不存在（可用 list_items 搜索确认 id）")
    return item


def _parse_date(value, field: str = "日期") -> date | None:
    if value in (None, ""):
        return None
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        raise ToolError(f"{field}格式应为 YYYY-MM-DD，收到 {value!r}")


def _check_refs(db, category_id=None, location_id=None, tag_ids=None) -> None:
    if category_id is not None and not db.get(Category, category_id):
        raise ToolError(f"分类 {category_id} 不存在（可用 list_categories 查询）")
    if location_id is not None and not db.get(Location, location_id):
        raise ToolError(f"位置 {location_id} 不存在（可用 list_locations 查询）")
    ids = set(tag_ids or [])
    if ids:
        found = {r[0] for r in db.query(Tag.id).filter(Tag.id.in_(ids)).all()}
        missing = sorted(ids - found)
        if missing:
            raise ToolError(f"标签不存在：{missing}（可用 list_tags 查询）")


def _subtree_ids(db, model, root_id: int) -> list[int]:
    result, frontier = [root_id], [root_id]
    while frontier:
        rows = db.query(model.id).filter(model.parent_id.in_(frontier)).all()
        ids = [r[0] for r in rows if r[0] not in result]
        result.extend(ids)
        frontier = ids
    return result


def _item_brief(item: Item) -> dict:
    return {
        "id": item.id, "name": item.name, "status": item.status,
        "item_type": item.item_type, "virtual_type": item.virtual_type,
        "parent_item_id": item.parent_item_id, "category_id": item.category_id,
        "location_id": item.location_id,
        "purchase_price": item.purchase_price,
        "purchase_date": item.purchase_date.isoformat() if item.purchase_date else None,
        "final_price": values.final_price(item),
        "model": item.model,
    }


def _recalc_total_cost(db, item: Item) -> None:
    if item.virtual_type not in ("onetime", "monthly", "yearly"):
        return
    recs = db.query(RechargeRecord).filter(RechargeRecord.item_id == item.id).all()
    item.total_cost = round(sum(
        (r.final_price if r.final_price is not None else r.price) for r in recs), 2)


def _auto_code(db, parent_id: int | None) -> str:
    """位置编号自动生成（与 Web API 规则一致：父编号-同级序号）。"""
    if parent_id is None:
        base = str(db.query(Location).filter(Location.parent_id.is_(None)).count() + 1)
    else:
        parent = db.get(Location, parent_id)
        siblings = db.query(Location).filter(Location.parent_id == parent_id).count() + 1
        base = f"{parent.code or parent.id}-{siblings}"
    code, i = base, 2
    while db.query(Location).filter(Location.code == code).count():
        code = f"{base}({i})"
        i += 1
    return code


# ---------- MCP Server ----------

mcp = FastMCP(
    APP_NAME,
    instructions=INSTRUCTIONS,
    streamable_http_path="/",
    stateless_http=True,
    # 家庭局域网 / 反向代理部署下 Host 头不固定；访问安全由 Bearer 令牌保证，
    # 因此关闭默认的 Host 白名单（否则从 10.x / 域名访问会被 421 拒绝）。
    transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
)


# ---- 物品查询 ----

@mcp.tool()
def list_items(
    keyword: str | None = None,
    status: str | None = None,
    item_type: str | None = None,
    category_id: int | None = None,
    location_id: int | None = None,
    tag_id: int | None = None,
    top_only: bool = False,
    limit: int = 20,
    offset: int = 0,
) -> dict:
    """查询物品列表。

    keyword 匹配名称/SN/备注；status 可选 in_use/idle/lent/disabled/fault/scrapped/sold/child；
    item_type 可选 physical(实物)/virtual(虚拟物品)；
    category_id / location_id 会包含其子分类/子位置下的物品；
    top_only=True 只看顶层物品（不含子物品）。
    """
    limit = max(1, min(int(limit), 100))
    offset = max(0, int(offset))
    with _db() as db:
        q = db.query(Item)
        if keyword:
            q = q.filter(Item.name.contains(keyword, autoescape=True)
                         | Item.sn_code.contains(keyword, autoescape=True)
                         | Item.notes.contains(keyword, autoescape=True))
        if status:
            if status not in ITEM_STATUSES:
                raise ToolError(f"状态 {status!r} 不合法，可选：{', '.join(ITEM_STATUSES)}")
            q = q.filter(Item.status == status)
        if item_type:
            q = q.filter(Item.item_type == item_type)
        if top_only:
            q = q.filter(Item.parent_item_id.is_(None))
        if category_id:
            q = q.filter(Item.category_id.in_(_subtree_ids(db, Category, category_id)))
        if location_id:
            q = q.filter(Item.location_id.in_(_subtree_ids(db, Location, location_id)))
        if tag_id:
            q = q.join(ItemTag, ItemTag.item_id == Item.id).filter(ItemTag.tag_id == tag_id)
        total = q.count()
        items = q.order_by(Item.updated_at.desc()).offset(offset).limit(limit).all()
        rows = item_rows(db, items)
    return {"total": total, "returned": len(rows), "items": rows}


@mcp.tool()
def get_item(item_id: int) -> dict:
    """获取单个物品的完整信息：基础字段、标签、父子关系、当前价值、图片数量与全部记录。"""
    with _db() as db:
        item = _get_item(db, item_id)
        parent = db.get(Item, item.parent_item_id) if item.parent_item_id else None
        children = db.query(Item).filter(Item.parent_item_id == item.id).order_by(Item.id).all()
        result = {
            "item": {
                **_item_brief(item),
                "pricing_method": item.pricing_method,
                "warranty_end": item.warranty_end.isoformat() if item.warranty_end else None,
                "sn_code": item.sn_code, "notes": item.notes,
                "use_count": item.use_count,
                "auto_renew": item.auto_renew, "renew_cycle": item.renew_cycle,
                "renew_start_date": (item.renew_start_date.isoformat()
                                     if item.renew_start_date else None),
                "total_cost": item.total_cost,
                "created_at": item.created_at.isoformat() if item.created_at else None,
                "updated_at": item.updated_at.isoformat() if item.updated_at else None,
            },
            "tags": [{"id": t.id, "name": t.name, "color": t.color} for t in item.tags],
            "parent": _item_brief(parent) if parent else None,
            "children": [_item_brief(c) for c in children],
            "value": values.compute_value(item, db),
            "images": {
                "photos": db.query(ImageRef).filter_by(
                    ref_type="item_photo", ref_id=item.id).count(),
                "proofs": db.query(ImageRef).filter_by(
                    ref_type="item_proof", ref_id=item.id).count(),
                "invoices": db.query(ImageRef).filter_by(
                    ref_type="item_invoice", ref_id=item.id).count(),
            },
            "price": {
                "purchase_price": item.purchase_price,
                "discount": item.discount,
                "rebate": item.rebate,
                "is_cod": item.is_cod,
                "shipping_fee": item.shipping_fee,
                "final_price": values.final_price(item),
                "final_price_manual": item.final_price_manual,
            },
            "recharges": [
                {
                    "id": r.id, "title": r.title,
                    "record_date": r.record_date.isoformat() if r.record_date else None,
                    "platform": r.platform, "account": r.account, "price": r.price,
                    "final_price": (r.final_price if r.final_price is not None else r.price),
                    "notes": r.notes,
                }
                for r in db.query(RechargeRecord).filter(RechargeRecord.item_id == item.id)
                .order_by(RechargeRecord.record_date.desc(), RechargeRecord.id.desc()).all()
            ],
            "usages": [
                {
                    "id": r.id, "display_date": r.display_date.isoformat(),
                    "action": r.action, "from_status": r.from_status,
                    "to_status": r.to_status, "count_delta": r.count_delta,
                    "notes": r.notes,
                }
                for r in db.query(UsageRecord).filter(UsageRecord.item_id == item.id)
                .order_by(UsageRecord.display_date.desc(), UsageRecord.id.desc()).limit(50).all()
            ],
            "valuations": [
                {
                    "id": r.id, "value_date": r.value_date.isoformat(),
                    "value": r.value, "content": r.notes,
                }
                for r in db.query(ValueRecord).filter(ValueRecord.item_id == item.id)
                .order_by(ValueRecord.value_date.desc(), ValueRecord.id.desc()).all()
            ],
        }
    return result


# ---- 物品写操作 ----

@mcp.tool()
def create_item(
    name: str,
    item_type: str = "physical",
    virtual_type: str | None = None,
    category_id: int | None = None,
    location_id: int | None = None,
    purchase_date: str | None = None,
    purchase_price: float | None = None,
    discount: float = 0.0,
    rebate: float = 0.0,
    is_cod: bool = False,
    shipping_fee: float = 0.0,
    final_price: float | None = None,
    pricing_method: str = "none",
    warranty_end: str | None = None,
    model: str | None = None,
    sn_code: str | None = None,
    notes: str = "",
    tag_ids: list[int] | None = None,
    parent_item_id: int | None = None,
    auto_renew: bool = False,
    renew_cycle: str | None = None,
    renew_start_date: str | None = None,
) -> dict:
    """新建物品。新建即为闲置（idle）；传 parent_item_id 则直接挂靠为子物品（状态 child）。

    价格构成：最终价 = 价格 − 优惠 − 返利 + 到付运费；final_price 留空自动计算。
    item_type: physical(默认)/virtual；virtual_type: permanent/onetime/monthly/yearly；
    pricing_method: none(默认)/daily(按日均)/per_use(按次)；日期格式 YYYY-MM-DD。
    """
    if item_type not in ("physical", "virtual"):
        raise ToolError("item_type 只能是 physical 或 virtual")
    if virtual_type not in (None, "permanent", "onetime", "monthly", "yearly"):
        raise ToolError("virtual_type 只能是 permanent/onetime/monthly/yearly")
    if pricing_method not in ("none", "daily", "per_use"):
        raise ToolError("pricing_method 只能是 none/daily/per_use")
    if renew_cycle is not None and renew_cycle not in ("month", "year"):
        raise ToolError("renew_cycle 只能是 month 或 year")
    with _db() as db:
        _check_refs(db, category_id, location_id, tag_ids)
        manual = final_price is not None
        item = Item(
            name=name, item_type=item_type,
            virtual_type=virtual_type or ("permanent" if item_type == "virtual" else None),
            category_id=category_id, location_id=location_id,
            purchase_date=_parse_date(purchase_date, "购买日期"),
            purchase_price=purchase_price, discount=discount, rebate=rebate,
            is_cod=is_cod, shipping_fee=shipping_fee,
            final_price=final_price if manual else None,
            final_price_manual=manual, pricing_method=pricing_method,
            warranty_end=_parse_date(warranty_end, "保修到期日"),
            model=model, sn_code=sn_code, notes=notes or "", status="idle",
            auto_renew=auto_renew, renew_cycle=renew_cycle,
            renew_start_date=_parse_date(renew_start_date, "续费开始日期"),
        )
        db.add(item)
        db.flush()
        for tid in set(tag_ids or []):
            db.add(ItemTag(item_id=item.id, tag_id=tid))
        if parent_item_id is not None:
            try:
                cascade.move_under(db, item, parent_item_id)
            except ValueError as e:
                raise ToolError(str(e))
        result = _item_brief(item)
    return result


@mcp.tool()
def update_item(
    item_id: int,
    name: str | None = None,
    category_id: int | None = None,
    location_id: int | None = None,
    purchase_date: str | None = None,
    purchase_price: float | None = None,
    discount: float | None = None,
    rebate: float | None = None,
    is_cod: bool | None = None,
    shipping_fee: float | None = None,
    final_price: float | None = None,
    pricing_method: str | None = None,
    warranty_end: str | None = None,
    model: str | None = None,
    sn_code: str | None = None,
    notes: str | None = None,
    tag_ids: list[int] | None = None,
    virtual_type: str | None = None,
    auto_renew: bool | None = None,
    renew_cycle: str | None = None,
    renew_start_date: str | None = None,
    clear_fields: list[str] | None = None,
) -> dict:
    """修改物品字段。只更新传入的非空参数（None=不修改）。

    价格构成：最终价 = 价格 − 优惠 − 返利 + 到付运费；final_price 不传则自动计算。
    注意：状态不在这里改，请用 set_item_status；子物品状态由主物品决定，不可修改。
    """
    with _db() as db:
        item = _get_item(db, item_id)
        _check_refs(db, category_id, location_id, tag_ids)
        if name is not None:
            if not name.strip():
                raise ToolError("名称不能为空")
            item.name = name
        if category_id is not None:
            item.category_id = category_id
        if location_id is not None:
            item.location_id = location_id
        if purchase_date is not None:
            item.purchase_date = _parse_date(purchase_date, "购买日期")
        if purchase_price is not None:
            item.purchase_price = purchase_price
        if discount is not None:
            item.discount = discount
        if rebate is not None:
            item.rebate = rebate
        if is_cod is not None:
            item.is_cod = is_cod
        if shipping_fee is not None:
            item.shipping_fee = shipping_fee
        if final_price is not None:
            item.final_price = final_price
            item.final_price_manual = True
        if pricing_method is not None:
            if pricing_method not in ("none", "daily", "per_use"):
                raise ToolError("pricing_method 只能是 none/daily/per_use")
            item.pricing_method = pricing_method
        if warranty_end is not None:
            item.warranty_end = _parse_date(warranty_end, "保修到期日")
        if model is not None:
            item.model = model
        if sn_code is not None:
            item.sn_code = sn_code
        if notes is not None:
            item.notes = notes
        if virtual_type is not None:
            if item.item_type != "virtual":
                raise ToolError("只有虚拟物品可以设置 virtual_type")
            if virtual_type not in ("permanent", "onetime", "monthly", "yearly"):
                raise ToolError("virtual_type 只能是 permanent/onetime/monthly/yearly")
            item.virtual_type = virtual_type
        if auto_renew is not None:
            item.auto_renew = auto_renew
        if renew_cycle is not None:
            if renew_cycle not in ("month", "year"):
                raise ToolError("renew_cycle 只能是 month 或 year")
            item.renew_cycle = renew_cycle
        if renew_start_date is not None:
            item.renew_start_date = _parse_date(renew_start_date, "续费开始日期")
        if clear_fields:
            clearable = {"category_id", "location_id", "purchase_date", "warranty_end",
                         "model", "sn_code", "notes", "renew_cycle", "renew_start_date"}
            unknown = set(clear_fields) - clearable
            if unknown:
                raise ToolError(f"不可清空的字段：{sorted(unknown)}；可清空：{sorted(clearable)}")
            for field in clear_fields:
                setattr(item, field, "" if field == "notes" else None)
        if tag_ids is not None:
            db.query(ItemTag).filter(ItemTag.item_id == item.id).delete()
            for tid in set(tag_ids):
                db.add(ItemTag(item_id=item.id, tag_id=tid))
        result = _item_brief(item)
    return result


@mcp.tool()
def set_item_status(item_id: int, status: str, display_date: str | None = None,
                    notes: str = "") -> dict:
    """修改物品状态（in_use/idle/lent/disabled/sold/fault/scrapped）。

    子物品状态随主物品管理，调用会报错；售出时可用 add_valuation 记录"出闲鱼"等价格。
    """
    if status not in USER_SETTABLE_STATUSES:
        raise ToolError(f"状态 {status!r} 不可手动设置，可选：{', '.join(USER_SETTABLE_STATUSES)}")
    with _db() as db:
        item = _get_item(db, item_id)
        if cascade.status_locked(item):
            raise ToolError("该物品是子物品，状态随主物品管理，不可单独修改；如需修改请先解除挂靠")
        cascade.change_status(db, item, status, _parse_date(display_date, "显示日期"), notes)
        result = {"id": item.id, "status": item.status}
    return result


@mcp.tool()
def attach_item(item_id: int, parent_id: int) -> dict:
    """把物品挂靠到另一物品下，成为其子物品。

    挂靠后状态清空为 child（子物品），不可单独修改；解除挂靠用 detach_item。
    """
    with _db() as db:
        item = _get_item(db, item_id)
        try:
            cascade.move_under(db, item, parent_id)
        except ValueError as e:
            raise ToolError(str(e))
        result = {"id": item.id, "parent_item_id": item.parent_item_id, "status": item.status}
    return result


@mcp.tool()
def detach_item(item_id: int) -> dict:
    """解除物品的挂靠关系，变回顶层物品，状态恢复为闲置（idle）。"""
    with _db() as db:
        item = _get_item(db, item_id)
        if item.parent_item_id is None:
            raise ToolError("该物品没有挂靠，无需解除")
        cascade.move_under(db, item, None)
        result = {"id": item.id, "parent_item_id": None, "status": item.status}
    return result


@mcp.tool()
def delete_item(item_id: int) -> dict:
    """删除物品（递归删除其全部子物品与记录，不可恢复；相关图片回到图库待清理区）。"""
    with _db() as db:
        item = _get_item(db, item_id)
        n = cascade.delete_subtree(db, item)
    return {"ok": True, "deleted": n}


# ---- 记录 ----

@mcp.tool()
def add_recharge(
    item_id: int,
    price: float = 0.0,
    title: str | None = None,
    record_date: str | None = None,
    platform: str | None = None,
    account: str | None = None,
    final_price: float | None = None,
    notes: str = "",
) -> dict:
    """添加虚拟物品充值记录（仅单次/包月/包年虚拟物品）。

    包月/包年/单次虚拟物品的充值记录会自动汇总到物品总成本（total_cost）；
    final_price 不传则等于 price。实物购买价格请直接在物品上维护。
    """
    with _db() as db:
        item = _get_item(db, item_id)
        if item.item_type != "virtual" or item.virtual_type not in (
                "onetime", "monthly", "yearly"):
            raise ToolError("只有单次/包月/包年的虚拟物品可以添加充值记录；"
                            "实物价格请在物品字段上维护（create_item/update_item）")
        rec = RechargeRecord(
            item_id=item.id, record_type="recharge", title=title,
            record_date=_parse_date(record_date, "记录日期"),
            platform=platform, account=account, price=price,
            final_price=final_price if final_price is not None else price,
            final_price_manual=final_price is not None, notes=notes,
        )
        if rec.record_date is None:
            rec.record_date = date.today()
        db.add(rec)
        db.flush()
        _recalc_total_cost(db, item)
        result = {"id": rec.id, "final_price": rec.final_price,
                  "total_cost": item.total_cost}
    return result


@mcp.tool()
def add_usage(
    item_id: int,
    action: str = "use_count",
    count_delta: int = 1,
    to_status: str | None = None,
    display_date: str | None = None,
    record_date: str | None = None,
    notes: str = "",
) -> dict:
    """添加使用记录。

    action="use_count" 记录使用次数增减（count_delta 可为负，用于修正）；
    action="status_change" 记录状态变更（必须传 to_status，且子物品不可修改状态）。
    display_date 是用户看到的日期，record_date 是实际操作日期，均可留空（默认今天）。
    """
    if action not in ("use_count", "status_change"):
        raise ToolError("action 只能是 use_count 或 status_change")
    with _db() as db:
        item = _get_item(db, item_id)
        if action == "use_count":
            item.use_count = max(0, item.use_count + int(count_delta))
            db.add(UsageRecord(
                item_id=item.id, record_date=_parse_date(record_date) or date.today(),
                display_date=_parse_date(display_date) or date.today(),
                action="use_count", count_delta=int(count_delta), notes=notes,
            ))
        else:
            if not to_status:
                raise ToolError("status_change 必须提供 to_status")
            if to_status not in USER_SETTABLE_STATUSES:
                raise ToolError(f"状态 {to_status!r} 不可手动设置")
            if cascade.status_locked(item):
                raise ToolError("该物品是子物品，状态随主物品管理，不可单独修改")
            cascade.change_status(db, item, to_status, _parse_date(display_date), notes)
        result = {"ok": True, "use_count": item.use_count, "status": item.status}
    return result


@mcp.tool()
def add_valuation(item_id: int, value: float, value_date: str | None = None,
                  content: str = "") -> dict:
    """为物品添加价值记录（合并了原售出记录）：时间 + 内容 + 当前价值。

    content 为自由文本，例如"闲鱼市场价""出闲鱼""送人"；value 为该时点价格。
    物品当前价值取最新一条记录；涨跌对比物品最终价（初始价值）。
    """
    if value < 0:
        raise ToolError("价值不能为负数")
    with _db() as db:
        item = _get_item(db, item_id)
        rec = ValueRecord(
            item_id=item.id, value_date=_parse_date(value_date, "记录时间") or date.today(),
            value=value, notes=content,
        )
        db.add(rec)
        db.flush()
        result = {
            "id": rec.id, "value": rec.value,
            "current_value": values.current_value(item, db),
            "delta": values.value_delta(item, db),
        }
    return result


# ---- 分类 / 位置 / 标签 ----

@mcp.tool()
def list_categories() -> list:
    """列出全部分类（扁平结构，含 parent_id 与物品数量）。"""
    with _db() as db:
        counts: dict[int, int] = {}
        for cid, in db.query(Item.category_id).filter(Item.category_id.isnot(None)).all():
            counts[cid] = counts.get(cid, 0) + 1
        return [
            {
                "id": c.id, "name": c.name, "parent_id": c.parent_id,
                "icon": c.icon, "sort_order": c.sort_order,
                "item_count": counts.get(c.id, 0),
            }
            for c in db.query(Category).order_by(Category.sort_order, Category.id).all()
        ]


@mcp.tool()
def create_category(name: str, parent_id: int | None = None, icon: str | None = None) -> dict:
    """新建分类；parent_id 为空则创建顶级分类。"""
    if not name.strip():
        raise ToolError("分类名称不能为空")
    with _db() as db:
        if parent_id is not None and not db.get(Category, parent_id):
            raise ToolError(f"父分类 {parent_id} 不存在")
        cat = Category(name=name.strip(), parent_id=parent_id, icon=icon)
        db.add(cat)
        db.flush()
        result = {"id": cat.id, "name": cat.name, "parent_id": cat.parent_id}
    return result


@mcp.tool()
def list_locations() -> list:
    """列出全部存放位置（扁平结构，含 parent_id、编号 code 与物品数量）。"""
    with _db() as db:
        counts: dict[int, int] = {}
        for lid, in db.query(Item.location_id).filter(Item.location_id.isnot(None)).all():
            counts[lid] = counts.get(lid, 0) + 1
        return [
            {
                "id": loc.id, "name": loc.name, "parent_id": loc.parent_id,
                "code": loc.code, "sort_order": loc.sort_order,
                "item_count": counts.get(loc.id, 0),
            }
            for loc in db.query(Location).order_by(Location.sort_order, Location.id).all()
        ]


@mcp.tool()
def create_location(name: str, parent_id: int | None = None,
                    code: str | None = None) -> dict:
    """新建存放位置；不传 code 时按层级自动生成编号（如 1、2-1）。"""
    if not name.strip():
        raise ToolError("位置名称不能为空")
    with _db() as db:
        if parent_id is not None and not db.get(Location, parent_id):
            raise ToolError(f"父位置 {parent_id} 不存在")
        if code and db.query(Location).filter(Location.code == code).count():
            raise ToolError(f"位置编号 {code} 已被使用")
        loc = Location(name=name.strip(), parent_id=parent_id,
                       code=code or _auto_code(db, parent_id))
        db.add(loc)
        db.flush()
        result = {"id": loc.id, "name": loc.name, "code": loc.code}
    return result


@mcp.tool()
def list_tags() -> list:
    """列出全部标签。"""
    with _db() as db:
        return [
            {"id": t.id, "name": t.name, "color": t.color, "is_hidden": t.is_hidden}
            for t in db.query(Tag).order_by(Tag.name).all()
        ]


@mcp.tool()
def create_tag(name: str, color: str | None = None) -> dict:
    """新建标签；color 为十六进制颜色（如 #4F6EF2），可留空。"""
    if not name.strip():
        raise ToolError("标签名称不能为空")
    with _db() as db:
        if db.query(Tag).filter(Tag.name == name.strip()).count():
            raise ToolError(f"标签「{name.strip()}」已存在（可用 list_tags 查询 id）")
        tag = Tag(name=name.strip(), color=color)
        db.add(tag)
        db.flush()
        result = {"id": tag.id, "name": tag.name}
    return result


# ---- 待办 ----

@mcp.tool()
def list_todos(done: bool | None = None, kind: str | None = None,
               limit: int = 50) -> list:
    """列出待办；done=True 只看已完成、False 只看未完成、不传为全部；
    kind 可选 want(想要)/do(待办)。"""
    limit = max(1, min(int(limit), 200))
    with _db() as db:
        q = db.query(Todo)
        if done is not None:
            q = q.filter(Todo.done == done)
        if kind:
            q = q.filter(Todo.kind == kind)
        todos = q.order_by(Todo.done, Todo.sort_order, Todo.id.desc()).limit(limit).all()
        item_ids = {t.item_id for t in todos if t.item_id}
        items = {i.id: i for i in db.query(Item).filter(Item.id.in_(item_ids or {0})).all()}
        return [
            {
                "id": t.id, "title": t.title, "notes": t.notes, "kind": t.kind,
                "done": t.done, "item_id": t.item_id,
                "item_name": items[t.item_id].name if t.item_id in items else None,
                "created_at": t.created_at.isoformat() if t.created_at else None,
                "done_at": t.done_at.isoformat() if t.done_at else None,
            }
            for t in todos
        ]


@mcp.tool()
def create_todo(title: str, notes: str = "", kind: str = "do",
                item_id: int | None = None) -> dict:
    """新建待办；kind 可选 want(想要)/do(待办)，item_id 可关联物品。"""
    if not title.strip():
        raise ToolError("待办标题不能为空")
    if kind not in ("want", "do"):
        raise ToolError("kind 只能是 want 或 do")
    with _db() as db:
        if item_id is not None:
            _get_item(db, item_id)
        todo = Todo(title=title.strip(), notes=notes, kind=kind, item_id=item_id)
        db.add(todo)
        db.flush()
        result = {"id": todo.id, "title": todo.title}
    return result


@mcp.tool()
def update_todo(todo_id: int, title: str | None = None, notes: str | None = None,
                kind: str | None = None, done: bool | None = None) -> dict:
    """更新待办：改标题/备注/类型，或勾选完成（done=True/False）。"""
    from datetime import datetime
    with _db() as db:
        todo = db.get(Todo, todo_id)
        if not todo:
            raise ToolError(f"待办 {todo_id} 不存在")
        if kind is not None and kind not in ("want", "do"):
            raise ToolError("kind 只能是 want 或 do")
        if title is not None:
            if not title.strip():
                raise ToolError("待办标题不能为空")
            todo.title = title.strip()
        if notes is not None:
            todo.notes = notes
        if kind is not None:
            todo.kind = kind
        if done is not None and bool(done) != todo.done:
            todo.done = bool(done)
            todo.done_at = datetime.now() if todo.done else None
        result = {"id": todo.id, "done": todo.done}
    return result


# ---- 总览 ----

@mcp.tool()
def get_overview() -> dict:
    """总览统计：物品数量与状态分布、实物资产价值、虚拟物品投入、待办数量、最近更新的物品。"""
    with _db() as db:
        items = db.query(Item).all()
        status_counts = {s: 0 for s in ITEM_STATUSES}
        type_counts = {"physical": 0, "virtual": 0}
        for it in items:
            status_counts[it.status] = status_counts.get(it.status, 0) + 1
            type_counts[it.item_type] = type_counts.get(it.item_type, 0) + 1
        costs = values.current_value_map(db, items)
        asset_value = round(sum(
            costs[i.id] for i in items
            if i.item_type == "physical" and i.status not in ("sold", "scrapped")), 2)
        virtual_value = round(sum(
            costs[i.id] for i in items if i.item_type == "virtual"), 2)
        latest = db.query(Item).order_by(Item.updated_at.desc()).limit(8).all()
        return {
            "item_count": len(items),
            "type_counts": type_counts,
            "status_counts": status_counts,
            "asset_value": asset_value,
            "virtual_value": virtual_value,
            "open_todos": db.query(Todo).filter(Todo.done == False).count(),  # noqa: E712
            "latest_items": [_item_brief(i) for i in latest],
        }


# ---------- HTTP 挂载与鉴权 ----------

class _MCPAuthMiddleware:
    """MCP 端点鉴权：Bearer 令牌（也接受 X-MCP-Token 头）。

    与 Web 登录态相互独立：令牌长期有效，只在设置页手动重置时更换。
    令牌未初始化时（例如升级后首次启动且从未打开设置页）自动生成，
    保证端点**始终**需要令牌，不存在"还没生成令牌所以放行"的窗口。
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        with _db() as db:
            cfg = get_setting(db, "mcp")
            enabled = cfg.get("enabled", True)
            expected = ensure_mcp_token(db) if enabled else cfg.get("token")
        if not enabled:
            return await _reject(send, 403, "MCP 服务已关闭，请在设置页开启")
        if expected:
            headers = {k.decode("latin-1").lower(): v.decode("latin-1")
                       for k, v in scope.get("headers", [])}
            auth = headers.get("authorization", "")
            presented = auth[7:].strip() if auth.lower().startswith("bearer ") \
                else headers.get("x-mcp-token", "").strip()
            if not presented or not hmac.compare_digest(
                    presented.encode("utf-8"), expected.encode("utf-8")):
                return await _reject(send, 401, "MCP 令牌无效，请在设置页复制最新令牌")
        await self.app(scope, receive, send)


async def _reject(send, status: int, message: str) -> None:
    body = json.dumps({"error": message}, ensure_ascii=False).encode()
    await send({
        "type": "http.response.start",
        "status": status,
        "headers": [(b"content-type", b"application/json; charset=utf-8"),
                    (b"content-length", str(len(body)).encode())],
    })
    await send({"type": "http.response.body", "body": body})


def build_mcp_routes() -> list[Route]:
    """构造挂到 FastAPI 上的 MCP 路由（路径 /mcp，无尾部斜杠跳转）。"""
    mcp.streamable_http_app()  # 懒初始化 session manager（必须在取 session_manager 前调用）
    handler = _MCPAuthMiddleware(StreamableHTTPASGIApp(mcp.session_manager))
    return [Route(MCP_PATH, endpoint=handler)]


def mcp_lifespan():
    """FastAPI lifespan 中启动/关闭 MCP 会话管理器。"""
    return mcp.session_manager.run()