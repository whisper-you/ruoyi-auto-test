"""用户写操作正向闭环：建号 → 登录 → 授权 → 停用 → 重置密码 → 删除。

已有的用户用例只证明「接口调用成功、字段落库」；这一组关心的是管理员
改完之后，账号的实际行为有没有跟着变：能不能登录、权限有没有生效、
旧密码还认不认、删除后旧会话还能不能用。每条结论都再回数据库核一次。
"""
import allure
import pytest

from conftest import ROLE_MENU_USER_LIST

pytestmark = [
    pytest.mark.api,
    pytest.mark.user,
    allure.epic("若依系统管理"),
    allure.feature("用户生命周期"),
]


def _login(client, user: dict, password: str | None = None) -> dict:
    """用指定密码登录，返回业务响应体（不抛断言，负向用例自己判断）。"""
    return client.login(user["userName"], password or user["password"]).json()


@allure.story("建号登录")
@pytest.mark.smoke
@allure.title("新建账号能用初始密码登录，getInfo 返回本人信息")
def test_created_user_can_login_with_initial_password(client, user_factory):
    user = user_factory()

    body = _login(client, user)
    assert body["code"] == 200 and body["token"]

    info = client.get_info(body["token"]).json()
    assert info["code"] == 200
    assert info["user"]["userName"] == user["userName"]
    assert info["user"]["deptId"] == user["deptId"]
    # 没分配角色，权限集应为空，而不是默认给点什么
    assert info["permissions"] == []


@allure.story("授权")
@allure.title("授权后重新登录权限生效，撤销后权限收回")
def test_role_grant_and_revoke_round_trip(client, db, token, user_factory, role_factory):
    role = role_factory(menu_ids=[ROLE_MENU_USER_LIST])
    user = user_factory()

    # 基线：能登录，但没有用户管理权限
    before = client.get_info(_login(client, user)["token"]).json()
    assert before["permissions"] == []

    resp = client.auth_user_roles(token, user["userId"], [role["roleId"]])
    assert resp.json()["code"] == 200
    rows = db.query_all(
        "select role_id from sys_user_role where user_id = %s", (user["userId"],)
    )
    assert [row["role_id"] for row in rows] == [role["roleId"]]

    # 权限是登录时快照进 LoginUser 的，必须重新登录才会生效
    granted_token = _login(client, user)["token"]
    granted = client.get_info(granted_token).json()
    assert granted["roles"] == [role["roleKey"]]
    assert granted["permissions"] == ["system:user:list"]
    assert client.list_users(granted_token).json()["code"] == 200

    # 撤销：roleIds 传空数组，后端先删关联再按空列表跳过新增
    assert client.auth_user_roles(token, user["userId"], []).json()["code"] == 200
    rows = db.query_all(
        "select role_id from sys_user_role where user_id = %s", (user["userId"],)
    )
    assert rows == []

    revoked_token = _login(client, user)["token"]
    assert client.get_info(revoked_token).json()["permissions"] == []
    denied = client.list_users(revoked_token).json()
    assert denied["code"] == 403
    assert "没有权限" in denied["msg"]


@allure.story("停用与启用")
@allure.title("接口停用后登录被拒，重新启用即可登录")
def test_disable_then_enable_via_api(client, db, token, user_factory):
    user = user_factory()
    assert _login(client, user)["code"] == 200

    assert client.change_user_status(token, user["userId"], "1").json()["code"] == 200
    row = db.query_one("select status from sys_user where user_id = %s", (user["userId"],))
    assert row["status"] == "1"

    blocked = _login(client, user)
    assert blocked["code"] == 500
    assert "封禁" in blocked["msg"]

    assert client.change_user_status(token, user["userId"], "0").json()["code"] == 200
    assert db.query_one(
        "select status from sys_user where user_id = %s", (user["userId"],)
    )["status"] == "0"
    assert _login(client, user)["code"] == 200


@allure.story("停用与启用")
@allure.title("停用用户后，已签发的 token 同时失效（已知问题 F-09）")
@pytest.mark.xfail(
    strict=False,
    reason="若依停用用户不清 token：旧 token 在过期前仍能通过鉴权，和删除是同一个缺口",
)
def test_disabled_user_token_is_rejected(client, token, user_factory):
    user = user_factory()
    user_token = _login(client, user)["token"]

    assert client.change_user_status(token, user["userId"], "1").json()["code"] == 200

    body = client.get_info(user_token).json()
    assert body["code"] == 401


@allure.story("重置密码")
@allure.title("重置密码后旧密码失效、新密码可登录")
def test_reset_password_switches_credential(client, db, token, user_factory):
    user = user_factory()
    old_hash = db.query_one(
        "select password from sys_user where user_id = %s", (user["userId"],)
    )["password"]
    assert _login(client, user)["code"] == 200

    new_password = "Reset@2026"
    assert (
        client.reset_user_password(token, user["userId"], new_password).json()["code"]
        == 200
    )
    new_hash = db.query_one(
        "select password from sys_user where user_id = %s", (user["userId"],)
    )["password"]
    assert new_hash != old_hash
    assert new_hash.startswith("$2a$")

    stale = _login(client, user)
    assert stale["code"] == 500
    assert stale["msg"] == "用户不存在/密码错误"

    assert _login(client, user, new_password)["code"] == 200


@allure.story("删除")
@allure.title("删除用户后登录被拒，但已签发的 token 仍可访问（已知问题 F-09）")
@pytest.mark.xfail(
    strict=False,
    reason="若依删除用户不清 token：旧 token 在过期前仍能通过鉴权，登录入口才会被拦",
)
def test_deleted_user_token_is_rejected(client, token, user_factory):
    user = user_factory()
    user_token = _login(client, user)["token"]

    assert client.delete_user(token, str(user["userId"])).json()["code"] == 200
    assert _login(client, user)["code"] == 500

    # 期望：账号没了，旧会话也应立即失效
    body = client.get_info(user_token).json()
    assert body["code"] == 401


@allure.story("资料修改")
@allure.title("修改昵称后重新登录，getInfo 返回新昵称")
def test_profile_change_visible_after_relogin(client, token, user_factory):
    user = user_factory()
    _login(client, user)  # 先产生一份旧的登录快照

    payload = {k: v for k, v in user.items() if k not in ("userId", "password")}
    payload.update(userId=user["userId"], nickName="改过的昵称")
    assert client.update_user(token, payload).json()["code"] == 200

    info = client.get_info(_login(client, user)["token"]).json()
    assert info["user"]["nickName"] == "改过的昵称"
