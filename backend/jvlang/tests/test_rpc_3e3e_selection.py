import importlib

import pytest

selection_rpc = importlib.import_module("jvlang.agent_rpc.rpc_3e3e_selection")


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://www.3e3e.cn/user/login", True),
        ("https://www.3e3e.cn/user/login/", True),
        ("https://www.3e3e.cn/login", True),
        ("https://sso.3e3e.cn/?params=x", True),
        ("https://www.3e3e.cn/", False),
        ("https://www.3e3e.cn/newstyle/page1.html", False),
        ("https://example.com/user/login", False),
        ("", False),
    ],
)
def test_is_3e3e_login_url(url, expected):
    assert selection_rpc._is_3e3e_login_url(url) is expected


@pytest.mark.parametrize(
    ("total_links", "result_count", "failure_count", "expected"),
    [
        (100, 3, 97, True),
        (20, 4, 16, True),
        (10, 2, 8, True),
        (100, 25, 75, False),
        (10, 3, 7, False),
        (5, 2, 1, False),
        (0, 0, 10, False),
    ],
)
def test_should_fail_detail_collection(total_links, result_count, failure_count, expected):
    assert (
        selection_rpc._should_fail_detail_collection(total_links, result_count, failure_count)
        is expected
    )
