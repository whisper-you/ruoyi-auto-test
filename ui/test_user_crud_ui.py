"""用户管理页：页面新增 → 列表出现 → 库里落对 → 页面删除 → 库里逻辑删除。

只断言接口 200 不够：页面提示成功可能列表没刷新，列表有行也可能字段没落对。
所以每一步都同时看页面和库，接口只是中间的参照。
"""
from __future__ import annotations

import re
import uuid

import pytest
from playwright.sync_api import expect

from ui.helpers import (
    CONFIRM_NAME,
    add_user_via_page,
    delete_user_row,
    open_user_list,
    row_with,
    search_user,
    wait_toast,
)

pytestmark = [pytest.mark.ui]

PASSWORD = "Auto@123456"
DEPT_ID = 100  # 若依科技，默认部门树的根


def _new_name() -> str:
    return f"auto_ui_{uuid.uuid4().hex[:6]}"


def test_add_then_delete_user_from_page(admin_page, ui_user, db):
    """一条完整链路：弹窗新增 → 搜到 → 库里核对 → 页面删除 → 库里核对。"""
    user_name = ui_user(_new_name())
    nick_name = f"页面建号_{user_name[-4:]}"

    open_user_list(admin_page)
    add_user_via_page(
        admin_page, user_name=user_name, nick_name=nick_name, password=PASSWORD
    )
    wait_toast(admin_page, "新增成功")
    expect(admin_page.locator(".el-dialog")).not_to_be_visible()

    search_user(admin_page, user_name)
    expect(row_with(admin_page, user_name)).to_have_count(1)
    expect(row_with(admin_page, user_name)).to_contain_text(nick_name)

    row = db.query_one(
        "select user_id, nick_name, dept_id, del_flag from sys_user where user_name = %s",
        (user_name,),
    )
    assert row, "页面提示新增成功，但库里查不到这个账号"
    assert row["nick_name"] == nick_name
    assert row["del_flag"] == "0"
    assert row["dept_id"] == DEPT_ID, "弹窗里选中的归属部门没有落库"

    delete_user_row(admin_page, user_name)
    wait_toast(admin_page, "删除成功")
    search_user(admin_page, user_name)
    expect(row_with(admin_page, user_name)).to_have_count(0)

    after = db.query_one("select del_flag from sys_user where user_name = %s", (user_name,))
    assert after and after["del_flag"] == "2", "页面删除后库里不是逻辑删除状态"


def test_required_fields_block_the_request(admin_page):
    """必填项为空点确定：页面就地报错，新增请求根本不会发出去。

    这层前端校验接口层看不到——接口层只能证明后端也拦得住。
    """
    open_user_list(admin_page)

    posts: list[str] = []
    admin_page.on(
        "request",
        lambda req: posts.append(req.url)
        if req.method == "POST" and re.search(r"/system/user$", req.url)
        else None,
    )

    admin_page.get_by_role("button", name="新增").click()
    dialog = admin_page.locator(".el-dialog")
    dialog.wait_for(state="visible")
    dialog.get_by_role("button", name=CONFIRM_NAME).click()

    errors = dialog.locator(".el-form-item__error")
    expect(errors.first).to_be_visible()
    assert any("用户名称" in text for text in errors.all_inner_texts()), (
        f"没有出现用户名称的必填提示：{errors.all_inner_texts()}"
    )
    assert dialog.is_visible(), "校验没通过时弹窗不应该关闭"
    assert posts == [], f"前端校验没拦住请求：{posts}"
