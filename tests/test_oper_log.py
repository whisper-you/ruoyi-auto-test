"""操作日志：接口操作是否真的被记入 sys_oper_log。

若依的日志是异步写的（AsyncManager），落库有延迟，所以要轮询等待。
"""
import time

import allure
import pytest

pytestmark = [
    pytest.mark.api,
    pytest.mark.log,
    allure.epic("若依系统管理"),
    allure.feature("操作日志"),
]


@allure.title("新增用户后操作日志落库")
def test_oper_log_records_user_creation(client, token, db, user_factory):
    user_factory()

    row = None
    deadline = time.time() + 10
    while time.time() <= deadline:
        row = db.query_one(
            "select title, business_type, status, oper_name, oper_url "
            "from sys_oper_log where oper_url = %s order by oper_id desc limit 1",
            ("/system/user",),
        )
        if row:
            break
        time.sleep(0.5)

    assert row, "10 秒内没有等到操作日志"
    assert row["title"] == "用户管理"
    assert row["business_type"] == 1  # 1 = 新增
    assert row["status"] == 0  # 0 = 正常
    assert row["oper_name"] == "admin"


@allure.title("操作日志接口能查到刚才的记录")
def test_oper_log_list_api_returns_records(client, token, user_factory):
    user_factory()

    body = None
    deadline = time.time() + 10
    while time.time() <= deadline:
        resp = client.list_oper_logs(token, pageNum=1, pageSize=10)
        body = resp.json()
        if body.get("total", 0) > 0:
            break
        time.sleep(0.5)

    assert body["code"] == 200
    assert body["total"] >= 1
    assert "用户管理" in [row["title"] for row in body["rows"]]
