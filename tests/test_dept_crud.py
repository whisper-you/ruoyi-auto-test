"""部门管理：层级树、改名、同名约束、删除保护。

部门删除有两道业务保护——有子部门、有用户都不许删，返回的是警告码 601
而不是 500；用例同时验证「被拒后部门还在」，避免只看返回码。
"""
import uuid

import allure
import pytest

from conftest import ROOT_DEPT_ID

pytestmark = [
    pytest.mark.api,
    pytest.mark.system,
    allure.epic("若依系统管理"),
    allure.feature("部门管理"),
]


def _dept_payload(name: str, parent_id: int, **overrides) -> dict:
    payload = {
        "parentId": parent_id,
        "deptName": name,
        "orderNum": 99,
        "status": "0",
    }
    payload.update(overrides)
    return payload


def _find_tree_node(nodes: list[dict], node_id: int) -> dict | None:
    """在 TreeSelect 结构（id/label/children）里找节点。"""
    for node in nodes:
        if node["id"] == node_id:
            return node
        found = _find_tree_node(node.get("children") or [], node_id)
        if found:
            return found
    return None


def _dept_count(db, dept_id: int) -> int:
    return db.query_one(
        "select count(*) as c from sys_dept where dept_id = %s and del_flag = '0'", (dept_id,)
    )["c"]


@allure.story("树结构")
@allure.title("新增子部门后部门树体现上下级")
def test_create_child_dept_appears_in_tree(client, token, db, dept_factory):
    parent = dept_factory()
    child = dept_factory(parent["deptId"])

    row = db.query_one(
        "select parent_id from sys_dept where dept_id = %s", (child["deptId"],)
    )
    assert row["parent_id"] == parent["deptId"]

    body = client.list_depts(token).json()
    assert child["deptId"] in [item["deptId"] for item in body["data"]]

    # /system/dept/list 是平铺列表，层级要由前端拼；用户管理页的 deptTree 直接给树
    tree = client.dept_tree(token).json()
    node = _find_tree_node(tree["data"], parent["deptId"])
    assert node is not None
    assert [item["id"] for item in node["children"]] == [child["deptId"]]


@allure.story("修改")
@allure.title("修改部门名称落库，层级不变")
def test_update_dept_name(client, token, db, dept_factory):
    dept = dept_factory()
    new_name = f"改名部门_{uuid.uuid4().hex[:6]}"

    payload = _dept_payload(new_name, dept["parentId"], deptId=dept["deptId"])
    assert client.update_dept(token, payload).json()["code"] == 200

    row = db.query_one(
        "select dept_name, parent_id from sys_dept where dept_id = %s", (dept["deptId"],)
    )
    assert row["dept_name"] == new_name
    assert row["parent_id"] == dept["parentId"]


@allure.story("新增")
@allure.title("同一上级下部门重名被拒绝")
def test_duplicate_dept_name_rejected(client, token, db, dept_factory):
    dept = dept_factory()

    body = client.create_dept(
        token, _dept_payload(dept["deptName"], dept["parentId"])
    ).json()
    assert body["code"] == 500
    assert "部门名称已存在" in body["msg"]
    assert db.query_one(
        "select count(*) as c from sys_dept where dept_name = %s and parent_id = %s",
        (dept["deptName"], dept["parentId"]),
    )["c"] == 1


@allure.story("删除")
@allure.title("存在下级部门时不能删除，返回警告码 601")
def test_delete_dept_with_children_rejected(client, token, db, dept_factory):
    parent = dept_factory()
    dept_factory(parent["deptId"])

    body = client.delete_dept(token, str(parent["deptId"])).json()
    assert body["code"] == 601
    assert "存在下级部门" in body["msg"]
    assert _dept_count(db, parent["deptId"]) == 1


@allure.story("删除")
@allure.title("部门下有用户时不能删除")
def test_delete_dept_with_user_rejected(client, token, db, dept_factory, user_factory):
    dept = dept_factory()
    user_factory(deptId=dept["deptId"])

    body = client.delete_dept(token, str(dept["deptId"])).json()
    assert body["code"] == 601
    assert "部门存在用户" in body["msg"]
    assert _dept_count(db, dept["deptId"]) == 1


@allure.story("删除")
@allure.title("空部门可以删除，库里不再有记录")
def test_delete_empty_dept(client, token, db, dept_factory):
    dept = dept_factory()

    assert client.delete_dept(token, str(dept["deptId"])).json()["code"] == 200
    assert _dept_count(db, dept["deptId"]) == 0
