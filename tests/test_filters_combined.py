"""AC1 后半：组合筛选 ≥3 条用例（覆盖两两组合与三项组合）。"""
from __future__ import annotations

from .conftest import SITE_X, SITE_Y, USER_1, USER_2, get


def test_combo_lifecycle_and_industry(client, headers):
    body = get(client, headers, lifecycle_status="active_coop", industry_code="C", page_size=100).json()
    assert body["total"] == 2
    assert {i["industry_code"] for i in body["items"]} == {"C26", "C35"}


def test_combo_lifecycle_owner_and_health(client, headers):
    body = get(
        client,
        headers,
        lifecycle_status="active_coop,churned",
        owner_user_id=f"{USER_1},{USER_2}",
        health_score_min=70,
        page_size=100,
    ).json()
    assert body["total"] == 3
    assert {i["short_name"] for i in body["items"]} == {"星河智造", "星河数据", "星轨新材"}


def test_combo_membership_staff_and_industry(client, headers):
    body = get(
        client,
        headers,
        has_active_membership="true",
        staff_size="m,l",
        industry_code="C",
        page_size=100,
    ).json()
    assert body["total"] == 2
    assert {i["short_name"] for i in body["items"]} == {"星河智造", "星轨新材"}


def test_combo_site_scope_and_lifecycle(client, headers):
    scoped = dict(headers, **{"X-Site-Ids": str(SITE_X)})
    body = get(client, scoped, lifecycle_status="churned", page_size=100).json()
    assert body["total"] == 0  # 唯一 churned 企业在 SITE_Y，被数据范围挡掉


def test_combo_q_and_lifecycle_and_owner(client, headers):
    """AC2 压测用的同一条组合：q + lifecycle_status + owner_user_id。"""
    body = get(
        client,
        headers,
        q="星河",
        lifecycle_status="active_coop",
        owner_user_id=f"me,{USER_2}",
        page_size=100,
    ).json()
    assert body["total"] == 2
    assert {i["short_name"] for i in body["items"]} == {"星河智造", "星河数据"}


def test_combo_q_uscc_and_site(client, headers):
    body = get(client, headers, q="91310101MA1FL2XK9D", site_id=str(SITE_Y)).json()
    assert body["total"] == 1
    body_miss = get(client, headers, q="91310101MA1FL2XK9D", site_id=str(SITE_X)).json()
    assert body_miss["total"] == 0


def test_combo_created_range_and_owner(client, headers):
    body = get(
        client,
        headers,
        created_from="2026-05-01T00:00:00+00:00",
        created_to="2026-06-30T00:00:00+00:00",
        owner_user_id=str(USER_1),
        page_size=100,
    ).json()
    assert body["total"] >= 4


def test_combo_all_parameters_together(client, headers):
    body = get(
        client,
        headers,
        q="星河",
        lifecycle_status="active_coop",
        industry_code="C",
        owner_user_id="me",
        site_id=str(SITE_X),
        health_score_min=80,
        health_score_max=95,
        staff_size="m",
        has_active_membership="true",
        created_from="2026-01-01T00:00:00+00:00",
        sort="-health_score",
        page=1,
        page_size=10,
    ).json()
    assert body["total"] == 1
    assert body["items"][0]["short_name"] == "星河智造"
