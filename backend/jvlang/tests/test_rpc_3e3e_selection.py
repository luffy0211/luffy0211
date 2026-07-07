import importlib
import json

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


def _write_state(path, cookies):
    path.write_text(json.dumps({"cookies": cookies}), encoding="utf-8")
    return str(path)


def test_has_3e3e_auth_cookies_accepts_current_login_state(tmp_path):
    state_file = _write_state(
        tmp_path / "3e3e_czy_state.json",
        [
            {"name": "3e3ecn_v2", "value": "token", "domain": ".3e3e.cn", "expires": 2000},
            {"name": "user_sid", "value": "sid", "domain": ".3e3e.cn", "expires": 2000},
            {"name": "user_is_user_login", "value": "1", "domain": ".3e3e.cn", "expires": 2000},
        ],
    )

    assert selection_rpc._has_3e3e_auth_cookies(state_file, now=1000) is True


def test_has_3e3e_auth_cookies_rejects_missing_or_expired_state(tmp_path):
    missing = _write_state(
        tmp_path / "missing.json",
        [
            {"name": "3e3ecn_v2", "value": "token", "domain": ".3e3e.cn", "expires": 2000},
            {"name": "user_sid", "value": "sid", "domain": ".3e3e.cn", "expires": 2000},
        ],
    )
    expired = _write_state(
        tmp_path / "expired.json",
        [
            {"name": "3e3ecn_v2", "value": "token", "domain": ".3e3e.cn", "expires": 900},
            {"name": "user_sid", "value": "sid", "domain": ".3e3e.cn", "expires": 2000},
            {"name": "user_is_user_login", "value": "1", "domain": ".3e3e.cn", "expires": 2000},
        ],
    )

    assert selection_rpc._has_3e3e_auth_cookies(missing, now=1000) is False
    assert selection_rpc._has_3e3e_auth_cookies(expired, now=1000) is False
