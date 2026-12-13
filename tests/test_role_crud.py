"""角色管理：建角色带菜单、改菜单集、唯一约束、删除保护与在线权限刷新。

角色删除有「已分配用户不能删」的保护；角色改菜单会触发
`refreshPermissionByRoleId`，在线用户的权限缓存当场刷新——这一点和
用户级授权（`/system/user/authRole`，必须重新登录）正好相反，一起测出来。
"""
import uuid

import allure
import pytest

from conftest import ROLE_MENU_DEPT_LIST, ROLE_MENU_USER_LIST

pytestmark = [
    pytest.mark.api,
    pytest.mark.system,
    allure.epic("若依系统管理"),
    allure.feature("角色管理"),
]


def _role_payload(**overrides) -> dict:
    suffix = uuid.uuid4().hex[:6]
    payload = {
        "roleName": f"测试角色_{suffix}",
        "roleKey": f"auto_{suffix}",
        "roleSort": 99,
        "status": "0",
        "dataScope": "1",
        "menuIds": [],
        "remark": "pytest 自动创建",
    }
    payload.update(overrides)
    return payload


def _login_token(client, user: dict) -> str:
    body = client.login(user["userName"], user["password"]).json()
    assert body.get("code") == 200 and body.get("token"), f"登录失败：{body}"
    return body["token"]


def _menu_ids(db, role_id: int) -> set[int]:
    rows = db.query_all("select menu_id from sys_role_menu where role_id = %s", (role_id,))
    return {row["menu_id"] for row in rows}


def _role_count(db, role_key: str) -> int:
    return db.query_one(
        "select count(*) as c from sys_role where role_key = %s", (role_key,)
    )["c"]


@allure.story("新增")
@allure.title("创建角色时菜单关联一并落库")
def test_create_role_persists_menu_links(db, role_factory):
    role = role_factory(menu_ids=[ROLE_MENU_USER_LIST, ROLE_MENU_DEPT_LIST])
    assert _menu_ids(db, role["roleId"]) == {ROLE_MENU_USER_LIST, ROLE_MENU_DEPT_LIST}


@allure.story("修改")
@allure.title("修改角色时菜单集整体替换，而不是追加")
def test_update_role_replaces_menu_set(client, token, db, role_factory):
    role = role_factory(menu_ids=[ROLE_MENU_USER_LIST])
    payload = {k: v for k, v in role.items() if k != "roleId"}
    payload.update(roleId=role["roleId"], menuIds=[ROLE_MENU_DEPT_LIST], roleName="改名后的角色")

    assert client.update_role(token, payload).json()["code"] == 200

    assert _menu_ids(db, role["roleId"]) == {ROLE_MENU_DEPT_LIST}
    row = db.query_one("select role_name from sys_role where role_id = %s", (role["roleId"],))
    assert row["role_name"] == "改名后的角色"


@allure.story("新增")
@allure.title("角色权限标识重复被拒绝")
def test_duplicate_role_key_rejected(client, token, db, role_factory):
    role = role_factory()

    body = client.create_role(
        token, _role_payload(roleKey=role["roleKey"])
    ).json()
    assert body["code"] == 500
    assert "角色权限已存在" in body["msg"]
    assert _role_count(db, role["roleKey"]) == 1


@allure.story("删除")
@allure.title("已分配用户的角色不能删除")
def test_delete_role_in_use_rejected(client, token, db, role_factory, user_factory):
    role = role_factory()
    user_factory(roleIds=[role["roleId"]])

    body = client.delete_role(token, str(role["roleId"])).json()
    assert body["code"] == 500
    assert "已分配,不能删除" in body["msg"]
    assert db.query_one(
        "select count(*) as c from sys_role where role_id = %s", (role["roleId"],)
    )["c"] == 1


@allure.story("删除")
@allure.title("删除空角色是逻辑删除，菜单关联同时清理")
def test_delete_unassigned_role_cleans_menu_links(client, token, db, role_factory):
    role = role_factory(menu_ids=[ROLE_MENU_USER_LIST])

    assert client.delete_role(token, str(role["roleId"])).json()["code"] == 200

    # 与用户一致：角色也是逻辑删除，行还在但 del_flag='2'，列表接口不再返回
    row = db.query_one("select del_flag from sys_role where role_id = %s", (role["roleId"],))
    assert row["del_flag"] == "2"
    assert _menu_ids(db, role["roleId"]) == set()
    listed = client.list_roles(token, roleKey=role["roleKey"]).json()
    assert listed["total"] == 0


@allure.story("权限刷新")
@allure.title("修改角色菜单后，在线用户权限即时刷新（无需重新登录）")
def test_role_menu_change_refreshes_online_user(client, token, db, role_factory, user_factory):
    role = role_factory(menu_ids=[ROLE_MENU_USER_LIST])
    user = user_factory(roleIds=[role["roleId"]])
    user_token = _login_token(client, user)
    assert client.get_info(user_token).json()["permissions"] == ["system:user:list"]

    payload = {k: v for k, v in role.items() if k != "roleId"}
    payload.update(roleId=role["roleId"], menuIds=[ROLE_MENU_DEPT_LIST])
    assert client.update_role(token, payload).json()["code"] == 200

    # 同一个 token 不重新登录，权限已由 refreshPermissionByRoleId 刷新
    assert client.get_info(user_token).json()["permissions"] == ["system:dept:list"]
    assert client.list_users(user_token).json()["code"] == 403
    assert _menu_ids(db, role["roleId"]) == {ROLE_MENU_DEPT_LIST}
