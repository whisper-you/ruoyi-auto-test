"""登录日志：失败登录落库、日志删除/清空、账号解锁。

登录日志由 AsyncManager 异步写入，按 info_id 轮询等待；解锁接口清的是
Redis 的 pwd_err_cnt:<userName>，是锁定策略（F-02）唯一的即时补救手段。
"""
import time

import allure
import pytest

pytestmark = [
    pytest.mark.api,
    pytest.mark.log,
    # 登录日志和操作日志共用一张「全局清空」的坑，见 test_oper_log.py 同名标记
    pytest.mark.xdist_group("logs"),
    allure.epic("若依系统管理"),
    allure.feature("登录日志"),
]

TIMEOUT = 10


def _wait_log(db, user_name: str, status: str | None = None):
    """轮询等待本次登录产生的日志，按用户名（可选状态）取最新一条。"""
    sql = (
        "select info_id, user_name, status, msg, ipaddr, login_time "
        "from sys_logininfor where user_name = %s"
    )
    args: list = [user_name]
    if status is not None:
        sql += " and status = %s"
        args.append(status)
    sql += " order by info_id desc limit 1"

    deadline = time.time() + TIMEOUT
    while time.time() <= deadline:
        row = db.query_one(sql, tuple(args))
        if row:
            return row
        time.sleep(0.5)
    return None


@allure.story("清空日志")
@allure.title("清空登录日志")
def test_clean_login_logs(client, token, db):
    # 先给前序用例的异步日志一点落库时间，避免删完又被追加
    time.sleep(0.5)
    body = client.clean_login_logs(token).json()
    assert body["code"] == 200
    assert db.query_one("select count(*) as c from sys_logininfor")["c"] == 0


@allure.story("日志查询")
@allure.title("失败登录写入日志并可按用户名查询")
def test_failed_login_writes_log(client, token, db, lockout_user):
    user = lockout_user
    login = client.login(user["userName"], "Wrong@123456").json()
    assert login["code"] == 500

    row = _wait_log(db, user["userName"], status="1")
    assert row, "10 秒内没有等到失败登录日志"
    assert row["ipaddr"]
    assert "密码" in row["msg"]

    body = client.list_login_logs(token, userName=user["userName"]).json()
    assert body["code"] == 200
    assert body["total"] == 1
    item = body["rows"][0]
    assert item["infoId"] == row["info_id"]
    assert item["userName"] == user["userName"]
    assert item["status"] == "1"
    assert "密码" in item["msg"]


@allure.story("日志删除")
@allure.title("按 infoId 删除登录日志")
def test_delete_login_log(client, token, db, lockout_user):
    user = lockout_user
    client.login(user["userName"], "Wrong@123456")
    row = _wait_log(db, user["userName"])
    assert row

    body = client.delete_login_logs(token, str(row["info_id"])).json()
    assert body["code"] == 200
    assert (
        db.query_one(
            "select info_id from sys_logininfor where info_id = %s", (row["info_id"],)
        )
        is None
    )

    listing = client.list_login_logs(token, userName=user["userName"]).json()
    assert listing["total"] == 0


@allure.story("账号解锁")
@allure.title("锁定后调解锁接口可立即登录")
def test_unlock_locked_user(client, token, redis_client, lockout_user, login_as):
    user = lockout_user
    key = f"pwd_err_cnt:{user['userName']}"

    for _ in range(5):
        client.login(user["userName"], "Wrong@123456")
    assert int(redis_client.get(key)) == 5

    locked = client.login(user["userName"], user["password"]).json()
    assert "锁定" in locked["msg"]

    body = client.unlock_login_user(token, user["userName"]).json()
    assert body["code"] == 200
    assert redis_client.exists(key) == 0

    # 解锁后错误密码回到普通失败提示，不再直接报锁定
    again = client.login(user["userName"], "Wrong@123456").json()
    assert "锁定" not in again["msg"]
    login_as(user)


@allure.story("权限")
@allure.title("无监控权限不能查询、删除、清空或解锁")
def test_login_log_endpoints_require_permission(client, restricted_token):
    listing = client.list_login_logs(restricted_token).json()
    assert listing["code"] == 403
    assert "没有权限" in listing["msg"]

    removing = client.delete_login_logs(restricted_token, "1").json()
    assert removing["code"] == 403

    cleaning = client.clean_login_logs(restricted_token).json()
    assert cleaning["code"] == 403

    unlocking = client.unlock_login_user(restricted_token, "admin").json()
    assert unlocking["code"] == 403
