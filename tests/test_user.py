"""用户管理：列表、新增、修改、删除，以及数据库落库断言。"""
import allure
import pytest

pytestmark = [
    pytest.mark.api,
    pytest.mark.user,
    allure.epic("若依系统管理"),
    allure.feature("用户管理"),
]


def _payload_of(user: dict) -> dict:
    """user_factory 的返回值去掉 userId，还原成新增接口的请求体。"""
    return {k: v for k, v in user.items() if k != "userId"}


@allure.story("查询")
@pytest.mark.smoke
@allure.title("用户列表包含 admin 且分页正常")
def test_user_list_contains_admin(client, token):
    resp = client.list_users(token, pageNum=1, pageSize=10)
    body = resp.json()
    assert body["code"] == 200
    assert body["total"] >= 1
    user_names = [row["userName"] for row in body["rows"]]
    assert "admin" in user_names


@allure.story("查询")
@allure.title("按 ID 查询用户详情")
def test_get_user_detail(client, token, user_factory):
    user = user_factory()
    resp = client.get_user(token, user["userId"])
    body = resp.json()
    assert body["code"] == 200
    assert body["data"]["userName"] == user["userName"]
    assert body["data"]["nickName"] == user["nickName"]


@allure.story("新增")
@allure.title("新增用户成功并落库（密码 BCrypt 加密）")
def test_create_user_persists_to_database(client, token, db, user_factory):
    user = user_factory()
    row = db.query_one(
        "select user_name, nick_name, password, del_flag, status from sys_user where user_id = %s",
        (user["userId"],),
    )
    assert row["user_name"] == user["userName"]
    assert row["nick_name"] == user["nickName"]
    assert row["del_flag"] == "0"
    assert row["status"] == "0"
    # 库里必须是 BCrypt 哈希，不能是明文
    assert row["password"].startswith("$2a$")


@allure.story("新增")
@allure.title("重复账号被拒绝，库里只有一条")
def test_create_duplicate_username_rejected(client, token, db, user_factory):
    user = user_factory()
    resp = client.create_user(token, _payload_of(user))
    body = resp.json()
    assert body["code"] == 500
    assert "已存在" in body["msg"]
    row = db.query_one(
        "select count(*) as c from sys_user where user_name = %s and del_flag = '0'",
        (user["userName"],),
    )
    assert row["c"] == 1


@allure.story("新增")
@allure.title("缺少必填字段被后端校验拦截")
def test_create_user_without_required_fields_rejected(client, token):
    resp = client.create_user(token, {"userName": "", "nickName": ""})
    body = resp.json()
    assert body["code"] == 500
    assert "不能为空" in body["msg"]


@allure.story("修改")
@allure.title("修改昵称后数据库同步更新")
def test_update_user_nickname(client, token, db, user_factory):
    user = user_factory()
    payload = _payload_of(user)
    payload["userId"] = user["userId"]
    payload["nickName"] = "改名后的昵称"
    resp = client.update_user(token, payload)
    assert resp.json()["code"] == 200
    row = db.query_one("select nick_name from sys_user where user_id = %s", (user["userId"],))
    assert row["nick_name"] == "改名后的昵称"


@allure.story("删除")
@allure.title("删除用户是逻辑删除：del_flag 置 2")
def test_delete_user_marks_del_flag(client, token, db, user_factory):
    user = user_factory()
    resp = client.delete_user(token, str(user["userId"]))
    assert resp.json()["code"] == 200
    row = db.query_one("select del_flag from sys_user where user_id = %s", (user["userId"],))
    assert row["del_flag"] == "2"
