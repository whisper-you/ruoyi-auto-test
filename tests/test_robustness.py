"""健壮性与并发：畸形请求、重复提交、并发写。

这些用例不追求业务功能，而是回答「服务端遇到不按约定来的请求会怎样」：
错误是否被统一处理、并发下唯一性/最后写入是否符合预期。
"""
import threading
import uuid

import allure
import pytest

from client.ruoyi_client import RuoYiClient
from conftest import user_payload

pytestmark = [
    pytest.mark.api,
    pytest.mark.robustness,
    # 会造/删公告，和 test_notice.py 抢同一个全局 unreadCount，放到同一 worker
    pytest.mark.xdist_group("notices"),
    allure.epic("若依系统管理"),
    allure.feature("健壮性与并发"),
]


def _thread_client(base_url: str) -> RuoYiClient:
    """requests.Session 不保证线程安全，并发用例每个线程用自己的客户端。"""
    return RuoYiClient(base_url, lambda _: "")


def _purge_notices(db, title: str) -> None:
    db.execute(
        "delete from sys_notice_read where notice_id in "
        "(select notice_id from sys_notice where notice_title = %s)",
        (title,),
    )
    db.execute("delete from sys_notice where notice_title = %s", (title,))


def _purge_users(db, user_name: str) -> None:
    for row in db.query_all(
        "select user_id from sys_user where user_name = %s", (user_name,)
    ):
        db.execute("delete from sys_user_role where user_id = %s", (row["user_id"],))
        db.execute("delete from sys_user_post where user_id = %s", (row["user_id"],))
    db.execute("delete from sys_user where user_name = %s", (user_name,))


@allure.story("畸形请求")
@allure.title("非法 JSON 请求体返回统一错误体")
def test_malformed_json_body(client, token):
    resp = client.post_raw(
        token, "/system/notice", '{"noticeTitle": ', "application/json"
    )
    body = resp.json()
    assert body["code"] == 500
    assert "JSON parse error" in body["msg"]


@allure.story("畸形请求")
@allure.title("错误的 Content-Type 返回统一错误体")
def test_unsupported_content_type(client, token):
    resp = client.post_raw(
        token, "/system/notice", '{"noticeTitle": "x"}', "text/plain"
    )
    body = resp.json()
    assert body["code"] == 500
    assert "is not supported" in body["msg"]


@allure.story("畸形请求")
@allure.title("分页参数不是数字时按默认分页返回")
def test_non_numeric_pagination(client, token):
    body = client.list_users(token, pageNum="abc", pageSize="xyz").json()
    baseline = client.list_users(token).json()
    assert body["code"] == 200
    assert body["total"] == baseline["total"]
    assert body["rows"], "非数字参数不应把结果变成空列表"


@allure.story("畸形请求")
@allure.title("未知字段被忽略，不影响正常落库")
def test_unknown_field_is_ignored(client, token, notice_factory):
    notice = notice_factory(unexpectedField="ignored", anotherOne=123)
    listing = client.list_notices(
        token, noticeTitle=notice["noticeTitle"]
    ).json()
    assert listing["total"] == 1
    assert listing["rows"][0]["noticeTitle"] == notice["noticeTitle"]


@allure.story("重复提交")
@allure.title("相同请求连续提交两次都成功，重复提交防护未生效")
def test_repeat_submit_is_not_blocked(client, token, db):
    title = f"自动化重复_{uuid.uuid4().hex[:6]}"
    payload = {
        "noticeTitle": title,
        "noticeType": "1",
        "noticeContent": "<p>repeat submit</p>",
        "status": "0",
    }
    try:
        first = client.create_notice(token, payload).json()
        second = client.create_notice(token, payload).json()
        # @RepeatSubmit 注解存在，但 3.9.3 没有任何接口使用它（F-20）
        assert first["code"] == 200 and second["code"] == 200
        count = db.query_one(
            "select count(*) as c from sys_notice where notice_title = %s", (title,)
        )["c"]
        assert count == 2
    finally:
        _purge_notices(db, title)


@allure.story("并发写")
@allure.title("两个请求同时修改同一用户，后写入者生效且都返回成功")
def test_concurrent_user_update(client, token, db, user_factory):
    user = user_factory()
    results = []
    barrier = threading.Barrier(2)

    def worker(nick: str) -> None:
        worker_client = _thread_client(client.base_url)
        try:
            barrier.wait(timeout=5)
            body = worker_client.update_user(
                token, {**user, "nickName": nick}
            ).json()
            results.append(body["code"])
        finally:
            worker_client.close()

    threads = [
        threading.Thread(target=worker, args=(f"并发昵称{i}",)) for i in range(2)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=15)

    assert results == [200, 200]
    nick = db.query_one(
        "select nick_name from sys_user where user_id = %s", (user["userId"],)
    )["nick_name"]
    assert nick in {"并发昵称0", "并发昵称1"}


@pytest.mark.xfail(
    strict=False,
    reason="账号唯一性只在应用层检查，并发新增同名账号不会互相拦截（F-22）",
)
@allure.story("并发写")
@allure.title("并发新增同名账号应只成功一个")
def test_concurrent_duplicate_username(client, token, db):
    base = user_payload()
    base["phonenumber"] = ""
    results = []
    barrier = threading.Barrier(4)

    def worker() -> None:
        worker_client = _thread_client(client.base_url)
        suffix = uuid.uuid4().hex[:6]
        payload = {
            **base,
            "phonenumber": f"137{uuid.uuid4().int % 10**8:08d}",
            "email": f"race_{suffix}@example.com",
        }
        try:
            barrier.wait(timeout=5)
            body = worker_client.create_user(token, payload).json()
            results.append(body["code"])
        except Exception as exc:  # noqa: BLE001 - 线程里的异常带回主线程断言
            results.append(str(exc))
        finally:
            worker_client.close()

    threads = [threading.Thread(target=worker) for _ in range(4)]
    try:
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=15)

        rows = db.query_all(
            "select user_id from sys_user where user_name = %s",
            (base["userName"],),
        )
        # 现状：4 个请求都能通过「用户名已存在」检查，库里留下多条同名账号
        assert len(rows) == 1, f"并发新增同名账号产生了 {len(rows)} 条记录，返回码 {results}"
    finally:
        _purge_users(db, base["userName"])
