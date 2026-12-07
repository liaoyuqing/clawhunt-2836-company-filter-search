"""查询构造函数：把 HTTP 查询参数翻译成 SQLAlchemy 2 select。

设计要点
- 全部用 SQLAlchemy 2 表达式构造，不做字符串拼接；唯一需要会话级配置的
  pg_trgm 阈值也走 set_config() 绑定参数，而不是拼接 SQL 文本。
- 组织隔离：所有查询自动追加当前用户的 org_id 条件，调用方无法关闭。
- 软删除与合并：默认排除 deleted_at 非空与 merged_into_id 非空的记录。
"""
from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field

from sqlalchemy import ColumnElement, Select, func, or_, select
from sqlalchemy.orm import Session

from .models import Company, Membership

# GB 32100-2015 统一社会信用代码字符集：0-9 与 A-Z 去掉 I、O、S、V、Z（共 31 个字符）。
USCC_CHARSET = set("0123456789ABCDEFGHJKLMNPQRTUWXY")

# 会籍“在册”状态：active 与 expiring。
ACTIVE_MEMBERSHIP_STATUSES = ("active", "expiring")

DEFAULT_SORT = "-updated_at"

# sort 白名单：请求方只能在这几个键里选，其余一律 422。
SORT_WHITELIST: dict[str, ColumnElement] = {
    "name": Company.name.asc(),
    DEFAULT_SORT: Company.updated_at.desc(),
    "-health_score": Company.health_score.desc().nullslast(),
    "-lifecycle_changed_at": Company.lifecycle_changed_at.desc().nullslast(),
}

_INDUSTRY_CODE_RE = re.compile(r"^[A-T][0-9]{0,4}$")


class QueryError(ValueError):
    """参数语义错误，路由层统一转 422。"""

    def __init__(self, field_name: str, message: str) -> None:
        super().__init__(message)
        self.field_name = field_name
        self.message = message


@dataclass(slots=True)
class CompanyFilters:
    """已校验的筛选条件集合。"""

    org_id: uuid.UUID
    lifecycle_status: tuple[str, ...] = ()
    industry_code: str | None = None
    owner_user_ids: tuple[uuid.UUID, ...] = ()
    site_id: uuid.UUID | None = None
    health_score_min: int | None = None
    health_score_max: int | None = None
    staff_size: tuple[str, ...] = ()
    has_active_membership: bool = False
    created_from: object | None = None
    created_to: object | None = None
    q: str | None = None
    sort: str = DEFAULT_SORT
    sort_explicit: bool = False
    page: int = 1
    page_size: int = 20
    site_scope: tuple[uuid.UUID, ...] = field(default=())

    @property
    def similarity_query(self) -> str | None:
        """需要走 pg_trgm 相似度排序的关键字（信用代码精确查询时为 None）。"""
        return self.q if self.q and not is_uscc_query(self.q) else None


def split_multi(raw: str | None) -> tuple[str, ...]:
    """逗号分隔多值 -> 去空去重保序的元组。"""
    if not raw:
        return ()
    seen: list[str] = []
    for part in raw.split(","):
        value = part.strip()
        if value and value not in seen:
            seen.append(value)
    return tuple(seen)


def compact_uscc(value: str) -> str:
    return value.replace(" ", "").strip().upper()


def is_uscc_query(value: str) -> bool:
    """去空格后为 18 位且全部落在信用代码字符集内。"""
    compact = compact_uscc(value)
    return len(compact) == 18 and all(ch in USCC_CHARSET for ch in compact)


def normalize_q(raw: str | None) -> str | None:
    if raw is None:
        return None
    value = raw.strip()
    if not value:
        return None
    if len(value) < 2:
        raise QueryError("q", "关键字 q 去空格后长度必须 ≥ 2")
    return value


def validate_sort(raw: str | None) -> str:
    value = (raw or "").strip()
    if not value:
        return DEFAULT_SORT
    if value not in SORT_WHITELIST:
        raise QueryError(
            "sort", "排序键不在白名单内，允许值：" + "、".join(SORT_WHITELIST.keys())
        )
    return value


def resolve_owner_ids(raw: str | None, current_user_id: uuid.UUID) -> tuple[uuid.UUID, ...]:
    """多值 owner：'me' 展开成当前用户，其余按 UUID 解析。"""
    resolved: list[uuid.UUID] = []
    for value in split_multi(raw):
        if value.lower() == "me":
            candidate = current_user_id
        else:
            try:
                candidate = uuid.UUID(value)
            except ValueError as exc:
                raise QueryError("owner_user_id", "无法解析的用户 ID：" + value) from exc
        if candidate not in resolved:
            resolved.append(candidate)
    return tuple(resolved)


def parse_industry_code(raw: str | None) -> str | None:
    if raw is None:
        return None
    value = raw.strip().upper()
    if not value:
        return None
    if not _INDUSTRY_CODE_RE.fullmatch(value):
        raise QueryError("industry_code", "行业代码应为门类字母 A–T，或门类字母加数字大类")
    return value


