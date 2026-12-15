"""菜单管理：新增层级、重名与环路校验、删除保护、角色菜单树、排序。

菜单是权限的来源，角色用例只引用了种子菜单 ID，这里补上菜单本身的增删改。
sys_menu 没有 del_flag，删除是物理删除；删除保护返回警告码 601（同部门）。
"""
import uuid
from typing import Any

import allure
import pytest

pytestmark = [
    pytest.mark.api,
    pytest.mark.system,
    allure.epic("若依系统管理"),
    allure.feature("菜单管理"),
]


def _menu_payload(menu_type: str = "M", parent_id: int = 0, **overrides: Any) -> dict[str, Any]:
    """一份合法的菜单数据；名称、路由、权限标识都带随机后缀。

    路由名称在若依里是全局唯一的，根目录路径也必须唯一，所以每次生成新串。
    """
    suffix = uuid.uuid4().hex[:8]
    payload = {
        "parentId": parent_id,
        "menuName": f"自动菜单_{suffix}",
        "orderNum": 8,
        "path": f"auto_menu_{suffix}",
        "component": "",
        "query": "",
        "routeName": f"AutoMenu{suffix}",
        "isFrame": "1",
        "isCache": "0",
        "menuType": menu_type,
        "visible": "0",
        "status": "0",
        "perms": "",
        "icon": "tree",
        "remark": "pytest 自动创建",
    }
    if menu_type == "C":
        payload["component"] = "system/user/index"
        payload["perms"] = f"auto:menu:{suffix}:list"
        payload["path"] = f"auto_menu_child_{suffix}"
    payload.update(overrides)
    return payload


def _find_node(nodes: list[dict], node_id: int) -> dict | None:
    """在 TreeSelect 结构里按 id 找节点。"""
    for node in nodes:
        if node["id"] == node_id:
            return node
        found = _find_node(node.get("children") or [], node_id)
        if found:
            return found
    return None


@pytest.fixture
def menu_factory(client, token, db):
    """创建菜单，用例结束后按创建逆序物理删除（先子后父）。"""
    created: list[int] = []

    def create(menu_type: str = "M", parent_id: int = 0, **overrides: Any) -> dict[str, Any]:
        payload = _menu_payload(menu_type, parent_id, **overrides)
        resp = client.create_menu(token, payload)
        assert resp.json().get("code") == 200, f"创建菜单失败：{resp.text}"
        row = db.query_one(
            "select menu_id from sys_menu where menu_name = %s and parent_id = %s",
            (payload["menuName"], parent_id),
        )
        assert row, "接口返回成功但库里查不到菜单"
        created.append(row["menu_id"])
        return {**payload, "menuId": row["menu_id"]}

    yield create

    for menu_id in reversed(created):
        db.execute("delete from sys_role_menu where menu_id = %s", (menu_id,))
        db.execute("delete from sys_menu where menu_id = %s", (menu_id,))


def _menu_row(db, menu_id: int) -> dict | None:
    return db.query_one(
        "select menu_id, menu_name, parent_id, menu_type, order_num from sys_menu "
        "where menu_id = %s",
        (menu_id,),
    )


@allure.story("新增")
@allure.title("新增目录与子菜单后，下拉树层级正确")
def test_create_directory_and_child_appear_in_tree(client, token, db, menu_factory):
    parent = menu_factory("M")
    child = menu_factory("C", parent["menuId"])

    row = _menu_row(db, child["menuId"])
    assert row["parent_id"] == parent["menuId"]
    assert row["menu_type"] == "C"

    tree = client.menu_treeselect(token).json()["data"]
    node = _find_node(tree, parent["menuId"])
    assert node is not None, "管理员的下拉树里应能看到新建目录"
    assert [item["id"] for item in node["children"]] == [child["menuId"]]


