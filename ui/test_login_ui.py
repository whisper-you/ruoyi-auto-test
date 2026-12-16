"""登录页：真实验证码链路、错误验证码被拒、退出登录后路由守卫生效。

这三条都不看接口，只看浏览器里发生了什么：拦到的是页面自己发出的
验证码请求，登录成功与否以 URL 和页面元素为准。
"""
from __future__ import annotations

import re

import pytest
from playwright.sync_api import expect

from conftest import ADMIN_PASSWORD, ADMIN_USERNAME
from ui.helpers import (
    CAPTCHA_KEY,
    dismiss_password_notice,
    logout_via_ui,
    submit_login,
    toasts,
    wait_logged_in,
)

pytestmark = [pytest.mark.ui]


def test_real_captcha_enters_home_and_is_consumed(guest_page, redis_client):
    """用 Redis 里的真实答案登录：进得了后台，且这枚验证码随后被消费。"""
    captcha_uuid, answer = submit_login(
        guest_page, redis_client, ADMIN_USERNAME, ADMIN_PASSWORD
    )
    wait_logged_in(guest_page)

    # 答案确实是算术结果，而且这枚验证码登录后就被删掉了（一次性）
    assert answer.isdigit(), f"验证码答案不是数字：{answer}"
    assert redis_client.exists(CAPTCHA_KEY + captcha_uuid) == 0

    # admin 有全部菜单，侧边栏应渲染出「系统管理」
    expect(guest_page.locator(".sidebar-container .menu-title", has_text="系统管理").first).to_be_visible()


def test_wrong_captcha_is_rejected_and_stays_on_login(guest_page, redis_client):
    """验证码错误时后端拒绝，页面停在登录页并给出提示。

    0000 不可能是算术答案（答案没有前导零），所以不会误判为正确。
    """
    submit_login(
        guest_page, redis_client, ADMIN_USERNAME, ADMIN_PASSWORD, code="0000"
    )

    expect(guest_page.locator(".el-message--error")).to_be_visible()
    assert "验证码" in "".join(toasts(guest_page))
    assert "/login" in guest_page.url


def test_new_account_gets_initial_password_notice(guest_page, redis_client, user_factory):
    """新建账号首次登录会弹「初始密码」提示。

    这是接口层看不到的：getInfo 返回 isDefaultModifyPwd=true，前端随即弹
    ElMessageBox 并遮住整页。pwd_update_date 为空的账号每次都弹，
    不处理的话后面所有点击都会被这层遮罩拦掉。
    """
    user = user_factory()
    submit_login(guest_page, redis_client, user["userName"], user["password"])
    wait_logged_in(guest_page, handle_notice=False)

    box = guest_page.locator(".el-message-box")
    expect(box).to_be_visible()
    expect(box).to_contain_text("初始密码")

    assert dismiss_password_notice(guest_page) is True
    expect(guest_page.locator(".sidebar-container .menu-title", has_text="首页")).to_be_visible()


def test_logout_blocks_protected_route(login_as_ui):
    """退出登录后 token 失效，直接敲受保护的路由会被打回登录页。

    用 login_as_ui 现场登录而不是复用 admin_page：logout 会把这条 token
    从 Redis 里删掉，复用共享登录态的用例会跟着一起失效。
    """
    page = login_as_ui(ADMIN_USERNAME, ADMIN_PASSWORD)
    page.goto("/system/user", wait_until="domcontentloaded")
    expect(page.locator(".el-table")).to_be_visible()

    logout_via_ui(page)
    expect(page).to_have_url(re.compile(r"/login"))

    # 不是只在当前页面失效：重新打开一个受保护地址同样被拦
    page.goto("/system/user", wait_until="domcontentloaded")
    expect(page).to_have_url(re.compile(r"/login"))
    expect(page.locator(".login-form")).to_be_visible()
