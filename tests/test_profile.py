"""个人中心：资料查询/修改、本人改密。

改资料只落四个字段（昵称、邮箱、手机号、性别），账号和部门不跟着变；
改密走旧密码校验，接口会把新哈希写回当前 token 的登录缓存。
"""
import uuid

import allure
import pytest

pytestmark = [
    pytest.mark.api,
    pytest.mark.user,
    allure.epic("若依系统管理"),
    allure.feature("个人中心"),
]


def _profile(db, user_id: int) -> dict:
    return db.query_one(
        "select user_name, nick_name, email, phonenumber, sex, password, "
        "pwd_update_date, dept_id from sys_user where user_id = %s",
        (user_id,),
    )


@allure.story("个人信息")
@allure.title("查询个人信息返回当前登录账号")
def test_profile_returns_login_user(client, user_factory, login_as):
    user = user_factory()
    token = login_as(user)

    body = client.get_profile(token).json()
    assert body["code"] == 200
    profile = body["data"]
    assert profile["userName"] == user["userName"]
    assert profile["nickName"] == user["nickName"]
    assert profile["deptId"] == 100
    # 角色/岗位分组在响应顶层，新账号没有，值为空字符串而不是 null
    assert body["roleGroup"] == ""
    assert body["postGroup"] == ""


@allure.story("个人信息")
@allure.title("修改资料只更新四个字段，账号和部门不变")
def test_update_profile_only_changes_editable_fields(client, db, user_factory, login_as):
    user = user_factory()
    token = login_as(user)
    suffix = uuid.uuid4().hex[:6]
    changed = {
        "nickName": f"改名_{suffix}",
        "email": f"new_{suffix}@example.com",
        "phonenumber": f"139{uuid.uuid4().int % 10**8:08d}",
        "sex": "1",
        # 下面两个字段接口不应接收：账号不可改，部门不随个人资料改
        "userName": f"hacked_{suffix}",
        "deptId": 101,
    }

    body = client.update_profile(token, changed).json()
    assert body["code"] == 200

    profile = client.get_profile(token).json()["data"]
    assert profile["nickName"] == changed["nickName"]
    assert profile["email"] == changed["email"]
    assert profile["phonenumber"] == changed["phonenumber"]
    assert profile["sex"] == changed["sex"]

    row = _profile(db, user["userId"])
    assert row["nick_name"] == changed["nickName"]
    assert row["email"] == changed["email"]
    assert row["phonenumber"] == changed["phonenumber"]
    assert row["sex"] == changed["sex"]
    assert row["user_name"] == user["userName"]
    assert row["dept_id"] == 100


@allure.story("个人信息")
@allure.title("邮箱或手机号与他人重复时拒绝修改")
def test_update_profile_rejects_duplicate_contact(client, db, user_factory, login_as):
    user = user_factory()
    other = user_factory()
    token = login_as(user)

    email_resp = client.update_profile(
        token,
        {
            "nickName": user["nickName"],
            "email": other["email"],
            "phonenumber": user["phonenumber"],
            "sex": user["sex"],
        },
    ).json()
    assert email_resp["code"] == 500
    assert "邮箱账号已存在" in email_resp["msg"]

    phone_resp = client.update_profile(
        token,
        {
            "nickName": user["nickName"],
            "email": user["email"],
            "phonenumber": other["phonenumber"],
            "sex": user["sex"],
        },
    ).json()
    assert phone_resp["code"] == 500
    assert "手机号码已存在" in phone_resp["msg"]

    row = _profile(db, user["userId"])
    assert row["email"] == user["email"]
    assert row["phonenumber"] == user["phonenumber"]
    assert row["nick_name"] == user["nickName"]


@allure.story("修改密码")
@allure.title("旧密码错误或新旧密码相同都被拒绝")
def test_update_password_rejects_wrong_or_same(client, db, user_factory, login_as):
    user = user_factory()
    token = login_as(user)
    before = _profile(db, user["userId"])["password"]

    wrong = client.update_my_password(token, "WrongOld@123", "NewAuto@123456").json()
    assert wrong["code"] == 500
    assert "旧密码错误" in wrong["msg"]

    same = client.update_my_password(
        token, user["password"], user["password"]
    ).json()
    assert same["code"] == 500
    assert "新密码不能与旧密码相同" in same["msg"]

    assert _profile(db, user["userId"])["password"] == before


@allure.story("修改密码")
@allure.title("改密成功后旧密码失效、新密码可登录")
def test_update_password_success(client, db, user_factory, login_as):
    user = user_factory()
    new_password = "NewAuto@123456"
    token = login_as(user)
    before = _profile(db, user["userId"])

    # 接口新账号没有 pwd_update_date，按初始密码提醒修改
    assert client.get_info(token).json()["isDefaultModifyPwd"] is True

    body = client.update_my_password(
        token, user["password"], new_password
    ).json()
    assert body["code"] == 200

    after = _profile(db, user["userId"])
    assert after["password"] != before["password"]
    assert after["password"].startswith("$2a$")
    assert after["pwd_update_date"] is not None
    # 当前 token 的缓存同步更新，不用重新登录就能看到状态变化
    assert client.get_info(token).json()["isDefaultModifyPwd"] is False

    old_login = client.login(user["userName"], user["password"]).json()
    assert old_login["code"] == 500
    assert "密码" in old_login["msg"]

    login_as(user, new_password)


@allure.story("修改密码")
@pytest.mark.xfail(
    strict=False,
    reason="改密不撤销其他会话：旧 token 仍然可用（F-11）",
)
@allure.title("改密后其他已登录会话应失效")
def test_update_password_revokes_other_sessions(client, user_factory, login_as):
    user = user_factory()
    token_a = login_as(user)
    token_b = login_as(user)

    assert (
        client.update_my_password(token_a, user["password"], "NewAuto@123456").json()[
            "code"
        ]
        == 200
    )

    assert client.get_info(token_b).json()["code"] == 401
