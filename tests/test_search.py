"""AC1/AC3：关键字 q 的信用代码精确与名称模糊两条路径。"""
from __future__ import annotations

from .conftest import get

USCC_ONE = "91310101MA1FL2XK7B"


def test_ac3_uscc_query_returns_exactly_one(client, headers):
    body = get(client, headers, q=USCC_ONE).json()
    assert body["total"] == 1
    assert len(body["items"]) == 1
    item = body["items"][0]
    assert item["uscc"] == USCC_ONE
    assert item["name"] == "星河智造科技有限公司"


def test_ac3_uscc_lowercase_normalized(client, headers):
    body = get(client, headers, q=USCC_ONE.lower()).json()
    assert body["total"] == 1 and body["items"][0]["uscc"] == USCC_ONE


def test_ac3_uscc_with_spaces_normalized(client, headers):
    spaced = USCC_ONE[:6] + " " + USCC_ONE[6:]
    body = get(client, headers, q=spaced).json()
    assert body["total"] == 1 and body["items"][0]["uscc"] == USCC_ONE


def test_ac3_uscc_not_found_returns_empty(client, headers):
    body = get(client, headers, q="91110000MA01ABCD1X").json()
    assert body["total"] == 0 and body["items"] == []


def test_uscc_like_but_invalid_charset_falls_back_to_similarity(client, headers):
    # 含 I/O 等不在信用代码字符集内的 18 位串，应按名称模糊处理而不是精确匹配
    body = get(client, headers, q="91310101MA1FL2XKIB").json()
    assert body["total"] == 0


def test_similarity_matches_name(client, headers):
    body = get(client, headers, q="星河").json()
    assert body["total"] >= 2
    assert all("星河" in i["name"] or (i["short_name"] and "星河" in i["short_name"]) for i in body["items"])


def test_similarity_matches_short_name(client, headers):
    body = get(client, headers, q="澄野文旅").json()
    assert body["total"] >= 1
    assert body["items"][0]["short_name"] == "澄野文旅"


def test_similarity_ordering_descending(client, headers):
    body = get(client, headers, q="星河数据", page_size=100).json()
    assert body["total"] >= 1
    # 完全匹配的应排在第一
    assert body["items"][0]["short_name"] == "星河数据"


def test_q_too_short_rejected(client, headers):
    resp = get(client, headers, q="星")
    assert resp.status_code == 422
    assert resp.json()["detail"][0]["loc"] == ["query", "q"]


def test_q_whitespace_only_treated_as_absent(client, headers):
    body = get(client, headers, q="   ").json()
    assert body["total"] == 7


def test_q_two_chars_ok(client, headers):
    assert get(client, headers, q="星河").status_code == 200


def test_explicit_sort_overrides_similarity_order(client, headers):
    body = get(client, headers, q="星河", sort="name", page_size=100).json()
    names = [i["name"] for i in body["items"]]
    assert names == sorted(names)
