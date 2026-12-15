"""登录用户路由：getRouters 返回的菜单树是否按权限裁剪。

路由树只包含目录（M）和菜单（C），父目录没授权时子菜单不会挂上去，
所以正向用例同时授权「系统管理」目录和「用户管理」菜单。
"""
import allure
import pytest

from conftest import ROLE_MENU_USER_LIST

pytestmark = [
    pytest.mark.api,
    pytest.mark.permission,
    allure.epic("若依系统管理"),
    allure.feature("登录用户路由"),
]

ROLE_MENU_SYSTEM = 1  # 种子菜单「系统管理」目录


def _flatten(routes: list[dict], prefix: str = "") -> list[tuple[str, str]]:
    """把嵌套路由摊平成 (完整路径, 标题)，子路由 path 是相对父级的。"""
    result: list[tuple[str, str]] = []
    for route in routes:
        path = route["path"]
        full = path if path.startswith("/") else f"{prefix}/{path}"
        result.append((full, route["meta"]["title"]))
        result.extend(_flatten(route.get("children") or [], full))
    return result


@allure.story("路由树")
@allure.title("admin 路由包含系统管理下的用户管理")
def test_admin_routers_contain_system_menu(client, token):
    body = client.get_routers(token).json()
    assert body["code"] == 200
    routes = body["data"]
    assert routes

    for route in routes:
        assert route["name"]
        assert route["path"]
        assert route["meta"]["title"]

    flat = _flatten(routes)
    assert ("/system", "系统管理") in flat
    assert ("/system/user", "用户管理") in flat
    assert ("/system/role", "角色管理") in flat


@allure.story("路由树")
@allure.title("只授权用户管理时路由树不含角色管理")
def test_routers_follow_role_menus(
    client, user_factory, role_factory, login_as
):
    role = role_factory(menu_ids=[ROLE_MENU_SYSTEM, ROLE_MENU_USER_LIST])
    user = user_factory(roleIds=[role["roleId"]])
    router_token = login_as(user)

    info = client.get_info(router_token).json()
    assert info["permissions"] == ["system:user:list"]

    body = client.get_routers(router_token).json()
    assert body["code"] == 200
    flat = _flatten(body["data"])
    assert ("/system/user", "用户管理") in flat
    assert ("/system/role", "角色管理") not in flat
    assert ("/system/menu", "菜单管理") not in flat


@allure.story("路由树")
@allure.title("没有菜单权限时路由树为空")
def test_routers_empty_without_menus(client, restricted_token):
    body = client.get_routers(restricted_token).json()
    assert body["code"] == 200
    assert body["data"] == []
