"""AC4：sort 白名单与 422。"""
from __future__ import annotations

import pytest

from .conftest import get

WHITELIST = ["name", "-updated_at", "-health_score", "-lifecycle_changed_at"]


@pytest.mark.parametrize("key", WHITELIST)
def test_whitelist_keys_accepted(client, headers, key):
    assert get(client, headers, sort=key).status_code == 200


def test_ac4_unknown_sort_returns_422(client, headers):
    resp = get(client, headers, sort="created_at")
    assert resp.status_code == 422
    detail = resp.json()["detail"]
    assert detail[0]["loc"] == ["query", "sort"]
    assert "白名单" in detail[0]["msg"]


@pytest.mark.parametrize("bad", ["name desc", "NAME", "health_score", "id", "-created_at", "name;drop"])
def test_ac4_injectionish_and_case_variants_rejected(client, headers, bad):
    resp = get(client, headers, sort=bad)
    assert resp.status_code == 422
    assert resp.json()["detail"][0]["loc"] == ["query", "sort"]


def test_default_sort_is_updated_desc(client, headers):
    items = get(client, headers, page_size=100).json()["items"]
    stamps = [i["updated_at"] for i in items]
    assert stamps == sorted(stamps, reverse=True)


def test_sort_name_ascending(client, headers):
    items = get(client, headers, sort="name", page_size=100).json()["items"]
    assert [i["name"] for i in items] == sorted(i["name"] for i in items)


def test_sort_health_desc_nulls_last(client, headers):
    scores = [i["health_score"] for i in get(client, headers, sort="-health_score", page_size=100).json()["items"]]
    assert scores == sorted(scores, reverse=True)


def test_sort_lifecycle_changed_at_desc(client, headers):
    items = get(client, headers, sort="-lifecycle_changed_at", page_size=100).json()["items"]
    # 夹具：星河智造=T-3d、星河数据=T-2d、海岚医械=T-5d，其余为 NOW(T)。
    # 降序时 NOW 组在前（同分按 id 升序 → 南屿能源 id 最小），最后是海岚医械。
    assert items[0]["short_name"] == "南屿能源"
    assert items[-1]["short_name"] == "海岚医械"
