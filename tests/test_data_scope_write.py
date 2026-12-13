"""数据权限的写操作边界：看不到的数据，也不能按 ID 改、删、重置密码。

读接口只验证「列表里没有」，这里直接拿越权目标的 userId 调用写接口，
验证 checkUserDataScope 在详情、修改、删除、重置密码、改状态五处都生效。
"""
import allure
import pytest

# 用户管理下的按钮权限：查询 / 修改 / 删除 / 重置密码
MENU_QUERY, MENU_EDIT, MENU_REMOVE, MENU_RESET_PWD = 1000, 1002, 1003, 1006

pytestmark = [
    pytest.mark.api,
    pytest.mark.permission,
    allure.epic("若依系统管理"),
    allure.feature("数据权限-写操作"),
]

DENIED = "没有权限访问用户数据"


def _login(client, user: dict) -> str:
    body = client.login(user["userName"], user["password"]).json()
    assert body.get("code") == 200 and body.get("token"), f"受限用户登录失败：{body}"
    return body["token"]


@pytest.fixture
def cross_dept(client, dept_factory, role_factory, user_factory):
    """授权部门 A 的账号，去操作部门 B 的用户。"""
    allowed = dept_factory()
    other = dept_factory()
    role = role_factory(
        menu_ids=[MENU_QUERY, MENU_EDIT, MENU_REMOVE, MENU_RESET_PWD],
        data_scope="2",
        dept_ids=[allowed["deptId"]],
    )
    viewer = user_factory(deptId=allowed["deptId"], roleIds=[role["roleId"]])
    target = user_factory(deptId=other["deptId"])
    return {"token": _login(client, viewer), "viewer": viewer, "target": target}


def _payload_of(user: dict) -> dict:
    return {k: v for k, v in user.items() if k != "userId"}


@allure.title("跨部门按 ID 查询用户详情被拒绝")
def test_cross_dept_get_user_denied(client, token, cross_dept):
    target = cross_dept["target"]
    # 对照组：管理员查得到，证明用户确实存在
    assert client.get_user(token, target["userId"]).json()["code"] == 200

    body = client.get_user(cross_dept["token"], target["userId"]).json()
    assert body["code"] == 500
    assert DENIED in body["msg"]
    assert "data" not in body


@allure.title("跨部门修改用户被拒绝，昵称不变")
def test_cross_dept_update_user_denied(client, db, cross_dept):
    target = cross_dept["target"]
    payload = _payload_of(target)
    payload["userId"] = target["userId"]
    payload["nickName"] = "越权改名"

    body = client.update_user(cross_dept["token"], payload).json()
    assert body["code"] == 500
    assert DENIED in body["msg"]
    row = db.query_one("select nick_name from sys_user where user_id = %s", (target["userId"],))
    assert row["nick_name"] == target["nickName"]


@allure.title("跨部门删除用户被拒绝，del_flag 仍为 0")
def test_cross_dept_delete_user_denied(client, db, cross_dept):
    target = cross_dept["target"]
    body = client.delete_user(cross_dept["token"], str(target["userId"])).json()
    assert body["code"] == 500
    assert DENIED in body["msg"]
    row = db.query_one("select del_flag from sys_user where user_id = %s", (target["userId"],))
    assert row["del_flag"] == "0"


@allure.title("跨部门重置密码被拒绝，密码哈希不变")
def test_cross_dept_reset_password_denied(client, db, cross_dept):
    target = cross_dept["target"]
    before = db.query_one("select password from sys_user where user_id = %s", (target["userId"],))

    body = client.reset_user_password(
        cross_dept["token"], target["userId"], "Hacked@123456"
    ).json()
    assert body["code"] == 500
    assert DENIED in body["msg"]
    after = db.query_one("select password from sys_user where user_id = %s", (target["userId"],))
    assert after["password"] == before["password"]


@allure.title("跨部门修改用户状态被拒绝，status 不变")
def test_cross_dept_change_status_denied(client, db, cross_dept):
    target = cross_dept["target"]
    body = client.change_user_status(cross_dept["token"], target["userId"], "1").json()
    assert body["code"] == 500
    assert DENIED in body["msg"]
    row = db.query_one("select status from sys_user where user_id = %s", (target["userId"],))
    assert row["status"] == "0"
