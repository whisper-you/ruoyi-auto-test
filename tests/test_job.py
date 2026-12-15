"""定时任务：增改查删、必填与 cron 校验、调用目标安全校验、启停、立即执行与调度日志。

新增任务时后端会强制把 status 写成 1（暂停），提交的 0 不生效；暂停中的任务
仍可手动 run，执行结果异步写 sys_job_log（表里只有任务名，没有 job_id）。
"""
import time

import allure
import pytest

from conftest import job_payload

pytestmark = [
    pytest.mark.api,
    pytest.mark.system,
    allure.epic("若依系统管理"),
    allure.feature("定时任务"),
]

TIMEOUT = 10


def _job_row(db, job_id: int):
    return db.query_one(
        "select job_id, job_name, job_group, invoke_target, cron_expression, "
        "misfire_policy, concurrent, status, create_by "
        "from sys_job where job_id = %s",
        (job_id,),
    )


def _wait_job_log(db, job_name: str, after_id: int = 0):
    """轮询等待本次执行产生的调度日志，按 job_log_id 水位过滤历史记录。"""
    deadline = time.time() + TIMEOUT
    while time.time() <= deadline:
        row = db.query_one(
            "select job_log_id, job_name, invoke_target, job_message, status "
            "from sys_job_log where job_name = %s and job_log_id > %s "
            "order by job_log_id desc limit 1",
            (job_name, after_id),
        )
        if row:
            return row
        time.sleep(0.5)
    return None


@allure.story("任务查询")
@allure.title("新增任务落库（后端强制暂停）并可从列表和详情查到")
def test_create_job(client, token, db, job_factory):
    job = job_factory()

    row = _job_row(db, job["jobId"])
    assert row["job_name"] == job["jobName"]
    assert row["job_group"] == "DEFAULT"
    assert row["invoke_target"] == job["invokeTarget"]
    assert row["cron_expression"] == job["cronExpression"]
    # 提交的是 status=0，insertJob 里固定改成暂停
    assert row["status"] == "1"
    assert row["create_by"] == "admin"

    listing = client.list_jobs(token, jobName=job["jobName"]).json()
    assert listing["code"] == 200
    assert listing["total"] == 1
    assert listing["rows"][0]["jobId"] == job["jobId"]

    detail = client.get_job(token, job["jobId"]).json()
    assert detail["code"] == 200
    assert detail["data"]["jobName"] == job["jobName"]
    assert detail["data"]["cronExpression"] == job["cronExpression"]
    assert detail["data"]["nextValidTime"]


@allure.story("入参校验")
@allure.title("缺少调用目标、缺少 cron、名称超长都被拒绝且不落库")
def test_job_required_fields(client, token, db):
    cases = []

    missing_target = job_payload()
    missing_target.pop("invokeTarget")
    # 校验注解没有触发，白名单里对 null 调 StringUtils.split 直接抛底层异常
    cases.append((missing_target, "Cannot load from object array"))

    missing_cron = job_payload()
    missing_cron.pop("cronExpression")
    cases.append((missing_cron, "cronExpression cannot be null"))

    cases.append((job_payload(jobName="超" * 65), "数据处理失败"))

    for payload, message in cases:
        body = client.create_job(token, payload).json()
        assert body["code"] == 500
        assert message in body["msg"]
        if payload.get("jobName"):
            assert (
                db.query_one(
                    "select count(*) as c from sys_job where job_name = %s",
                    (payload["jobName"],),
                )["c"]
                == 0
            )


@allure.story("入参校验")
@allure.title("非法 cron 表达式被拒绝且不落库")
def test_job_invalid_cron(client, token, db):
    payload = job_payload(cronExpression="not-a-cron")
    body = client.create_job(token, payload).json()
    assert body["code"] == 500
    assert "Cron表达式不正确" in body["msg"]
    assert (
        db.query_one(
            "select count(*) as c from sys_job where job_name = %s",
            (payload["jobName"],),
        )["c"]
        == 0
    )


@allure.story("入参校验")
@allure.title("任务名称为空也能新增：@NotBlank 没有生效（F-14）")
def test_job_name_is_not_validated(client, token, db):
    payload = job_payload()
    payload.pop("jobName")

    body = client.create_job(token, payload).json()
    assert body["code"] == 200

    row = db.query_one(
        "select job_id, job_name from sys_job where job_name = '' and invoke_target = %s "
        "order by job_id desc limit 1",
        (payload["invokeTarget"],),
    )
    assert row, "接口返回成功但库里没有 job_name 为空的任务"
    assert row["job_name"] == ""

    # 删除接口同时移除调度器里的任务，不留脏数据
    assert client.delete_jobs(token, str(row["job_id"])).json()["code"] == 200
    assert _job_row(db, row["job_id"]) is None


