"""入参校验与分页边界：坏数据要在入口被挡住，边界参数不能把服务打 500。

覆盖三类：
1. 字段级校验——邮箱格式、长度上限、必填（密码）。
2. 唯一约束——手机号重复（账号重复已在 test_user.py）。
3. XSS 输入——若依会先清洗再校验，清洗后入库、危险标签被拒绝。
4. 分页边界——pageNum 为 0/负数/超界，pageSize 为 0/负数。
"""
import math
import uuid

import allure
import pytest

from conftest import user_payload

pytestmark = [
    pytest.mark.api,
    pytest.mark.validation,
    allure.epic("若依系统管理"),
    allure.feature("入参校验与分页边界"),
]


def _count_user(db, user_name: str) -> int:
    row = db.query_one("select count(*) as c from sys_user where user_name = %s", (user_name,))
    return row["c"]


def _owned_users(user_factory) -> str:
    """建两个同前缀账号，把分页断言限定在本次数据上，返回该前缀。

    对全表断言 total 会和并行 worker 的新增/删除打架（-n 4 时会偶发
    total 从 3 变 4）；按 userName 过滤后 total 恒为 2，分页语义才可复现。
    """
    prefix = f"auto_pg{uuid.uuid4().hex[:6]}"
    for index in (1, 2):
        user_factory(userName=f"{prefix}_{index}")
    return prefix


@allure.title("邮箱格式非法被拒绝，不落库")
def test_invalid_email_rejected(client, token, db):
    payload = user_payload(email="not-an-email")
    body = client.create_user(token, payload).json()
    assert body["code"] == 500
    assert "邮箱格式不正确" in body["msg"]
    assert _count_user(db, payload["userName"]) == 0


@allure.title("用户账号超过 30 字符被拒绝，不落库")
def test_overlong_username_rejected(client, token, db):
    payload = user_payload(userName="u" * 31)
    body = client.create_user(token, payload).json()
    assert body["code"] == 500
    assert "用户账号长度不能超过30个字符" in body["msg"]
    assert _count_user(db, payload["userName"]) == 0


@allure.title("昵称超过 30 字符被拒绝，不落库")
def test_overlong_nickname_rejected(client, token, db):
    payload = user_payload(nickName="昵称" * 16)
    body = client.create_user(token, payload).json()
    assert body["code"] == 500
    assert "用户昵称长度不能超过30个字符" in body["msg"]
    assert _count_user(db, payload["userName"]) == 0


@allure.title("手机号超过 11 位被拒绝，不落库")
def test_overlong_phonenumber_rejected(client, token, db):
    payload = user_payload(phonenumber="1" * 12)
    body = client.create_user(token, payload).json()
    assert body["code"] == 500
    assert "手机号码长度不能超过11个字符" in body["msg"]
    assert _count_user(db, payload["userName"]) == 0


@allure.title("手机号重复被拒绝，库里只有一条")
def test_duplicate_phonenumber_rejected(client, token, db, user_factory):
    first = user_factory()
    payload = user_payload(phonenumber=first["phonenumber"])
    body = client.create_user(token, payload).json()
    assert body["code"] == 500
    assert "手机号码已存在" in body["msg"]
    row = db.query_one(
        "select count(*) as c from sys_user where phonenumber = %s and del_flag = '0'",
        (first["phonenumber"],),
    )
    assert row["c"] == 1


@allure.title("script 标签在入库前被清洗")
def test_script_tag_is_sanitized_before_storage(client, token, db, user_factory):
    user = user_factory(nickName="<script>alert(1)</script>")
    row = db.query_one("select nick_name from sys_user where user_id = %s", (user["userId"],))
    assert "<script>" not in row["nick_name"].lower()
    assert "alert(1)" in row["nick_name"]


@allure.title("带事件属性的 img 标签被校验拦截，不落库")
def test_img_onerror_payload_rejected(client, token, db):
    payload = user_payload(nickName="<img src=x onerror=alert(1)>")
    body = client.create_user(token, payload).json()
    assert body["code"] == 500
    assert "脚本字符" in body["msg"]
    assert _count_user(db, payload["userName"]) == 0


@allure.title("缺少密码被拒绝，不落库")
def test_missing_password_rejected(client, token, db):
    payload = user_payload()
    payload.pop("password")
    body = client.create_user(token, payload).json()
    # 3.9.3 没有对 password 做 @NotBlank，返回的是底层异常文本
    # 「rawPassword cannot be null」，这里只断言被拒绝且不落库（见 F-07）
    assert body["code"] == 500
    assert _count_user(db, payload["userName"]) == 0


@allure.title("pageNum 为 0 或负数时按第一页返回")
def test_page_num_zero_or_negative_falls_back_to_first_page(client, token, user_factory):
    prefix = _owned_users(user_factory)
    first = client.list_users(token, pageNum=1, pageSize=5, userName=prefix).json()
    for page_num in (0, -1):
        body = client.list_users(token, pageNum=page_num, pageSize=5, userName=prefix).json()
        assert body["code"] == 200
        assert body["total"] == first["total"]
        assert [row["userId"] for row in body["rows"]] == [
            row["userId"] for row in first["rows"]
        ]


@allure.title("pageNum 超出总页数时按最后一页返回")
def test_page_num_beyond_last_returns_last_page(client, token, user_factory):
    prefix = _owned_users(user_factory)
    first = client.list_users(token, pageNum=1, pageSize=5, userName=prefix).json()
    last_page = max(1, math.ceil(first["total"] / 5))
    last = client.list_users(token, pageNum=last_page, pageSize=5, userName=prefix).json()
    body = client.list_users(token, pageNum=99999, pageSize=5, userName=prefix).json()
    assert body["code"] == 200
    assert body["total"] == first["total"]
    assert [row["userId"] for row in body["rows"]] == [row["userId"] for row in last["rows"]]


@allure.title("pageSize 为 0 或负数时返回空行，total 不受影响")
def test_page_size_zero_or_negative_returns_empty_rows(client, token, user_factory):
    prefix = _owned_users(user_factory)
    baseline = client.list_users(token, pageNum=1, pageSize=10, userName=prefix).json()
    for page_size in (0, -1):
        body = client.list_users(token, pageNum=1, pageSize=page_size, userName=prefix).json()
        assert body["code"] == 200
        assert body["total"] == baseline["total"]
        assert body["rows"] == []
