"""角色授权用户：授权回显、已分配/未分配列表、批量授权与取消、角色停用。

角色与用户的绑定有两条入口：用户页的「分配角色」（PUT /system/user/authRole）
和角色页的「分配用户」（/system/role/authUser/*）。这里补后者，以及停用角色
对登录权限的影响（权限按登录时快照，所以每次改完都重新登录）。
"""
import allure
import pytest

from conftest import ROLE_MENU_USER_LIST

pytestmark = [
    pytest.mark.api,
    pytest.mark.system,
    allure.epic("若依系统管理"),
    allure.feature("角色授权用户"),
]


def _find_node(nodes: list[dict], node_id: int) -> dict | None:
    for node in nodes:
        if node["id"] == node_id:
            return node
        found = _find_node(node.get("children") or [], node_id)
        if found:
            return found
    return None


def _link_count(db, role_id: int, user_id: int | None = None) -> int:
    sql = "select count(*) as c from sys_user_role where role_id = %s"
    args: tuple = (role_id,)
    if user_id is not None:
        sql += " and user_id = %s"
        args = (role_id, user_id)
    return db.query_one(sql, args)["c"]


@allure.story("授权回显")
@allure.title("用户授权页返回全部角色并标记已分配")
def test_user_auth_roles_echo_flag(client, token, db, user_factory, role_factory):
    user = user_factory()
    role = role_factory()

    assert (
        client.auth_user_roles(token, user["userId"], [role["roleId"]]).json()["code"]
        == 200
    )

    body = client.get_user_auth_roles(token, user["userId"]).json()
    assert body["code"] == 200
    assert body["user"]["userName"] == user["userName"]
    assigned = [item for item in body["roles"] if item["roleId"] == role["roleId"]]
    assert len(assigned) == 1
    assert assigned[0]["flag"] is True
    assert any(item["flag"] is False for item in body["roles"]), "未分配角色应标 false"
    assert _link_count(db, role["roleId"], user["userId"]) == 1


@allure.story("分配用户")
@allure.title("未分配列表可授权，授权后进入已分配列表，取消后移出")
def test_allocated_and_unallocated_lists(client, token, db, user_factory, role_factory):
    role = role_factory()
    user = user_factory()

    unallocated = client.role_unallocated_users(
        token, roleId=role["roleId"], userName=user["userName"]
    ).json()
    assert unallocated["total"] == 1
    assert unallocated["rows"][0]["userName"] == user["userName"]

    assert (
        client.assign_role_users(token, role["roleId"], [user["userId"]]).json()["code"]
        == 200
    )
    assert _link_count(db, role["roleId"], user["userId"]) == 1

    allocated = client.role_allocated_users(
        token, roleId=role["roleId"], userName=user["userName"]
    ).json()
    assert allocated["total"] == 1
    assert allocated["rows"][0]["userName"] == user["userName"]
    assert (
        client.role_unallocated_users(
            token, roleId=role["roleId"], userName=user["userName"]
        ).json()["total"]
        == 0
    )

    assert (
        client.cancel_role_user(token, user["userId"], role["roleId"]).json()["code"]
        == 200
    )
    assert _link_count(db, role["roleId"], user["userId"]) == 0
    assert (
        client.role_allocated_users(
            token, roleId=role["roleId"], userName=user["userName"]
        ).json()["total"]
        == 0
    )


@allure.story("分配用户")
@allure.title("批量授权与批量取消按 userIds 生效")
def test_batch_assign_and_cancel(client, token, db, user_factory, role_factory):
    role = role_factory()
    first = user_factory()
    second = user_factory()

    body = client.assign_role_users(
        token, role["roleId"], [first["userId"], second["userId"]]
    ).json()
    assert body["code"] == 200
    assert _link_count(db, role["roleId"]) == 2

    body = client.cancel_role_users(
        token, role["roleId"], [first["userId"], second["userId"]]
    ).json()
    assert body["code"] == 200
    assert _link_count(db, role["roleId"]) == 0


@allure.story("数据权限")
@allure.title("角色部门树回显数据权限范围")
def test_role_dept_tree_echo(client, token, dept_factory, role_factory):
    dept = dept_factory()
    role = role_factory(menu_ids=[], data_scope="2", dept_ids=[dept["deptId"]])

    body = client.role_dept_tree(token, role["roleId"]).json()
    assert body["code"] == 200
    assert dept["deptId"] in body["checkedKeys"]

    node = _find_node(body["depts"], dept["deptId"])
    assert node is not None
    assert node["label"] == dept["deptName"]


@allure.story("状态")
@allure.title("停用角色后重新登录权限为空，启用后恢复")
def test_disabled_role_revokes_permissions_after_relogin(
    client, token, db, user_factory, role_factory, login_as
):
    role = role_factory(menu_ids=[ROLE_MENU_USER_LIST])
    user = user_factory()
    assert (
        client.auth_user_roles(token, user["userId"], [role["roleId"]]).json()["code"]
        == 200
    )

    first_token = login_as(user)
    assert client.get_info(first_token).json()["permissions"] == ["system:user:list"]

    assert client.change_role_status(token, role["roleId"], "1").json()["code"] == 200
    assert (
        db.query_one(
            "select status from sys_role where role_id = %s", (role["roleId"],)
        )["status"]
        == "1"
    )
    disabled_token = login_as(user)
    assert client.get_info(disabled_token).json()["permissions"] == []

    assert client.change_role_status(token, role["roleId"], "0").json()["code"] == 200
    restored_token = login_as(user)
    assert client.get_info(restored_token).json()["permissions"] == [
        "system:user:list"
    ]
