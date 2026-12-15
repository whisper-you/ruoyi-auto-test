"""通知公告：增改查删、标题校验、已读标记与已读用户列表。

公告删除是物理删除，服务端会顺带清 sys_notice_read；已读记录按
(user_id, notice_id) 唯一，重复标记走 `insert ignore`，不会报错也不会重复。
"""
import allure
import pytest

from conftest import notice_payload

pytestmark = [
    pytest.mark.api,
    pytest.mark.system,
    # unreadCount 是全站公告的聚合值，并行 worker 增删公告会让它抖动；
    # 造公告的用例（本文件 + test_robustness.py）统一交给一个 worker。
    pytest.mark.xdist_group("notices"),
    allure.epic("若依系统管理"),
    allure.feature("通知公告"),
]


def _notice_row(db, notice_id: int):
    return db.query_one(
        "select notice_id, notice_title, notice_type, notice_content, status, create_by "
        "from sys_notice where notice_id = %s",
        (notice_id,),
    )


def _read_count(db, notice_id: int, user_id: int | None = None) -> int:
    sql = "select count(*) as c from sys_notice_read where notice_id = %s"
    args: tuple = (notice_id,)
    if user_id is not None:
        sql += " and user_id = %s"
        args = (notice_id, user_id)
    return db.query_one(sql, args)["c"]


@allure.story("公告查询")
@allure.title("新增公告落库并可从列表和详情查到")
def test_create_notice(client, token, db, notice_factory):
    notice = notice_factory()

    row = _notice_row(db, notice["noticeId"])
    assert row["notice_title"] == notice["noticeTitle"]
    assert row["notice_type"] == "1"
    assert row["status"] == "0"
    assert row["create_by"] == "admin"

    listing = client.list_notices(token, noticeTitle=notice["noticeTitle"]).json()
    assert listing["code"] == 200
    assert listing["total"] == 1
    assert listing["rows"][0]["noticeId"] == notice["noticeId"]

    detail = client.get_notice(token, notice["noticeId"]).json()
    assert detail["code"] == 200
    assert detail["data"]["noticeTitle"] == notice["noticeTitle"]
    assert detail["data"]["noticeContent"] == notice["noticeContent"]


@allure.story("公告修改")
@allure.title("修改公告标题、类型、内容和状态")
def test_update_notice(client, token, db, notice_factory):
    notice = notice_factory()
    changed = {
        **notice,
        "noticeTitle": f"{notice['noticeTitle']}_改",
        "noticeType": "2",
        "noticeContent": "<p>改过的内容</p>",
        "status": "1",
    }

    body = client.update_notice(token, changed).json()
    assert body["code"] == 200

    row = _notice_row(db, notice["noticeId"])
    assert row["notice_title"] == changed["noticeTitle"]
    assert row["notice_type"] == "2"
    # notice_content 是 longblob，PyMySQL 读出来是 bytes
    content = row["notice_content"]
    if isinstance(content, (bytes, bytearray)):
        content = content.decode()
    assert content == "<p>改过的内容</p>"
    assert row["status"] == "1"


@allure.story("公告删除")
@allure.title("删除公告时同步清理已读记录")
def test_delete_notice_cleans_read_records(
    client, token, db, notice_factory, user_factory, login_as
):
    notice = notice_factory()
    user = user_factory()
    user_token = login_as(user)

    assert client.mark_notice_read(user_token, notice["noticeId"]).json()["code"] == 200
    assert _read_count(db, notice["noticeId"], user["userId"]) == 1

    body = client.delete_notices(token, str(notice["noticeId"])).json()
    assert body["code"] == 200
    assert _notice_row(db, notice["noticeId"]) is None
    assert _read_count(db, notice["noticeId"]) == 0