@allure.story("新增")
@allure.title("同一上级下菜单不能重名，不同上级可以同名")
def test_menu_name_unique_per_parent(client, token, db, menu_factory):
    first_parent = menu_factory("M")
    second_parent = menu_factory("M")
    name = f"同名子菜单_{uuid.uuid4().hex[:6]}"
    menu_factory("C", first_parent["menuId"], menuName=name)

    duplicate = client.create_menu(
        token, _menu_payload("C", first_parent["menuId"], menuName=name)
    ).json()
    assert duplicate["code"] == 500
    assert "菜单名称已存在" in duplicate["msg"]
    assert (
        db.query_one(
            "select count(*) as c from sys_menu where menu_name = %s and parent_id = %s",
            (name, first_parent["menuId"]),
        )["c"]
        == 1
    )

    # 换一个上级，同名是允许的：唯一约束是 (menu_name, parent_id)
    menu_factory("C", second_parent["menuId"], menuName=name)
    assert (
        db.query_one(
            "select count(*) as c from sys_menu where menu_name = %s", (name,)
        )["c"]
        == 2
    )


@allure.story("修改")
@allure.title("上级菜单不能选自己或自己的子菜单")
def test_menu_parent_cycle_rejected(client, token, db, menu_factory):
    parent = menu_factory("M")
    child = menu_factory("C", parent["menuId"])

    self_cycle = client.update_menu(token, {**child, "parentId": child["menuId"]}).json()
    assert self_cycle["code"] == 500
    assert "不能选择自己或自己的子菜单" in self_cycle["msg"]

    down_cycle = client.update_menu(token, {**parent, "parentId": child["menuId"]}).json()
    assert down_cycle["code"] == 500
    assert "不能选择自己或自己的子菜单" in down_cycle["msg"]

    assert _menu_row(db, parent["menuId"])["parent_id"] == 0
    assert _menu_row(db, child["menuId"])["parent_id"] == parent["menuId"]


@allure.story("删除")
@allure.title("有子菜单时不能删除")
def test_delete_menu_with_children_rejected(client, token, db, menu_factory):
    parent = menu_factory("M")
    menu_factory("C", parent["menuId"])

    body = client.delete_menu(token, str(parent["menuId"])).json()
    assert body["code"] == 601
    assert "存在子菜单" in body["msg"]
    assert _menu_row(db, parent["menuId"]) is not None


@allure.story("删除")
@allure.title("已分配给角色的菜单不能删除")
def test_delete_menu_assigned_to_role_rejected(client, token, db, menu_factory, role_factory):
    menu = menu_factory("C")
    role = role_factory(menu_ids=[menu["menuId"]])

    body = client.delete_menu(token, str(menu["menuId"])).json()
    assert body["code"] == 601
    assert "菜单已分配" in body["msg"]
    assert _menu_row(db, menu["menuId"]) is not None
    assert (
        db.query_one(
            "select count(*) as c from sys_role_menu where role_id = %s and menu_id = %s",
            (role["roleId"], menu["menuId"]),
        )["c"]
        == 1
    )


@allure.story("删除")
@allure.title("没有子菜单且未分配时可以删除")
def test_delete_empty_menu(client, token, db, menu_factory):
    menu = menu_factory("C")

    body = client.delete_menu(token, str(menu["menuId"])).json()
    assert body["code"] == 200
    assert _menu_row(db, menu["menuId"]) is None


@allure.story("角色菜单树")
@allure.title("角色菜单树返回全量菜单与已勾选 ID")
def test_role_menu_treeselect_returns_checked_keys(client, token, db, menu_factory, role_factory):
    menu = menu_factory("C")
    role = role_factory(menu_ids=[menu["menuId"]])

    body = client.role_menu_treeselect(token, role["roleId"]).json()
    assert body["code"] == 200
    assert menu["menuId"] in body["checkedKeys"]

    node = _find_node(body["menus"], menu["menuId"])
    assert node is not None
    assert node["label"] == menu["menuName"]
    assert (
        db.query_one(
            "select count(*) as c from sys_role_menu where role_id = %s and menu_id = %s",
            (role["roleId"], menu["menuId"]),
        )["c"]
        == 1
    )


@allure.story("排序")
@allure.title("保存排序会按 ID 更新 order_num")
def test_update_menu_sort(client, token, db, menu_factory):
    first = menu_factory("C")
    second = menu_factory("C")

    body = client.update_menu_sort(
        token, [first["menuId"], second["menuId"]], [41, 42]
    ).json()
    assert body["code"] == 200

    assert _menu_row(db, first["menuId"])["order_num"] == 41
    assert _menu_row(db, second["menuId"])["order_num"] == 42
    assert client.get_menu(token, second["menuId"]).json()["data"]["orderNum"] == 42