def filter_conditions(filters: CompanyFilters) -> list[ColumnElement]:
    """把筛选条件拆成一串可复用的 WHERE 谓词。

    count 与数据页各自组装 select，共用同一组条件——避免为了数总数
    去计算每行的“当前会籍档位”标量子查询（5 万行时是纯浪费）。
    """
    conds: list[ColumnElement] = [
        Company.org_id == filters.org_id,
        Company.deleted_at.is_(None),
        Company.merged_into_id.is_(None),
    ]

    if filters.lifecycle_status:
        conds.append(Company.lifecycle_status.in_(filters.lifecycle_status))

    if filters.industry_code:
        code = filters.industry_code
        if len(code) == 1:
            # 门类字母：匹配该门类下全部大类（C -> C13、C26、C35…）。
            conds.append(Company.industry_code.startswith(code))
        else:
            conds.append(Company.industry_code == code)

    if filters.owner_user_ids:
        conds.append(Company.owner_user_id.in_(filters.owner_user_ids))

    if filters.site_id is not None:
        conds.append(Company.site_id == filters.site_id)

    if filters.site_scope:
        conds.append(or_(Company.site_id.is_(None), Company.site_id.in_(filters.site_scope)))

    if filters.health_score_min is not None:
        conds.append(Company.health_score >= filters.health_score_min)
    if filters.health_score_max is not None:
        conds.append(Company.health_score <= filters.health_score_max)

    if filters.staff_size:
        conds.append(Company.staff_size.in_(filters.staff_size))

    if filters.has_active_membership:
        conds.append(active_membership_exists())

    if filters.created_from is not None:
        conds.append(Company.created_at >= filters.created_from)
    if filters.created_to is not None:
        conds.append(Company.created_at <= filters.created_to)

    if filters.q:
        if is_uscc_query(filters.q):
            conds.append(Company.uscc == compact_uscc(filters.q))
        else:
            conds.append(similarity_predicate(filters.q))

    return conds


def build_count_query(filters: CompanyFilters) -> Select:
    """总数：只做行数统计，不取任何列、不算会籍档位。"""
    return select(func.count()).select_from(Company).where(*filter_conditions(filters))


def build_base_query(filters: CompanyFilters) -> Select:
    """构造列查询（不含排序与分页），列白名单即接口契约的列表项字段。"""
    return select(
        Company.id.label("id"),
        Company.name.label("name"),
        Company.short_name.label("short_name"),
        Company.uscc.label("uscc"),
        Company.industry_code.label("industry_code"),
        Company.lifecycle_status.label("lifecycle_status"),
        Company.health_score.label("health_score"),
        Company.owner_user_id.label("owner_user_id"),
        Company.updated_at.label("updated_at"),
        current_membership_tier().label("current_membership_tier"),
    ).where(*filter_conditions(filters))


def active_membership_exists() -> ColumnElement:
    """EXISTS 子查询：存在 status 为 active 或 expiring 的会籍。"""
    return (
        select(Membership.id)
        .where(Membership.company_id == Company.id)
        .where(Membership.deleted_at.is_(None))
        .where(Membership.status.in_(ACTIVE_MEMBERSHIP_STATUSES))
        .exists()
    )


def current_membership_tier() -> ColumnElement:
    """当前有效会籍的档位：按结束时间倒序取第一条，无则 NULL。"""
    return (
        select(Membership.tier)
        .where(Membership.company_id == Company.id)
        .where(Membership.deleted_at.is_(None))
        .where(Membership.status.in_(ACTIVE_MEMBERSHIP_STATUSES))
        .order_by(Membership.end_at.desc().nullslast(), Membership.start_at.desc())
        .limit(1)
        .scalar_subquery()
    )


def similarity_predicate(q: str) -> ColumnElement:
    """pg_trgm 相似度过滤：name 或 short_name 的相似度不小于阈值。

    使用 % 运算符而非 similarity() 比较：% 直接消费会话级 GUC
    pg_trgm.similarity_threshold（本服务固定为 0.3，见 config），
    语义等价但可以命中 GIN trgm 索引，避免全表逐行计算。
    """
    return or_(Company.name.op("%")(q), Company.short_name.op("%")(q))


def similarity_expression(q: str) -> ColumnElement:
    name_sim = func.similarity(Company.name, q)
    short_sim = func.similarity(func.coalesce(Company.short_name, ""), q)
    return func.greatest(name_sim, short_sim)


def apply_order(stmt: Select, filters: CompanyFilters) -> Select:
    """排序：未显式指定 sort 且带模糊关键字时按相似度降序，否则走白名单。"""
    if filters.similarity_query and not filters.sort_explicit:
        stmt = stmt.order_by(similarity_expression(filters.similarity_query).desc())
    stmt = stmt.order_by(SORT_WHITELIST[filters.sort])
    # 稳定排序：同分时用 id 兜底，避免分页抖动。
    return stmt.order_by(Company.id.asc())


def set_trgm_threshold(session: Session) -> None:
    """会话级设置 pg_trgm 相似度阈值（绑定参数，不拼接 SQL）。"""
    from .config import get_settings

    session.execute(
        select(
            func.set_config(
                "pg_trgm.similarity_threshold", str(get_settings().similarity_threshold), True
            )
        )
    )