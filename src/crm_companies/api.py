"""GET /api/crm/companies：企业列表筛选与搜索。"""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from .db import get_db
from .filters import (
    CompanyFilters,
    QueryError,
    apply_order,
    build_base_query,
    build_count_query,
    normalize_q,
    parse_industry_code,
    resolve_owner_ids,
    set_trgm_threshold,
    split_multi,
    validate_sort,
)
from .schemas import CompanyListResponse
from .security import Principal, get_principal

router = APIRouter(prefix="/api/crm", tags=["crm-companies"])


def _unprocessable(field_name: str, message: str) -> HTTPException:
    return HTTPException(
        status_code=422,
        detail=[{"loc": ["query", field_name], "msg": message, "type": "value_error"}],
    )


def _to_filters(
    principal: Principal,
    *,
    lifecycle_status: str | None,
    industry_code: str | None,
    owner_user_id: str | None,
    site_id: uuid.UUID | None,
    health_score_min: int | None,
    health_score_max: int | None,
    staff_size: str | None,
    has_active_membership: bool,
    created_from: datetime | None,
    created_to: datetime | None,
    q: str | None,
    sort: str | None,
    page: int,
    page_size: int,
) -> CompanyFilters:
    try:
        parsed_sort = validate_sort(sort)
        parsed_q = normalize_q(q)
        parsed_industry = parse_industry_code(industry_code)
        owners = resolve_owner_ids(owner_user_id, principal.user_id)
    except QueryError as exc:
        raise _unprocessable(exc.field_name, exc.message) from exc

    if (
        health_score_min is not None
        and health_score_max is not None
        and health_score_min > health_score_max
    ):
        raise _unprocessable("health_score_min", "health_score_min 不能大于 health_score_max")

    return CompanyFilters(
        org_id=principal.org_id,
        lifecycle_status=split_multi(lifecycle_status),
        industry_code=parsed_industry,
        owner_user_ids=owners,
        site_id=site_id,
        health_score_min=health_score_min,
        health_score_max=health_score_max,
        staff_size=split_multi(staff_size),
        has_active_membership=bool(has_active_membership),
        created_from=created_from,
        created_to=created_to,
        q=parsed_q,
        sort=parsed_sort,
        sort_explicit=bool(sort and sort.strip()),
        page=page,
        page_size=page_size,
        site_scope=principal.site_ids,
    )


@router.get(
    "/companies",
    response_model=CompanyListResponse,
    summary="企业列表：名称模糊、信用代码精确与在册会籍过滤",
)
def list_companies(
    principal: Annotated[Principal, Depends(get_principal)],
    db: Annotated[Session, Depends(get_db)],
    page: Annotated[int, Query(ge=1, description="页码，从 1 开始")] = 1,
    page_size: Annotated[int, Query(ge=1, le=100, description="每页条数，默认 20，最大 100")] = 20,
    lifecycle_status: Annotated[str | None, Query(description="生命周期状态，逗号分隔多值")] = None,
    industry_code: Annotated[str | None, Query(description="门类字母或完整行业代码")] = None,
    owner_user_id: Annotated[str | None, Query(description="负责人 ID，逗号分隔多值，支持 me")] = None,
    site_id: Annotated[uuid.UUID | None, Query(description="站点 ID")] = None,
    health_score_min: Annotated[int | None, Query(ge=0, le=100)] = None,
    health_score_max: Annotated[int | None, Query(ge=0, le=100)] = None,
    staff_size: Annotated[str | None, Query(description="人员规模，逗号分隔多值")] = None,
    has_active_membership: Annotated[bool, Query(description="true 时只返回在册会籍企业")] = False,
    created_from: Annotated[datetime | None, Query(description="创建时间下界（含）")] = None,
    created_to: Annotated[datetime | None, Query(description="创建时间上界（含）")] = None,
    q: Annotated[str | None, Query(description="关键字：18 位信用代码精确，否则名称模糊")] = None,
    sort: Annotated[
        str | None,
        Query(description="排序键：name / -updated_at / -health_score / -lifecycle_changed_at"),
    ] = None,
) -> CompanyListResponse:
    filters = _to_filters(
        principal,
        lifecycle_status=lifecycle_status,
        industry_code=industry_code,
        owner_user_id=owner_user_id,
        site_id=site_id,
        health_score_min=health_score_min,
        health_score_max=health_score_max,
        staff_size=staff_size,
        has_active_membership=has_active_membership,
        created_from=created_from,
        created_to=created_to,
        q=q,
        sort=sort,
        page=page,
        page_size=page_size,
    )

    # 阈值必须在任何相似度谓词执行前设置：count 与数据页共用它。
    set_trgm_threshold(db)

    total = int(db.execute(build_count_query(filters)).scalar_one())

    base = build_base_query(filters)

    page_stmt = apply_order(base, filters).limit(page_size).offset((page - 1) * page_size)
    rows = db.execute(page_stmt).mappings().all()

    return CompanyListResponse(
        items=[dict(row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
    )