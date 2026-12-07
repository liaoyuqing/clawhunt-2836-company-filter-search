"""AC1 前半：每个筛选参数至少 1 条用例。"""
from __future__ import annotations

from .conftest import SITE_X, SITE_Y, USER_1, USER_2, USER_3, get


def test_lifecycle_status_single_value(client, headers):
    body = get(client, headers, lifecycle_status="churned", page_size=100).json()
    assert body["total"] == 1
    assert body["items"][0]["name"] == "南屿绿色能源股份有限公司"


def test_lifecycle_status_multi_value(client, headers):
    body = get(client, headers, lifecycle_status="churned,prospect", page_size=100).json()
    assert body["total"] == 2
    assert {i["lifecycle_status"] for i in body["items"]} == {"churned", "prospect"}


def test_industry_code_genre_letter_matches_all_divisions(client, headers):
    # C 门类下有 C13 / C26 / C27 / C35 四家（同组织的，排除 soft-delete 与合并后为 C13/C26/C27/C35）
    body = get(client, headers, industry_code="C", page_size=100).json()
    assert body["total"] == 4
    assert {i["industry_code"] for i in body["items"]} == {"C13", "C26", "C27", "C35"}


def test_industry_code_full_code_exact(client, headers):
    body = get(client, headers, industry_code="C35", page_size=100).json()
    assert body["total"] == 1
    assert body["items"][0]["industry_code"] == "C35"


def test_industry_code_unknown_division_returns_empty(client, headers):
    body = get(client, headers, industry_code="C99", page_size=100).json()
    assert body["total"] == 0 and body["items"] == []


def test_owner_user_id_single(client, headers):
    body = get(client, headers, owner_user_id=str(USER_2), page_size=100).json()
    assert body["total"] == 2
    assert {i["owner_user_id"] for i in body["items"]} == {str(USER_2)}


def test_owner_user_id_me_expands_to_current_user(client, headers):
    body = get(client, headers, owner_user_id="me", page_size=100).json()
    assert body["total"] >= 1
    assert {i["owner_user_id"] for i in body["items"]} == {str(USER_1)}


def test_owner_user_id_multi_me_plus_uuid(client, headers):
    body = get(client, headers, owner_user_id=f"me,{USER_3}", page_size=100).json()
    assert {i["owner_user_id"] for i in body["items"]} == {str(USER_1), str(USER_3)}


def test_owner_user_id_invalid_uuid_422(client, headers):
    resp = get(client, headers, owner_user_id="not-a-uuid")
    assert resp.status_code == 422
    assert resp.json()["detail"][0]["loc"] == ["query", "owner_user_id"]


def test_site_id_filter(client, headers):
    body = get(client, headers, site_id=str(SITE_Y), page_size=100).json()
    assert body["total"] == 1
    assert body["items"][0]["short_name"] == "南屿能源"


def test_site_scope_hides_other_sites(client, headers):
    scoped = dict(headers, **{"X-Site-Ids": str(SITE_X)})
    body = get(client, scoped, page_size=100).json()
    site_values = {i["id"] for i in body["items"]}
    hidden = get(client, headers, site_id=str(SITE_Y), page_size=100).json()["items"][0]["id"]
    assert hidden not in site_values


def test_health_score_min(client, headers):
    body = get(client, headers, health_score_min=72, page_size=100).json()
    assert body["total"] == 3
    assert all(i["health_score"] >= 72 for i in body["items"])


def test_health_score_max(client, headers):
    body = get(client, headers, health_score_max=51, page_size=100).json()
    assert all(i["health_score"] <= 51 for i in body["items"])


def test_health_score_range(client, headers):
    body = get(client, headers, health_score_min=60, health_score_max=80, page_size=100).json()
    assert body["total"] == 3
    assert all(60 <= i["health_score"] <= 80 for i in body["items"])


def test_health_score_min_greater_than_max_422(client, headers):
    resp = get(client, headers, health_score_min=90, health_score_max=10)
    assert resp.status_code == 422
    assert resp.json()["detail"][0]["loc"] == ["query", "health_score_min"]


def test_health_score_out_of_bounds_422(client, headers):
    assert get(client, headers, health_score_min=-1).status_code == 422
    assert get(client, headers, health_score_max=101).status_code == 422


def test_staff_size_single(client, headers):
    body = get(client, headers, staff_size="l", page_size=100).json()
    assert {i["short_name"] for i in body["items"]} == {"南屿能源", "澄野文旅"}


def test_staff_size_multi(client, headers):
    body = get(client, headers, staff_size="s,m", page_size=100).json()
    assert body["total"] == 5
    assert {i["short_name"] for i in body["items"]} == {"星河智造", "星河数据", "北岸供应链", "星轨新材", "海岚医械"}


def test_has_active_membership_true_uses_exists(client, headers):
    body = get(client, headers, has_active_membership="true", page_size=100).json()
    names = {i["name"] for i in body["items"]}
    assert names == {"星河智造科技有限公司", "星河数据服务有限公司", "澄野文旅发展有限公司", "星轨新材料有限公司"}


def test_has_active_membership_false_does_not_filter(client, headers):
    body = get(client, headers, has_active_membership="false", page_size=100).json()
    assert body["total"] == 7


def test_current_membership_tier_null_when_no_membership(client, headers):
    body = get(client, headers, has_active_membership="false", page_size=100).json()
    by_name = {i["short_name"]: i["current_membership_tier"] for i in body["items"]}
    assert by_name["北岸供应链"] is None
    assert by_name["星河智造"] == "gold"
    assert by_name["星河数据"] == "silver"
    assert by_name["澄野文旅"] == "platinum"


def test_created_from(client, headers):
    body = get(
        client, headers, created_from="2026-05-25T00:00:00+00:00", page_size=100
    ).json()
    assert body["total"] == 6
    assert "澄野文旅" not in {i["short_name"] for i in body["items"]}


def test_created_to(client, headers):
    body = get(
        client, headers, created_to="2026-05-25T00:00:00+00:00", page_size=100
    ).json()
    assert body["total"] == 1
    assert body["items"][0]["short_name"] == "澄野文旅"
