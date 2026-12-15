"""用户导入导出：模板表头、导入新增/重复/覆盖、导出文件内容。

导入走的 `sys.user.initPassword` 初始密码是配置项而不是写死的，用例从
sys_config 读出来再登录验证，顺便证明「导入完真能用」。
导入生成的账号不经过 user_factory，由 imported_users 登记后物理删除。
"""
from io import BytesIO

import allure
import pytest
from openpyxl import load_workbook

from conftest import ROOT_DEPT_ID, _drop_login_tokens, user_payload

pytestmark = [
    pytest.mark.api,
    pytest.mark.user,
    # 若依导出的 xlsx 不带默认样式，openpyxl 会告警，读文件不影响断言
    pytest.mark.filterwarnings("ignore:Workbook contains no default style:UserWarning"),
    allure.epic("若依系统管理"),
    allure.feature("用户导入导出"),
]

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _headers(ws) -> list[str]:
    return [cell.value for cell in ws[1]]


def _rows(ws) -> list[tuple]:
    return list(ws.iter_rows(min_row=2, values_only=True))


def _fill_template(template: bytes, values: dict[str, object]) -> bytes:
    """按表头名定位列，往模板最后一行之后追加一行数据。"""
    wb = load_workbook(BytesIO(template))
    ws = wb.active
    headers = _headers(ws)
    row = ws.max_row + 1
    for name, value in values.items():
        ws.cell(row=row, column=headers.index(name) + 1, value=value)
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _import_values(user: dict) -> dict[str, object]:
    return {
        "部门编号": ROOT_DEPT_ID,
        "登录名称": user["userName"],
        "用户名称": user["nickName"],
        "用户邮箱": user["email"],
        "手机号码": user["phonenumber"],
        "用户性别": "男",
        "账号状态": "正常",
    }


@pytest.fixture
def imported_users(db, redis_client):
    """登记导入产生的账号，用例结束按用户名物理删除。"""
    names: list[str] = []

    def track(name: str) -> str:
        names.append(name)
        return name

    yield track

    for name in names:
        row = db.query_one("select user_id from sys_user where user_name = %s", (name,))
        if row:
            for table in ("sys_user_role", "sys_user_post"):
                db.execute(f"delete from {table} where user_id = %s", (row["user_id"],))
            db.execute("delete from sys_user where user_id = %s", (row["user_id"],))
        redis_client.delete(f"pwd_err_cnt:{name}")
        _drop_login_tokens(redis_client, name)


def _user_count(db, user_name: str) -> int:
    return db.query_one(
        "select count(*) as c from sys_user where user_name = %s and del_flag = '0'",
        (user_name,),
    )["c"]


@allure.story("模板")
@allure.title("导入模板的列与后端 @Excel 定义一致")
def test_import_template_has_expected_columns(client, token):
    resp = client.user_import_template(token)
    assert resp.status_code == 200
    ws = load_workbook(BytesIO(resp.content)).active
    assert _headers(ws) == [
        "部门编号",
        "登录名称",
        "用户名称",
        "用户邮箱",
        "手机号码",
        "用户性别",
        "账号状态",
    ]


@allure.story("导入")
@allure.title("导入新用户成功，并能用配置的初始密码登录")
def test_import_creates_user_with_init_password(client, token, db, imported_users):
    user = user_payload()
    imported_users(user["userName"])
    template = client.user_import_template(token).content
    content = _fill_template(template, _import_values(user))

    body = client.import_users(token, content).json()
    assert body["code"] == 200
    assert "导入成功" in body["msg"]

    row = db.query_one(
        "select password, status, del_flag from sys_user where user_name = %s",
        (user["userName"],),
    )
    assert row["del_flag"] == "0" and row["status"] == "0"
    assert row["password"].startswith("$2a$")

    init_password = db.query_one(
        "select config_value from sys_config where config_key = 'sys.user.initPassword'"
    )["config_value"]
    login = client.login(user["userName"], init_password).json()
    assert login["code"] == 200 and login["token"]


@allure.story("导入")
@allure.title("重复账号且未选择覆盖时导入失败，库中仍只有一条")
def test_import_duplicate_without_update_rejected(client, token, db, user_factory):
    user = user_factory()
    template = client.user_import_template(token).content
    content = _fill_template(template, _import_values(user))

    body = client.import_users(token, content).json()
    assert body["code"] == 500
    assert "已存在" in body["msg"]
    assert _user_count(db, user["userName"]) == 1


@allure.story("导入")
@allure.title("选择覆盖时导入会更新已有用户资料")
def test_import_with_update_support_updates_existing(client, token, db, user_factory):
    user = user_factory()
    template = client.user_import_template(token).content
    values = _import_values(user)
    values["用户名称"] = "导入覆盖的昵称"
    content = _fill_template(template, values)

    body = client.import_users(token, content, update_support=True).json()
    assert body["code"] == 200
    assert "更新成功" in body["msg"]

    row = db.query_one(
        "select nick_name from sys_user where user_name = %s", (user["userName"],)
    )
    assert row["nick_name"] == "导入覆盖的昵称"


@allure.story("导出")
@allure.title("导出文件包含指定用户的真实数据")
def test_export_contains_created_user(client, token, user_factory):
    user = user_factory()

    resp = client.export_users(token, userName=user["userName"])
    assert resp.status_code == 200
    assert resp.headers["Content-Type"].startswith(XLSX)

    ws = load_workbook(BytesIO(resp.content)).active
    headers = _headers(ws)
    matched = [row for row in _rows(ws) if row[headers.index("登录名称")] == user["userName"]]
    assert len(matched) == 1
    row = matched[0]
    assert row[headers.index("用户名称")] == user["nickName"]
    assert row[headers.index("部门名称")] == "若依科技"


@allure.story("导出")
@allure.title("只有查看权限的角色不能导出")
def test_export_without_permission_rejected(client, list_only_token):
    body = client.export_users(list_only_token).json()
    assert body["code"] == 403
    assert "没有权限" in body["msg"]
