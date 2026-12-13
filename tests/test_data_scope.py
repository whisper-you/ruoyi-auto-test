"""数据权限（横向越权）：有菜单权限 ≠ 能看到全部数据。

若依把 data_scope 挂在角色上，由 DataScopeAspect 把过滤条件拼进 SQL。
这里用现场创建的部门、角色和账号，验证自定义部门、本部门及以下、仅本人
三种范围，以及同一个机制在部门列表接口上的表现。
"""
import allure
import pytest

from conftest import ROLE_MENU_DEPT_LIST, ROLE_MENU_USER_LIST

pytestmark = [
    pytest.mark.api,
    pytest.mark.permission,
    allure.epic("若依系统管理"),
    allure.feature("数据权限"),
]


def _login(client, user: dict) -> str:
    body = client.login(user["userName"], user["password"]).json()
    assert body.get("code") == 200 and body.get("token"), f"受限用户登录失败：{body}"
    return body["token"]


def _rows(body: dict) -> list[dict]:
    assert body["code"] == 200, f"查询失败：{body}"
    return body["rows"]


@allure.title("自定义数据权限：只能看到授权部门的用户")
def test_custom_scope_sees_only_granted_dept(
    client, token, dept_factory, role_factory, user_factory
):
    allowed = dept_factory()
    other = dept_factory()
    role = role_factory(
        menu_ids=[ROLE_MENU_USER_LIST],
        data_scope="2",
        dept_ids=[allowed["deptId"]],
    )
    viewer = user_factory(deptId=allowed["deptId"], roleIds=[role["roleId"]])
    hidden = user_factory(deptId=other["deptId"])

    # 对照组：管理员能看到这个账号，证明「看不到」不是因为数据不存在
    admin_rows = _rows(client.list_users(token, userName=hidden["userName"]).json())
    assert [row["userId"] for row in admin_rows] == [hidden["userId"]]

    rows = _rows(client.list_users(_login(client, viewer), pageSize=100).json())
    names = {row["userName"] for row in rows}
    assert viewer["userName"] in names
    assert hidden["userName"] not in names
    assert "admin" not in names
    assert {row["deptId"] for row in rows} == {allowed["deptId"]}


@allure.title("本部门及以下：能看到子部门，看不到兄弟部门")
def test_dept_and_child_scope_sees_child_not_sibling(
    client, dept_factory, role_factory, user_factory
):
    parent = dept_factory()
    child = dept_factory(parent["deptId"])
    sibling = dept_factory()
    role = role_factory(menu_ids=[ROLE_MENU_USER_LIST], data_scope="4")
    viewer = user_factory(deptId=parent["deptId"], roleIds=[role["roleId"]])
    child_user = user_factory(deptId=child["deptId"])
    sibling_user = user_factory(deptId=sibling["deptId"])

    rows = _rows(client.list_users(_login(client, viewer), pageSize=100).json())
    names = {row["userName"] for row in rows}
    assert {viewer["userName"], child_user["userName"]} <= names
    assert sibling_user["userName"] not in names
    assert {row["deptId"] for row in rows} == {parent["deptId"], child["deptId"]}


@allure.title("仅本人：同部门同事也看不到")
def test_self_scope_sees_only_self(client, dept_factory, role_factory, user_factory):
    dept = dept_factory()
    role = role_factory(menu_ids=[ROLE_MENU_USER_LIST], data_scope="5")
    viewer = user_factory(deptId=dept["deptId"], roleIds=[role["roleId"]])
    user_factory(deptId=dept["deptId"])

    rows = _rows(client.list_users(_login(client, viewer), pageSize=100).json())
    assert {row["userName"] for row in rows} == {viewer["userName"]}


@allure.title("部门列表接口同样受数据权限约束")
def test_dept_list_respects_scope(client, dept_factory, role_factory, user_factory):
    allowed = dept_factory()
    other = dept_factory()
    role = role_factory(
        menu_ids=[ROLE_MENU_DEPT_LIST],
        data_scope="2",
        dept_ids=[allowed["deptId"]],
    )
    viewer = user_factory(deptId=allowed["deptId"], roleIds=[role["roleId"]])

    body = client.list_depts(_login(client, viewer)).json()
    assert body["code"] == 200
    dept_ids = {row["deptId"] for row in body["data"]}
    assert allowed["deptId"] in dept_ids
    assert other["deptId"] not in dept_ids
