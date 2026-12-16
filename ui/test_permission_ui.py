"""权限在浏览器里到底渲染成什么：菜单裁剪、按钮隐藏、越权路由 404。

接口层能证明 getRouters 返回了什么、接口返回 403；证明不了前端会不会
把没授权的菜单画出来、会不会把按钮藏掉。这两件事只有 UI 层能测。
"""
from __future__ import annotations

import pytest
from playwright.sync_api import expect

pytestmark = [pytest.mark.ui]

MENU_SYSTEM_DIR = 1  # 目录「系统管理」
MENU_USER_LIST = 100  # 菜单「用户管理」，权限标识 system:user:list


def test_only_granted_menu_is_rendered(login_as_ui, role_factory, user_factory):
    """只授权「系统管理 > 用户管理」的账号：菜单、按钮、路由三处都要跟着收窄。"""
    role = role_factory(menu_ids=[MENU_SYSTEM_DIR, MENU_USER_LIST])
    user = user_factory(roleIds=[role["roleId"]])

    page = login_as_ui(user["userName"], user["password"])
    sidebar = page.locator(".sidebar-container")
    expect(sidebar).to_be_visible()

    expect(sidebar.locator(".menu-title", has_text="系统管理")).to_have_count(1)
    for hidden in ("角色管理", "菜单管理", "部门管理", "岗位管理"):
        expect(sidebar.locator(".menu-title", has_text=hidden)).to_have_count(0)

    sidebar.get_by_text("系统管理", exact=True).click()
    expect(sidebar.locator(".menu-title", has_text="用户管理")).to_be_visible()

    # 直接敲没授权的路由：动态路由没注册，落到 404 而不是空白页
    page.goto("/system/role", wait_until="domcontentloaded")
    expect(page.locator(".wscn-http404-container")).to_be_visible()

    # 用户管理进得去，但只有查看权限：新增/删除按钮被 v-hasPermi 从 DOM 移除
    page.goto("/system/user", wait_until="domcontentloaded")
    expect(page.locator(".el-table")).to_be_visible()
    expect(page.get_by_role("button", name="搜索")).to_be_visible()
    expect(page.get_by_role("button", name="新增")).to_have_count(0)
    expect(page.get_by_role("button", name="删除")).to_have_count(0)


def test_role_without_menu_sees_empty_sidebar(login_as_ui, restricted_role, user_factory):
    """一个菜单都没授权的角色：侧边栏是空的，受保护路由同样 404。"""
    user = user_factory(roleIds=[restricted_role["roleId"]])
    page = login_as_ui(user["userName"], user["password"])

    expect(page.locator(".sidebar-container")).to_be_visible()
    # constantRoutes 里的「首页」对所有登录用户都在，动态菜单一个都不该有
    expect(page.locator(".sidebar-container .menu-title", has_text="首页")).to_have_count(1)
    expect(page.locator(".sidebar-container .menu-title")).to_have_count(1)

    page.goto("/system/user", wait_until="domcontentloaded")
    expect(page.locator(".wscn-http404-container")).to_be_visible()