@allure.story("安全校验")
@allure.title("调用目标不允许 rmi/ldap/http、违规包和白名单外的 bean")
def test_job_invoke_target_security(client, token, db):
    cases = [
        (
            "java.rmi.Naming.lookup('rmi://127.0.0.1')",
            "目标字符串不允许'rmi'调用",
        ),
        ("ldap://127.0.0.1:389", "目标字符串不允许'ldap(s)'调用"),
        ("http://127.0.0.1/run", "目标字符串不允许'http(s)'调用"),
        (
            "org.springframework.context.support.ClassPathXmlApplicationContext('x')",
            "目标字符串存在违规",
        ),
        ("sysUserServiceImpl.selectUserById(1)", "目标字符串不在白名单内"),
    ]

    for invoke_target, message in cases:
        payload = job_payload(invokeTarget=invoke_target)
        body = client.create_job(token, payload).json()
        assert body["code"] == 500
        assert message in body["msg"]
        assert (
            db.query_one(
                "select count(*) as c from sys_job where job_name = %s",
                (payload["jobName"],),
            )["c"]
            == 0
        )


@allure.story("任务修改")
@allure.title("修改任务名称、cron、调用目标与并发策略")
def test_update_job(client, token, db, job_factory):
    job = job_factory()
    changed = {
        **job,
        "jobName": f"{job['jobName']}_改",
        "invokeTarget": "ryTask.ryParams('pytest')",
        "cronExpression": "0 30 2 * * ?",
        "concurrent": "0",
        "remark": "改过的备注",
    }

    body = client.update_job(token, changed).json()
    assert body["code"] == 200

    row = _job_row(db, job["jobId"])
    assert row["job_name"] == changed["jobName"]
    assert row["invoke_target"] == changed["invokeTarget"]
    assert row["cron_expression"] == changed["cronExpression"]
    assert row["concurrent"] == "0"

    detail = client.get_job(token, job["jobId"]).json()["data"]
    assert detail["invokeTarget"] == changed["invokeTarget"]
    assert detail["remark"] == "改过的备注"


@allure.story("任务启停")
@allure.title("changeStatus 在正常与暂停之间切换")
def test_change_job_status(client, token, db, job_factory):
    job = job_factory()
    assert _job_row(db, job["jobId"])["status"] == "1"

    assert client.change_job_status(token, job["jobId"], "0").json()["code"] == 200
    assert _job_row(db, job["jobId"])["status"] == "0"

    assert client.change_job_status(token, job["jobId"], "1").json()["code"] == 200
    assert _job_row(db, job["jobId"])["status"] == "1"


@allure.story("立即执行")
@allure.title("暂停中的任务可以立即执行一次并写入调度日志")
def test_run_job_writes_log(client, token, db, job_factory):
    job = job_factory()
    watermark = db.query_one("select coalesce(max(job_log_id), 0) as m from sys_job_log")["m"]

    body = client.run_job(token, job["jobId"], job["jobGroup"]).json()
    assert body["code"] == 200

    log = _wait_job_log(db, job["jobName"], watermark)
    assert log, "10 秒内没有等到调度日志"
    assert log["status"] == "0"
    assert log["invoke_target"] == job["invokeTarget"]
    assert job["jobName"] in log["job_message"]
    assert "耗时" in log["job_message"]
    # 手动执行不改变任务状态
    assert _job_row(db, job["jobId"])["status"] == "1"


@allure.story("任务删除")
@allure.title("删除任务后调度器里也不存在，再执行返回任务不存在")
def test_delete_job(client, token, db, job_factory):
    job = job_factory()

    body = client.delete_jobs(token, str(job["jobId"])).json()
    assert body["code"] == 200
    assert _job_row(db, job["jobId"]) is None

    again = client.run_job(token, job["jobId"], job["jobGroup"]).json()
    assert again["code"] == 500
    assert "任务不存在或已过期" in again["msg"]


@allure.story("调度日志")
@allure.title("按任务名查询调度日志并删除")
def test_job_log_query_and_delete(client, token, db, job_factory):
    job = job_factory()
    client.run_job(token, job["jobId"], job["jobGroup"])
    log = _wait_job_log(db, job["jobName"])
    assert log, "10 秒内没有等到调度日志"

    listing = client.list_job_logs(token, jobName=job["jobName"]).json()
    assert listing["code"] == 200
    assert listing["total"] == 1
    assert listing["rows"][0]["jobLogId"] == log["job_log_id"]

    removed = client.delete_job_logs(token, str(log["job_log_id"])).json()
    assert removed["code"] == 200
    assert (
        db.query_one(
            "select count(*) as c from sys_job_log where job_log_id = %s",
            (log["job_log_id"],),
        )["c"]
        == 0
    )


@allure.story("权限")
@allure.title("无任务权限不能增改查删、启停或执行")
def test_job_permissions(client, token, restricted_token, db, job_factory):
    job = job_factory()

    cases = [
        ("list", lambda: client.list_jobs(restricted_token)),
        ("get", lambda: client.get_job(restricted_token, job["jobId"])),
        ("add", lambda: client.create_job(restricted_token, job_payload())),
        ("edit", lambda: client.update_job(restricted_token, job)),
        ("remove", lambda: client.delete_jobs(restricted_token, str(job["jobId"]))),
        (
            "changeStatus",
            lambda: client.change_job_status(restricted_token, job["jobId"], "0"),
        ),
        ("run", lambda: client.run_job(restricted_token, job["jobId"])),
        ("jobLog", lambda: client.list_job_logs(restricted_token)),
    ]
    for name, call in cases:
        body = call().json()
        assert body["code"] == 403, f"{name} 应返回 403：{body}"
        assert "没有权限" in body["msg"]

    assert _job_row(db, job["jobId"])["status"] == "1"