@allure.story("入参校验")
@allure.title("公告标题为空、超长或含脚本字符都被拒绝")
def test_notice_title_validation(client, token, db):
    cases = [
        (notice_payload(noticeTitle=""), "公告标题不能为空"),
        (notice_payload(noticeTitle="超" * 51), "公告标题不能超过50个字符"),
        (
            notice_payload(noticeTitle='<img src=x onerror=alert(1)>'),
            "公告标题不能包含脚本字符",
        ),
    ]
    for payload, message in cases:
        body = client.create_notice(token, payload).json()
        assert body["code"] == 500
        assert message in body["msg"]
        if payload["noticeTitle"]:
            assert (
                db.query_one(
                    "select count(*) as c from sys_notice where notice_title = %s",
                    (payload["noticeTitle"],),
                )["c"]
                == 0
            )


@allure.story("权限")
@allure.title("无公告权限不能增改删，但详情接口登录即可读")
def test_notice_permissions(client, token, restricted_token, notice_factory):
    notice = notice_factory()

    listing = client.list_notices(restricted_token).json()
    assert listing["code"] == 403
    creating = client.create_notice(restricted_token, notice_payload()).json()
    assert creating["code"] == 403
    editing = client.update_notice(restricted_token, notice).json()
    assert editing["code"] == 403
    removing = client.delete_notices(
        restricted_token, str(notice["noticeId"])
    ).json()
    assert removing["code"] == 403

    # getInfo 没有 @PreAuthorize，任意登录用户都能按 ID 读公告（F-13）
    detail = client.get_notice(restricted_token, notice["noticeId"]).json()
    assert detail["code"] == 200
    assert detail["data"]["noticeTitle"] == notice["noticeTitle"]


@allure.story("已读标记")
@allure.title("listTop 返回未读，markRead 后变为已读")
def test_mark_notice_read(client, db, notice_factory, user_factory, login_as):
    notice = notice_factory()
    user = user_factory()
    user_token = login_as(user)

    before = client.notice_list_top(user_token).json()
    assert before["code"] == 200
    target = next(
        item for item in before["data"] if item["noticeId"] == notice["noticeId"]
    )
    assert target["isRead"] is False
    assert before["unreadCount"] >= 1

    assert client.mark_notice_read(user_token, notice["noticeId"]).json()["code"] == 200

    after = client.notice_list_top(user_token).json()
    target = next(
        item for item in after["data"] if item["noticeId"] == notice["noticeId"]
    )
    assert target["isRead"] is True
    assert after["unreadCount"] == before["unreadCount"] - 1
    assert _read_count(db, notice["noticeId"], user["userId"]) == 1


@allure.story("已读标记")
@allure.title("markReadAll 批量标记多个公告")
def test_mark_all_notices_read(client, db, notice_factory, user_factory, login_as):
    first = notice_factory()
    second = notice_factory()
    user = user_factory()
    user_token = login_as(user)

    ids = f"{first['noticeId']},{second['noticeId']}"
    body = client.mark_notices_read_all(user_token, ids).json()
    assert body["code"] == 200

    top = client.notice_list_top(user_token).json()
    read_ids = {item["noticeId"] for item in top["data"] if item["isRead"]}
    assert {first["noticeId"], second["noticeId"]} <= read_ids

    for notice in (first, second):
        assert _read_count(db, notice["noticeId"], user["userId"]) == 1


@allure.story("已读用户")
@allure.title("已读用户列表返回阅读人和部门")
def test_notice_read_users(client, token, db, notice_factory, user_factory, login_as):
    notice = notice_factory()
    user = user_factory()
    user_token = login_as(user)
    client.mark_notice_read(user_token, notice["noticeId"])

    body = client.notice_read_users(
        token, noticeId=notice["noticeId"], searchValue=user["userName"]
    ).json()
    assert body["code"] == 200
    assert body["total"] == 1
    row = body["rows"][0]
    assert row["userId"] == user["userId"]
    assert row["userName"] == user["userName"]
    assert row["nickName"] == user["nickName"]
    assert row["deptName"] == "若依科技"
    assert row["readTime"]
