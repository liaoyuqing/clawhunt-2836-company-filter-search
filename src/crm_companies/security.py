"""S2-IAM 接口桩：本单只消费调用方身份，不实现登录与授权。

对接点：真实实现应校验 IAM 签发的访问令牌，从令牌声明中取 user_id 与 org_id，
并把数据范围（可见 site）注入 Principal。此处用请求头透传，便于集成期联调。
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field

from fastapi import Header, HTTPException, status


@dataclass(frozen=True)
class Principal:
    user_id: uuid.UUID
    org_id: uuid.UUID
    site_ids: tuple[uuid.UUID, ...] = field(default=())

    def can_see_site(self, site_id: uuid.UUID | None) -> bool:
        if site_id is None or not self.site_ids:
            return True
        return site_id in self.site_ids


def _unauthorized(code: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail={"code": code, "message": "缺少或非法的调用方身份，请由 S2-IAM 网关注入"},
    )


def _parse_uuid(raw: str, header_name: str) -> uuid.UUID:
    try:
        return uuid.UUID(str(raw).strip())
    except (ValueError, AttributeError, TypeError) as exc:
        raise _unauthorized("invalid_" + header_name.lower().replace("-", "_")) from exc


def get_principal(
    x_user_id: str | None = Header(None, alias="X-User-Id", description="IAM 接口桩：当前用户 ID"),
    x_org_id: str | None = Header(None, alias="X-Org-Id", description="IAM 接口桩：当前组织 ID"),
    x_site_ids: str | None = Header(None, alias="X-Site-Ids", description="可选：逗号分隔的可见站点"),
) -> Principal:
    if not x_user_id or not x_org_id:
        raise _unauthorized("missing_identity")
    sites: tuple[uuid.UUID, ...] = ()
    if x_site_ids:
        sites = tuple(
            _parse_uuid(part, "X-Site-Ids") for part in x_site_ids.split(",") if part.strip()
        )
    return Principal(
        user_id=_parse_uuid(x_user_id, "X-User-Id"),
        org_id=_parse_uuid(x_org_id, "X-Org-Id"),
        site_ids=sites,
    )
