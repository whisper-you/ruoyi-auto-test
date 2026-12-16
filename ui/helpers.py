"""UI 用例的公共动作：验证码桥接、登录提交、表格与提示读取。

验证码为什么不 mock 成固定值：mock 之后测的就不是若依的验证码链路了。
这里拦的是页面自己发出的 /dev-api/captchaImage 响应，只从里面取 uuid，
答案仍从 Redis 的 captcha_codes:<uuid> 读——和 client/ruoyi_client.py 同一套
思路，UI 层只是多了一步「浏览器发出的那一次请求」。
"""
from __future__ import annotations

import re
from typing import Any

from playwright.sync_api import Locator, Page, TimeoutError as PlaywrightTimeout

CAPTCHA_KEY = "captcha_codes:"
# 表单里是「确 定」（带空格），弹窗里是「确定」，统一按正则匹配
CONFIRM_NAME = re.compile(r"^确\s*定$")
CANCEL_NAME = re.compile(r"^取\s*消$")


def read_captcha_answer(redis_client: Any, captcha_uuid: str) -> str:
    """若依把算术结果写进 captcha_codes:<uuid>，值经 JSON 序列化带引号。"""
    value = redis_client.get(CAPTCHA_KEY + captcha_uuid)
    assert value, f"Redis 中找不到验证码答案 {CAPTCHA_KEY}{captcha_uuid}"
    return value.strip('"')


def submit_login(
    page: Page,
    redis_client: Any,
    username: str,
    password: str,
    code: str | None = None,
) -> tuple[str, str]:
    """在登录页填表并提交一次，返回 (uuid, 提交的验证码)。

    code 为 None 时用 Redis 里的真实答案；传字符串则按传入值提交（造错用）。
    """
    with page.expect_response(lambda r: "/captchaImage" in r.url, timeout=15_000) as captured:
        page.goto("/login", wait_until="domcontentloaded")
    captcha_uuid = captured.value.json()["uuid"]
    answer = code if code is not None else read_captcha_answer(redis_client, captcha_uuid)

    page.get_by_placeholder("账号").fill(username)
    page.get_by_placeholder("密码").fill(password)
    page.get_by_placeholder("验证码").fill(answer)
    page.locator(".login-form .el-button").click()
    return captcha_uuid, answer


def wait_logged_in(page: Page, timeout: int = 15_000, handle_notice: bool = True) -> None:
    """登录成功 = 离开 /login。失败时把页面上的提示带进断言消息。

    handle_notice=True 时顺手关掉「初始密码」安全提示：新建账号
    （pwd_update_date 为空且 sys.account.initPasswordModify=1）每次登录都会弹，
    它是全屏遮罩，不关掉后面所有点击都会被挡住。
    """
    try:
        page.wait_for_url(lambda url: "/login" not in url, timeout=timeout)
    except PlaywrightTimeout:
        raise AssertionError(f"登录没有跳转，页面提示：{toasts(page)}") from None
    if handle_notice:
        dismiss_password_notice(page)


def dismiss_password_notice(page: Page, timeout: int = 5_000) -> bool:
    """关掉「您的密码还是初始密码」提示，返回是否真的出现过。

    点「取消」而不是「确定」：确定会跳到个人中心的改密页，用例要的是正常界面。
    """
    box = page.locator(".el-message-box")
    try:
        box.wait_for(state="visible", timeout=timeout)
    except PlaywrightTimeout:
        return False
    assert "安全提示" in box.inner_text(), f"弹出的不是安全提示：{box.inner_text()}"
    box.get_by_role("button", name=CANCEL_NAME).click()
    box.wait_for(state="hidden")
    return True


def toasts(page: Page) -> list[str]:
    """当前画面上的 Element Plus 消息条（成功/失败提示）。"""
    return [text.strip() for text in page.locator(".el-message").all_inner_texts()]


def wait_toast(page: Page, text: str, timeout: int = 10_000) -> None:
    try:
        page.locator(f".el-message:has-text('{text}')").wait_for(state="visible", timeout=timeout)
    except PlaywrightTimeout:
        raise AssertionError(f"没等到提示「{text}」，当前提示：{toasts(page)}") from None


def confirm_message_box(page: Page) -> None:
    """点掉 ElMessageBox 的确认框（删除、退出登录等）。"""
    box = page.locator(".el-message-box")
    box.wait_for(state="visible")
    box.get_by_role("button", name=CONFIRM_NAME).click()


def table_rows(page: Page) -> Locator:
    return page.locator(".el-table__body-wrapper .el-table__row")


def row_with(page: Page, text: str) -> Locator:
    return table_rows(page).filter(has_text=text)


def wait_table_settled(page: Page, timeout: int = 10_000) -> None:
    """等表格的 loading 遮罩消失；没有遮罩时视作已就绪。"""
    page.locator(".el-table__body-wrapper .el-loading-mask").last.wait_for(
        state="hidden", timeout=timeout
    )


def open_user_list(page: Page) -> None:
    page.goto("/system/user", wait_until="domcontentloaded")
    try:
        page.locator(".el-table").wait_for(state="visible", timeout=15_000)
    except PlaywrightTimeout:
        raise AssertionError(f"用户列表没渲染出来，当前 URL：{page.url}") from None
    wait_table_settled(page)


def search_user(page: Page, user_name: str) -> None:
    """用查询表单按账号过滤。表单和新增弹窗里都有「用户名称」输入框，
    所以要限定在行内查询表单里，否则 strict 模式会撞到弹窗里那个。"""
    query_form = page.locator(".el-form--inline")
    query_form.get_by_placeholder("请输入用户名称").fill(user_name)
    query_form.get_by_role("button", name="搜索").click()
    wait_table_settled(page)


def add_user_via_page(
    page: Page,
    *,
    user_name: str,
    nick_name: str,
    password: str,
    dept_name: str = "若依科技",
) -> None:
    page.get_by_role("button", name="新增").click()
    dialog = page.locator(".el-dialog")
    dialog.wait_for(state="visible")

    dialog.get_by_placeholder("请输入用户昵称").fill(nick_name)
    dialog.get_by_placeholder("请输入用户名称").fill(user_name)
    dialog.get_by_placeholder("请输入用户密码").fill(password)
    select_dept_in_dialog(page, dept_name)
    dialog.get_by_role("button", name=CONFIRM_NAME).click()


def select_dept_in_dialog(page: Page, dept_name: str) -> None:
    """归属部门是树形下拉，选项被 teleport 到 body，不能按 dialog 作用域找。

    要点 .el-select__wrapper：直接点 input 会被上面的占位文字 span 挡住。
    """
    page.locator(".el-dialog .el-form-item", has_text="归属部门").locator(
        ".el-select__wrapper"
    ).click()
    node = page.locator(".el-popper .el-tree-node__content", has_text=dept_name).first
    node.wait_for(state="visible")
    node.click()


def delete_user_row(page: Page, user_name: str) -> None:
    row = row_with(page, user_name)
    assert row.count() == 1, f"列表里找不到唯一的 {user_name}"
    # 操作列按钮顺序：修改 / 删除 / 重置密码 / 分配角色
    row.locator(".el-button").nth(1).click()
    confirm_message_box(page)


def logout_via_ui(page: Page) -> None:
    page.locator(".avatar-container").hover()
    page.get_by_text("退出登录", exact=True).click()
    confirm_message_box(page)
    page.wait_for_url(lambda url: "/login" in url)


def sidebar_titles(page: Page) -> list[str]:
    return [text.strip() for text in page.locator(".sidebar-container .menu-title").all_inner_texts()]
