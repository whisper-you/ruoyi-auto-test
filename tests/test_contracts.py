"""接口契约（JSON Schema）校验：查结构，不查具体值。

和同目录其它用例的分工：
- 其它用例断言的是「字段 == 值」，接口新增字段或把 int 改成 string 不会红；
- 这里断言的是「响应结构符合 contracts/schemas 里的约定」，与具体数据无关。

最后三条是契约的自测——故意造坏响应，证明契约真的会拦，而不是写了个
永远不会红的摆设。
"""
import copy
from urllib.parse import urljoin

import allure
import pytest

from conftest import ADMIN_PASSWORD, ADMIN_USERNAME
from contracts import registry

pytestmark = [
    pytest.mark.api,
    pytest.mark.contract,
    allure.epic("若依系统管理"),
    allure.feature("接口契约"),
]

CONTRACT_DIR = "contracts/schemas"


def _refs(node, acc: list[str]) -> list[str]:
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "$ref":
                acc.append(value)
            else:
                _refs(value, acc)
    elif isinstance(node, list):
        for item in node:
            _refs(item, acc)
    return acc


def test_schema_files_are_valid_and_refs_resolve():
    """schema 自身合法（加载时已 check_schema），且每个 $ref 都能落到某个已注册的 $id 上。"""
    registered = {registry.schema(name)["$id"] for name in registry.names()}
    assert len(registered) == len(registry.names()), "存在重复的 $id"

    for name in registry.names():
        schema = registry.schema(name)
        for ref in _refs(schema, []):
            target = urljoin(schema["$id"], ref).split("#", 1)[0]
            assert target in registered, f"{CONTRACT_DIR}/{name}.json 的 $ref {ref} 指向未注册的 {target}"


def test_login_contract(client):
    resp = client.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    assert resp.status_code == 200
    registry.assert_contract(resp.json(), "login")


def test_get_info_contract(client, token):
    registry.assert_contract(client.get_info(token).json(), "get_info")


def test_get_routers_contract(client, token):
    registry.assert_contract(client.get_routers(token).json(), "get_routers")


def test_user_list_contract(client, token):
    body = client.list_users(token, pageNum=1, pageSize=10).json()
    registry.assert_contract(body, "user_list")


def test_user_detail_contract(client, token):
    registry.assert_contract(client.get_user(token, 1).json(), "user_detail")


def test_role_list_contract(client, token):
    registry.assert_contract(client.list_roles(token, pageNum=1, pageSize=10).json(), "role_list")


def test_dict_data_contract(client, token):
    body = client.dict_data(token, "sys_user_sex").json()
    registry.assert_contract(body, "dict_data_list")


def test_server_contract(client, token):
    registry.assert_contract(client.get_server_info(token).json(), "server")


# ---------- 契约自测：坏数据必须被拦 ----------


@pytest.fixture
def user_list_payload(client, token) -> dict:
    """拿一份真实响应当基准，保证「只有我们改坏的那一处」不合契约。"""
    body = client.list_users(token, pageNum=1, pageSize=1).json()
    assert body["rows"], "用户列表为空，契约自测需要一行真实数据"
    return body


def test_contract_rejects_wrong_type(user_list_payload):
    payload = copy.deepcopy(user_list_payload)
    payload["rows"][0]["userId"] = str(payload["rows"][0]["userId"])
    found = registry.errors(payload, "user_list")
    assert any("rows/0/userId" in line for line in found), found


def test_contract_rejects_unexpected_field(user_list_payload):
    payload = copy.deepcopy(user_list_payload)
    payload["version"] = "3.9.3"
    found = registry.errors(payload, "user_list")
    assert any("version" in line for line in found), found


def test_contract_rejects_missing_required_field(user_list_payload):
    payload = copy.deepcopy(user_list_payload)
    del payload["total"]
    found = registry.errors(payload, "user_list")
    assert any("total" in line for line in found), found
