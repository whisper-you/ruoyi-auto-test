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


def _snapshot(db, user_id: int) -> dict:
    """写操作前后要比对的那几列，任何一列变化都说明越权写穿过了校验。"""
    row = db.query_one(
        "select nick_name, del_flag, password, status from sys_user where user_id = %s",
        (user_id,),
    )
    return dict(row)


@allure.title("跨部门按 ID 查询、修改、删除、重置密码、改状态全部被拒")
def test_cross_dept_writes_denied(client, token, db, cross_dept):
    """五个写接口各自有 checkUserDataScope 调用点，但断言形状相同。

    用一条用例走完五步，比复制五份只剩方法名不同的用例更能说明
    「数据权限对所有写入口一视同仁」，失败时 allure 也能定位到具体步骤。
    """
    target = cross_dept["target"]
    viewer_token = cross_dept["token"]
    user_id = target["userId"]

    payload = _payload_of(target)
    payload["userId"] = user_id
    payload["nickName"] = "越权改名"
    before = _snapshot(db, user_id)

    with allure.step("对照组：管理员查得到该用户"):
        assert client.get_user(token, user_id).json()["code"] == 200

    operations = [
        ("查询详情", lambda: client.get_user(viewer_token, user_id)),
        ("修改用户", lambda: client.update_user(viewer_token, payload)),
        ("删除用户", lambda: client.delete_user(viewer_token, str(user_id))),
        ("重置密码", lambda: client.reset_user_password(viewer_token, user_id, "Hacked@123456")),
        ("修改状态", lambda: client.change_user_status(viewer_token, user_id, "1")),
    ]
    for name, call in operations:
        with allure.step(name):
            body = call().json()
            assert body["code"] == 500
            assert DENIED in body["msg"]
            assert "data" not in body

    assert _snapshot(db, user_id) == before, "越权写操作改动了用户数据"

