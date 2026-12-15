"""操作日志：接口操作是否真的被记入 sys_oper_log。

若依的日志是异步写的（AsyncManager），落库有延迟，所以要轮询等待。
断言按「本次操作」定位：先记 max(oper_id) 水位，再按本次 userName 过滤，
避免历史日志让用例假绿。
"""
import time
from io import BytesIO

import allure
import pytest
from openpyxl import load_workbook

pytestmark = [
    pytest.mark.api,
    pytest.mark.log,
    # 清空/删除日志是全局操作，并行跑时会删掉别的用例正在等的记录，
    # 所以本文件整体交给同一个 xdist worker（配合 pytest.ini 的 --dist loadgroup）。
    pytest.mark.xdist_group("logs"),
    # 若依导出的 xlsx 不带默认样式，openpyxl 会告警，读文件不影响断言
    pytest.mark.filterwarnings("ignore:Workbook contains no default style:UserWarning"),
    allure.epic("若依系统管理"),
    allure.feature("操作日志"),
]

TIMEOUT = 10
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _watermark(db) -> int:
    row = db.query_one("select coalesce(max(oper_id), 0) as oper_id from sys_oper_log")
    return row["oper_id"]


def _wait_new_user_log(db, watermark: int, user_name: str):
    """等本次新增用户产生的新日志（oper_id 水位 + 请求参数里的 userName 双重定位）。

    userName 必须放进 SQL：别的用例（甚至并行 worker）也在 POST /system/user，
    只查最新一条会拿到别人那条，参数里当然找不到本次账号。
    """
    deadline = time.time() + TIMEOUT
    while time.time() <= deadline:
        row = db.query_one(
            "select oper_id, title, business_type, status, oper_name, oper_param "
            "from sys_oper_log where oper_id > %s and oper_url = %s and oper_param like %s "
            "order by oper_id desc limit 1",
            (watermark, "/system/user", f"%{user_name}%"),
        )
        if row:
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


@allure.story("导出")
@allure.title("导出操作日志包含指定的系统模块")
def test_export_oper_logs(client, token, db, user_factory):
    start = _watermark(db)
    user = user_factory()
    assert _wait_new_user_log(db, start, user["userName"]), "10 秒内没有等到本次操作日志"

    resp = client.export_oper_logs(token, title="用户管理", operName="admin")
    assert resp.status_code == 200
    assert resp.headers["Content-Type"].startswith(XLSX)

    ws = load_workbook(BytesIO(resp.content)).active
    headers = [cell.value for cell in ws[1]]
    assert "操作模块" in headers
    rows = list(ws.iter_rows(min_row=2, values_only=True))
    assert rows, "导出结果为空"
    index = headers.index("操作模块")
    assert all(row[index] == "用户管理" for row in rows)


@allure.story("删除")
@allure.title("按 operId 删除单条操作日志")
def test_delete_oper_log(client, token, db, user_factory):
    start = _watermark(db)
    user = user_factory()
    row = _wait_new_user_log(db, start, user["userName"])
    assert row, "10 秒内没有等到本次操作日志"

    body = client.delete_oper_logs(token, str(row["oper_id"])).json()
    assert body["code"] == 200
    assert (
        db.query_one(
            "select count(*) as c from sys_oper_log where oper_id = %s",
            (row["oper_id"],),
        )["c"]
        == 0
    )


@allure.story("清空")
@allure.title("清空操作日志")
def test_clean_oper_logs(client, token, db):
    # 先给前序异步日志一点落库时间，清空后它们不会再以旧 ID 出现
    max_before = db.query_one(
        "select coalesce(max(oper_id), 0) as m from sys_oper_log"
    )["m"]
    time.sleep(0.5)

    body = client.clean_oper_logs(token).json()
    assert body["code"] == 200
    assert (
        db.query_one(
            "select count(*) as c from sys_oper_log where oper_id <= %s",
            (max_before,),
        )["c"]
        == 0
    )
