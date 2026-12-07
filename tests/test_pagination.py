"""分页与响应信封。"""
from __future__ import annotations

from .conftest import get


def test_defaults_page_1_size_20(client, headers):
    resp = get(client, headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["page"] == 1
    assert body["page_size"] == 20
    assert set(body) == {"items", "total", "page", "page_size"}
    assert body["total"] == len(body["items"]) <= 20


def test_page_and_page_size_echoed(client, headers):
    first = get(client, headers, page=1, page_size=2).json()
    second = get(client, headers, page=2, page_size=2).json()
    assert first["page_size"] == 2 and second["page"] == 2
    assert len(first["items"]) == 2
    assert {i["id"] for i in first["items"]}.isdisjoint({i["id"] for i in second["items"]})
    assert first["total"] == second["total"] == 7


def test_page_below_one_rejected(client, headers):
    resp = get(client, headers, page=0)
    assert resp.status_code == 422


def test_page_size_above_100_rejected(client, headers):
    resp = get(client, headers, page_size=101)
    assert resp.status_code == 422
    assert resp.json()["detail"][0]["loc"][-1] == "page_size"


def test_page_size_100_accepted(client, headers):
    assert get(client, headers, page_size=100).status_code == 200


def test_page_beyond_total_is_empty_not_error(client, headers):
    body = get(client, headers, page=99, page_size=20).json()
    assert body["items"] == [] and body["total"] == 7


def test_item_field_set_exact(client, headers):
    items = get(client, headers, page_size=100).json()["items"]
    expected = {
        "id", "name", "short_name", "uscc", "industry_code", "lifecycle_status",
        "health_score", "owner_user_id", "current_membership_tier", "updated_at",
    }
    assert all(set(item) == expected for item in items)
