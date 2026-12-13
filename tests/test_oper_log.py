"""操作日志：接口操作是否真的被记入 sys_oper_log。

若依的日志是异步写的（AsyncManager），落库有延迟，所以要轮询等待。
断言按「本次操作」定位：先记 max(oper_id) 水位，再按本次 userName 过滤，
避免历史日志让用例假绿。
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

TIMEOUT = 10


def _watermark(db) -> int:
    row = db.query_one("select coalesce(max(oper_id), 0) as oper_id from sys_oper_log")
    return row["oper_id"]


def _wait_new_user_log(db, watermark: int, user_name: str):
    """等本次新增用户产生的新日志（oper_id 水位 + 请求参数里的 userName 双重定位）。"""
    deadline = time.time() + TIMEOUT
    while time.time() <= deadline:
        row = db.query_one(
            "select oper_id, title, business_type, status, oper_name, oper_param "
            "from sys_oper_log where oper_id > %s and oper_url = %s "
            "order by oper_id desc limit 1",
            (watermark, "/system/user"),
        )
        if row and user_name in (row["oper_param"] or ""):
            return row
        time.sleep(0.5)
    return None


@allure.title("新增用户后操作日志落库（按本次用户定位）")
def test_oper_log_records_user_creation(client, token, db, user_factory):
    start = _watermark(db)
    user = user_factory()

    row = _wait_new_user_log(db, start, user["userName"])

    assert row, "10 秒内没有等到本次新增用户的操作日志"
    assert row["oper_id"] > start
    assert row["title"] == "用户管理"
    assert row["business_type"] == 1  # 1 = 新增
    assert row["status"] == 0  # 0 = 正常
    assert row["oper_name"] == "admin"


@allure.title("操作日志接口能查到本次新增记录")
def test_oper_log_list_api_returns_records(client, token, db, user_factory):
    start = _watermark(db)
    user_factory()

    body = None
    matched = None
    deadline = time.time() + TIMEOUT
    while time.time() <= deadline:
        body = client.list_oper_logs(token, pageNum=1, pageSize=10).json()
        matched = next(
            (
                row
                for row in body.get("rows", [])
                if row["operId"] > start and row["title"] == "用户管理"
            ),
            None,
        )
        if matched:
            break
        time.sleep(0.5)

    assert body["code"] == 200
    assert matched, "10 秒内列表接口没有返回本次操作日志"
    assert matched["operId"] > start
