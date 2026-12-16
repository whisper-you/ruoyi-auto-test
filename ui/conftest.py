"""UI 层 fixture：浏览器上下文、登录态复用、页面建数据的清理。

约定：
- admin 的登录态在会话内只登录一次，存成 storage_state 给各用例复用，
  避免每条用例都走一遍登录页。
- 需要换账号的用例（权限渲染）现场登录，上下文用完关掉。
- 页面建出来的账号登记到 ui_user，teardown 接口 + SQL 两边删干净，
  和 tests/ 里 user_factory 的做法保持一致。
"""
from __future__ import annotations

import os
from typing import Any, Iterator

import pytest
from playwright.sync_api import Browser, Page

from conftest import ADMIN_PASSWORD, ADMIN_USERNAME
from ui.helpers import submit_login, wait_logged_in

UI_BASE_URL = os.getenv("RUOYI_UI_BASE_URL", "http://localhost")


def _context(browser: Browser, state: Any = None):
    return browser.new_context(base_url=UI_BASE_URL, storage_state=state)


@pytest.fixture
def guest_page(browser: Browser) -> Iterator[Page]:
    """未登录的干净页面，给登录相关用例用。"""
    context = _context(browser)
    page = context.new_page()
    yield page
    context.close()


@pytest.fixture(scope="session")
def admin_state(browser: Browser, redis_client) -> Any:
    """会话内用 admin 走一次真实登录，把 cookie 存下来复用。"""
    context = _context(browser)
    page = context.new_page()
    submit_login(page, redis_client, ADMIN_USERNAME, ADMIN_PASSWORD)
    wait_logged_in(page)
    state = context.storage_state()
    context.close()
    return state


@pytest.fixture
def admin_page(browser: Browser, admin_state: Any) -> Iterator[Page]:
    context = _context(browser, admin_state)
    page = context.new_page()
    yield page
    context.close()


@pytest.fixture
def login_as_ui(browser: Browser, redis_client) -> Iterator[Any]:
    """在页面上用任意账号登录，返回已进入后台的 Page。

    这里不点「退出登录」：受限账号留下的 login_tokens 由 user_factory 的
    teardown 按 userName 扫掉，和接口层同一套清理。
    """
    contexts: list[Any] = []

    def login(username: str, password: str) -> Page:
        context = _context(browser)
        contexts.append(context)
        page = context.new_page()
        submit_login(page, redis_client, username, password)
        wait_logged_in(page)
        return page

    yield login

    for context in contexts:
        context.close()


@pytest.fixture
def ui_user(client, token: str, db) -> Iterator[Any]:
    """登记页面建出来的账号，teardown 按接口删除 + SQL 物理删除。"""
    names: list[str] = []

    def register(user_name: str) -> str:
        names.append(user_name)
        return user_name

    yield register

    for name in names:
        row = db.query_one("select user_id from sys_user where user_name = %s", (name,))
        if not row:
            continue
        try:
            client.delete_user(token, str(row["user_id"]))
        except Exception:
            pass
        for table in ("sys_user_role", "sys_user_post", "sys_notice_read"):
            db.execute(f"delete from {table} where user_id = %s", (row["user_id"],))
        db.execute("delete from sys_user where user_id = %s", (row["user_id"],))
