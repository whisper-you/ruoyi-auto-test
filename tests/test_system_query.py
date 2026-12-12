"""系统管理的只读查询：角色、部门、字典、参数。"""
import allure
import pytest

pytestmark = [
    pytest.mark.api,
    pytest.mark.system,
    allure.epic("若依系统管理"),
    allure.feature("基础数据查询"),
]


@allure.title("角色列表包含 admin")
def test_role_list_contains_admin(client, token):
    resp = client.list_roles(token)
    body = resp.json()
    assert body["code"] == 200
    assert body["total"] >= 1
    assert "admin" in [row["roleKey"] for row in body["rows"]]


@allure.title("部门列表返回树形数据")
def test_dept_list_returns_tree(client, token):
    resp = client.list_depts(token)
    body = resp.json()
    assert body["code"] == 200
    assert len(body["data"]) >= 1
    assert body["data"][0]["deptName"] == "若依科技"


@allure.title("按类型查询字典数据：sys_normal_disable")
def test_dict_data_by_type(client, token):
    resp = client.dict_data(token, "sys_normal_disable")
    body = resp.json()
    assert body["code"] == 200
    labels = [item["dictLabel"] for item in body["data"]]
    assert labels == ["正常", "停用"]
    values = [item["dictValue"] for item in body["data"]]
    assert values == ["0", "1"]


@allure.title("参数配置接口值与数据库一致")
def test_config_value_matches_database(client, token, db):
    resp = client.config_by_key(token, "sys.account.captchaEnabled")
    body = resp.json()
    assert body["code"] == 200
    # 若依这里走的是 success(String msg) 重载，配置值放在 msg 而不是 data 里
    api_value = body["msg"]
    row = db.query_one(
        "select config_value from sys_config where config_key = %s",
        ("sys.account.captchaEnabled",),
    )
    assert api_value == row["config_value"]
    assert api_value == "true"
