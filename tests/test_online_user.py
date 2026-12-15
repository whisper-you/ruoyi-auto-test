"""在线用户：会话列表、强制下线、监控权限。

强制下线删除 Redis 的 `login_tokens:<tokenId>`，是 F-09（删用户不清 token）
目前唯一的即时补救手段，所以单独验证：下线后旧 JWT 立即 401。
"""
import os

import allure
import pytest

pytestmark = [
    pytest.mark.api,
    # 在线列表读的是全局登录快照：并行 worker 同时登录/强制下线时，
    # /monitor/online/list 会在 keys() 和 getCacheObject 之间拿到已删除的
    # 会话并抛 NPE（F-23）。串行（CI 的跑法）覆盖，并行模式跳过。
    pytest.mark.skipif(
        bool(os.environ.get("PYTEST_XDIST_WORKER")),
        reason="依赖全局会话快照，与并行登录冲突（F-23），-n 下跳过",
    ),
    allure.epic("若依系统管理"),
    allure.feature("在线用户"),
]


def _online_row(client, token, user_name: str) -> dict:
    body = client.list_online_users(token, userName=user_name).json()
    assert body["code"] == 200
    assert body["total"] == 1, f"在线列表数量不符合预期：{body}"
    return body["rows"][0]


@allure.story("会话列表")
@allure.title("在线列表能按用户名查到刚登录的会话")
def test_online_list_contains_logged_in_user(client, token, user_factory, login_as):
    user = user_factory()
    login_as(user)

    row = _online_row(client, token, user["userName"])
    assert row["userName"] == user["userName"]
    assert row["deptName"] == "若依科技"
    assert row["tokenId"]


@allure.story("强制下线")
@allure.title("强制下线后旧 token 立即失效")
def test_force_logout_invalidates_token(client, token, user_factory, login_as):
    user = user_factory()
    user_token = login_as(user)
    row = _online_row(client, token, user["userName"])

    body = client.force_logout(token, row["tokenId"]).json()
    assert body["code"] == 200

    assert client.get_info(user_token).json()["code"] == 401
    assert (
        client.list_online_users(token, userName=user["userName"]).json()["total"] == 0
    )


@allure.story("权限")
@allure.title("无监控权限的角色不能查看或强退在线用户")
def test_online_endpoints_require_permission(client, restricted_token):
    listing = client.list_online_users(restricted_token).json()
    assert listing["code"] == 403
    assert "没有权限" in listing["msg"]

    forced = client.force_logout(restricted_token, "not-a-real-token").json()
    assert forced["code"] == 403
    assert "没有权限" in forced["msg"]
