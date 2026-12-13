"""登录认证：换取 token、权限信息、未授权拦截。"""
import uuid

import allure
import pytest

pytestmark = [
    pytest.mark.api,
    pytest.mark.login,
    allure.epic("若依系统管理"),
    allure.feature("登录认证"),
]


@allure.story("登录")
@pytest.mark.smoke
@allure.title("正确账号密码登录成功并返回 token")
def test_login_with_valid_credentials_returns_token(client):
    resp = client.login("admin", "admin123")
    assert resp.status_code == 200
    body = resp.json()
    assert body["code"] == 200
    assert isinstance(body.get("token"), str)
    assert body["token"]


@allure.story("登录")
@allure.title("错误密码被拒绝并提示")
def test_login_with_wrong_password_rejected(client, lockout_user):
    # 用一次性账号而不是 admin：连续错误会计入 pwd_err_cnt，多跑几轮可能锁死 admin
    resp = client.login(lockout_user["userName"], "wrong-password")
    body = resp.json()
    assert body["code"] == 500
    assert "密码" in body["msg"]


@allure.story("登录")
@allure.title("验证码错误被拒绝")
def test_login_with_wrong_captcha_rejected(client):
    uuid, _ = client.solve_captcha()
    resp = client.login("admin", "admin123", code="000000", uuid=uuid)
    body = resp.json()
    assert body["code"] == 500
    assert "验证码" in body["msg"]


@allure.story("权限")
@pytest.mark.smoke
@allure.title("getInfo 返回 admin 的角色与权限")
def test_get_info_returns_admin_profile(client, token):
    resp = client.get_info(token)
    body = resp.json()
    assert body["code"] == 200
    assert body["user"]["userName"] == "admin"
    assert body["roles"] == ["admin"]
    # admin 是超级管理员，权限为通配符
    assert "*:*:*" in body["permissions"]


@allure.story("权限")
@allure.title("不带 token 访问被 401 拦截")
def test_api_without_token_rejected(client):
    resp = client.list_users(None)
    body = resp.json()
    assert body["code"] == 401
    assert "认证失败" in body["msg"]


def _retry_count(redis_client, username: str) -> int:
    value = redis_client.get(f"pwd_err_cnt:{username}")
    return int(str(value).strip('"')) if value is not None else 0


@allure.story("登录安全")
@allure.title("连续 5 次密码错误后账号锁定，正确密码也被拒绝")
def test_account_locked_after_five_wrong_passwords(client, redis_client, lockout_user):
    username = lockout_user["userName"]
    for _ in range(5):
        body = client.login(username, "wrong-password").json()
        assert body["code"] == 500
        # 失败提示统一为「用户不存在/密码错误」：不暴露账号是否存在，也不暴露已错次数
        assert body["msg"] == "用户不存在/密码错误"
    assert _retry_count(redis_client, username) == 5

    # 第 6 次请求才进入锁定分支，此时即使密码正确也拒绝
    body = client.login(username, lockout_user["password"]).json()
    assert body["code"] == 500
    assert "锁定" in body["msg"]
    assert redis_client.ttl(f"pwd_err_cnt:{username}") > 0


@allure.story("登录安全")
@allure.title("登录成功后清空密码错误计数")
def test_successful_login_resets_failure_count(client, redis_client, lockout_user):
    username = lockout_user["userName"]
    for _ in range(3):
        assert client.login(username, "wrong-password").json()["code"] == 500
    assert _retry_count(redis_client, username) == 3

    body = client.login(username, lockout_user["password"]).json()
    assert body["code"] == 200 and body["token"]
    assert _retry_count(redis_client, username) == 0


@allure.story("登录安全")
@allure.title("验证码一次性：同一 uuid 不能重复使用")
def test_captcha_cannot_be_reused(client, lockout_user):
    uuid, code = client.solve_captcha()
    first = client.login(lockout_user["userName"], "wrong-password", code=code, uuid=uuid)
    assert first.json()["code"] == 500

    second = client.login(lockout_user["userName"], lockout_user["password"], code=code, uuid=uuid)
    body = second.json()
    assert body["code"] == 500
    assert "验证码" in body["msg"]


@allure.story("登录安全")
@allure.title("禁用账号登录被拒绝")
def test_disabled_user_cannot_login(client, db, lockout_user):
    db.execute("update sys_user set status = '1' where user_id = %s", (lockout_user["userId"],))

    body = client.login(lockout_user["userName"], lockout_user["password"]).json()
    assert body["code"] == 500
    # 3.9.3 的文案是「用户已封禁」，与文档里的「停用」不同
    assert "封禁" in body["msg"]


@allure.story("登录安全")
@allure.title("已删除账号登录被拒，且与不存在账号返回同一提示")
def test_deleted_user_cannot_login(client, token, lockout_user):
    resp = client.delete_user(token, str(lockout_user["userId"]))
    assert resp.json()["code"] == 200

    deleted = client.login(lockout_user["userName"], lockout_user["password"]).json()
    missing = client.login(f"no_such_{uuid.uuid4().hex[:6]}", "Auto@123456").json()
    assert deleted["code"] == 500
    assert deleted["msg"] == "用户不存在/密码错误"
    # 不暴露账号是否存在或已删除，防账号枚举
    assert missing["msg"] == deleted["msg"]


@allure.story("登录安全")
@allure.title("登出后旧 token 立即失效")
def test_token_invalid_after_logout(client, lockout_user):
    login_body = client.login(lockout_user["userName"], lockout_user["password"]).json()
    assert login_body["code"] == 200 and login_body["token"]
    token = login_body["token"]

    assert client.logout(token).json()["code"] == 200

    body = client.get_info(token).json()
    assert body["code"] == 401
    assert "认证失败" in body["msg"]


@allure.story("登录安全")
@allure.title("伪造 token 被 401 拒绝")
def test_forged_token_rejected(client):
    body = client.get_info("forged.token.value").json()
    assert body["code"] == 401
    assert "认证失败" in body["msg"]
