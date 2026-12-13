"""权限边界：认证通过 ≠ 有权操作。

用现场创建的无权限角色验证接口层的 403 拦截，而不是复用种子里的
「普通角色」——默认数据给它的菜单权限过多，测不出边界。
"""
import uuid

import allure
import pytest

pytestmark = [
    pytest.mark.api,
    pytest.mark.permission,
    allure.epic("若依系统管理"),
    allure.feature("权限边界"),
]


@allure.title("无权限角色访问用户列表被 403 拦截")
def test_restricted_user_cannot_list_users(client, restricted_token):
    resp = client.list_users(restricted_token)
    body = resp.json()
    assert body["code"] == 403
    assert "没有权限" in body["msg"]


@allure.title("无权限角色能登录，但 getInfo 权限集为空")
def test_restricted_user_get_info_has_no_permissions(client, restricted_token, restricted_role):
    resp = client.get_info(restricted_token)
    body = resp.json()
    assert body["code"] == 200
    assert body["user"]["userName"]
    assert body["roles"] == [restricted_role["roleKey"]]
    assert body["permissions"] == []


@allure.title("无权限角色新增用户被 403，库里不产生数据")
def test_restricted_user_cannot_create_user(client, restricted_token, db):
    user_name = f"auto_forbidden_{uuid.uuid4().hex[:6]}"
    resp = client.create_user(
        restricted_token,
        {"userName": user_name, "nickName": "越权创建", "password": "Auto@123456"},
    )
    body = resp.json()
    assert body["code"] == 403
    assert "没有权限" in body["msg"]

    row = db.query_one("select count(*) as c from sys_user where user_name = %s", (user_name,))
    assert row["c"] == 0


@allure.title("只挂查看权限的角色能查询用户列表")
def test_list_only_role_can_list_users(client, list_only_token):
    resp = client.list_users(list_only_token)
    body = resp.json()
    assert body["code"] == 200
    assert "admin" in [row["userName"] for row in body["rows"]]

    info = client.get_info(list_only_token).json()
    assert info["permissions"] == ["system:user:list"]


@allure.title("只挂查看权限的角色新增用户被 403，且不落库")
def test_list_only_role_cannot_create_user(client, list_only_token, db):
    user_name = f"auto_denied_{uuid.uuid4().hex[:6]}"
    body = client.create_user(
        list_only_token,
        {"userName": user_name, "nickName": "越权新增", "password": "Auto@123456"},
    ).json()
    assert body["code"] == 403
    assert "没有权限" in body["msg"]

    row = db.query_one("select count(*) as c from sys_user where user_name = %s", (user_name,))
    assert row["c"] == 0
