"""代码生成：导入业务表、编辑配置、预览与下载代码。

导入只写 gen_table/gen_table_column，不改业务表本身；下载走内存 zip，
不落盘。用例用随机临时表，结束后删生成配置并删表。
"""
import uuid
import zipfile
from io import BytesIO

import allure
import pytest

pytestmark = [
    pytest.mark.api,
    pytest.mark.system,
    # 两个 worker 同时导入业务表时，gen_table_column 的写入会撞成 MySQL 死锁
    # （F-24）；并行模式下本文件交给同一个 worker，串行导入。
    pytest.mark.xdist_group("generator"),
    allure.epic("若依系统管理"),
    allure.feature("代码生成"),
]


def _expected_class_name(table_name: str) -> str:
    """若依 convertToCamelCase：按下划线切段，每段首字母大写后拼接。"""
    return "".join(part[:1].upper() + part[1:] for part in table_name.split("_"))


def _gen_columns(db, table_id: int) -> dict[str, dict]:
    rows = db.query_all(
        "select column_name, java_type, is_pk, is_increment, is_list "
        "from gen_table_column where table_id = %s order by sort",
        (table_id,),
    )
    return {row["column_name"]: row for row in rows}


@allure.story("导入表")
@allure.title("数据库表列表在导入后不再出现该表")
def test_db_list_excludes_imported_table(client, token, gen_source):
    table_name = gen_source()

    before = client.gen_db_tables(token, tableName=table_name).json()
    assert before["code"] == 200
    assert before["total"] == 1
    assert before["rows"][0]["tableName"] == table_name
    assert before["rows"][0]["tableComment"] == "自动化代码生成表"

    assert client.import_gen_tables(token, table_name).json()["code"] == 200

    after = client.gen_db_tables(token, tableName=table_name).json()
    assert after["code"] == 200
    assert after["total"] == 0


@allure.story("导入表")
@allure.title("导入后生成配置落库，字段类型与主键标记正确")
def test_import_gen_table_persists_metadata(client, token, db, gen_factory):
    gen = gen_factory()
    table_id = gen["table_id"]
    expected_class = _expected_class_name(gen["tableName"])
    expected_business = gen["tableName"].rsplit("_", 1)[-1]

    row = db.query_one(
        "select class_name, business_name, function_name, tpl_web_type, "
        "package_name, module_name, function_author "
        "from gen_table where table_id = %s",
        (table_id,),
    )
    assert row["class_name"] == expected_class
    assert row["business_name"] == expected_business
    # 表注释「自动化代码生成表」去掉结尾的「表」得到功能名
    assert row["function_name"] == "自动化代码生成"
    assert row["tpl_web_type"] == "element-plus"
    assert row["package_name"] == "com.ruoyi.system"
    assert row["module_name"] == "system"
    assert row["function_author"] == "ruoyi"

    columns = _gen_columns(db, table_id)
    assert set(columns) == {"id", "name", "amount", "create_time"}
    assert columns["id"]["java_type"] == "Long"
    assert columns["id"]["is_pk"] == "1"
    assert columns["id"]["is_increment"] == "1"
    assert columns["name"]["java_type"] == "String"
    assert columns["amount"]["java_type"] == "BigDecimal"
    assert columns["create_time"]["java_type"] == "Date"


@allure.story("生成配置")
@allure.title("详情接口同时返回表信息、字段列表和可选主表")
def test_gen_table_detail(client, token, gen_factory):
    gen = gen_factory()
    body = client.get_gen_table(token, gen["table_id"]).json()
    assert body["code"] == 200

    data = body["data"]
    assert data["info"]["tableName"] == gen["tableName"]
    assert data["info"]["className"] == gen["class_name"]
    assert [item["columnName"] for item in data["rows"]] == [
        "id",
        "name",
        "amount",
        "create_time",
    ]
    # 供主子表选择用的全量生成配置
    assert any(item["tableName"] == gen["tableName"] for item in data["tables"])

    columns = client.gen_table_columns(token, gen["table_id"]).json()
    # columnList(Long tableId) 没写 @PathVariable，路径里的 tableId 绑定不上，
    # 恒按 null 查询返回空列表；这个接口手写的 TableDataInfo 也没有 code 字段（F-17）
    assert columns["total"] == 0
    assert columns["rows"] == []


@allure.story("生成配置")
@allure.title("修改生成配置后落库，缺少必填字段返回校验错误")
def test_update_gen_table(client, token, db, gen_factory):
    gen = gen_factory()
    detail = client.get_gen_table(token, gen["table_id"]).json()["data"]
    info = detail["info"]
    columns = detail["rows"]

    payload = {
        **info,
        "functionName": "改过的功能名",
        "columns": [
            {**columns[0], "isList": "0"},
            *columns[1:],
        ],
    }
    body = client.update_gen_table(token, payload).json()
    assert body["code"] == 200

    row = db.query_one(
        "select function_name from gen_table where table_id = %s", (gen["table_id"],)
    )
    assert row["function_name"] == "改过的功能名"
    updated = _gen_columns(db, gen["table_id"])
    assert updated["id"]["is_list"] == "0"

    # 校验注解在服务端仍然生效：tableComment 必填
    invalid = {key: value for key, value in payload.items() if key != "tableComment"}
    body = client.update_gen_table(token, invalid).json()
    assert body["code"] == 500
    assert "表描述不能为空" in body["msg"]


@allure.story("生成代码")
@allure.title("预览接口按模板返回渲染后的代码")
def test_preview_gen_code(client, token, gen_factory):
    gen = gen_factory()
    body = client.preview_gen_code(token, gen["table_id"]).json()
    assert body["code"] == 200

    data = body["data"]
    assert data, "预览结果为空"
    domain_key = next(key for key in data if key.endswith("domain.java.vm"))
    code = data[domain_key]
    assert f"class {gen['class_name']}" in code
    assert "package com.ruoyi.system.domain" in code


@allure.story("生成代码")
@allure.title("下载接口返回包含实体类源码的 zip")
def test_download_gen_code(client, token, gen_factory):
    gen = gen_factory()
    resp = client.download_gen_code(token, gen["tableName"])
    assert resp.status_code == 200
    assert "ruoyi.zip" in resp.headers.get("Content-Disposition", "")

    with zipfile.ZipFile(BytesIO(resp.content)) as zf:
        names = zf.namelist()
        java_entry = next(
            name
            for name in names
            if name.endswith(f"/domain/{gen['class_name']}.java")
        )
        source = zf.read(java_entry).decode("utf-8")
        assert f"class {gen['class_name']}" in source


@allure.story("生成代码")
@allure.title("批量下载两张表，zip 内包含两个实体类")
def test_batch_gen_code(client, token, gen_factory):
    first = gen_factory()
    second = gen_factory()
    assert first["tableName"] != second["tableName"]

    resp = client.batch_gen_code(
        token, f"{first['tableName']},{second['tableName']}"
    )
    assert resp.status_code == 200

    with zipfile.ZipFile(BytesIO(resp.content)) as zf:
        names = " ".join(zf.namelist())
    assert f"{first['class_name']}.java" in names
    assert f"{second['class_name']}.java" in names


@allure.story("删除配置")
@allure.title("删除生成配置只删 gen_table 记录，业务表保留")
def test_delete_gen_table_keeps_source_table(client, token, db, gen_factory):
    gen = gen_factory()
    table_id = gen["table_id"]

    body = client.delete_gen_tables(token, str(table_id)).json()
    assert body["code"] == 200

    assert (
        db.query_one(
            "select count(*) as c from gen_table where table_id = %s", (table_id,)
        )["c"]
        == 0
    )
    assert (
        db.query_one(
            "select count(*) as c from gen_table_column where table_id = %s",
            (table_id,),
        )["c"]
        == 0
    )
    # 业务表本身不受影响，重新出现在数据库表列表中
    assert (
        db.query_one(
            "select count(*) as c from information_schema.tables "
            "where table_schema = database() and table_name = %s",
            (gen["tableName"],),
        )["c"]
        == 1
    )
    again = client.gen_db_tables(token, tableName=gen["tableName"]).json()
    assert again["total"] == 1


@allure.story("导入表")
@allure.title("同一张表重复导入会生成两条配置，下载时无法唯一定位")
def test_duplicate_import_creates_two_rows(client, token, db, gen_factory):
    gen = gen_factory()
    table_name = gen["tableName"]

    body = client.import_gen_tables(token, table_name).json()
    assert body["code"] == 200, "重复导入目前不会被拒绝（F-15）"

    rows = db.query_all(
        "select table_id from gen_table where table_name = %s", (table_name,)
    )
    assert len(rows) == 2
    assert (
        db.query_one(
            "select count(*) as c from gen_table_column where table_id in "
            "(select table_id from gen_table where table_name = %s)",
            (table_name,),
        )["c"]
        == 8
    )

    # 按表名查询走 selectOne，命中两条记录后抛异常
    download = client.download_gen_code(token, table_name).json()
    assert download["code"] == 500
    assert "数据处理失败" in download["msg"]


@allure.story("导入表")
@allure.title("导入不存在的表返回成功但没有任何配置（F-16）")
def test_import_unknown_table_is_silent_success(client, token, db):
    missing = f"auto_missing_{uuid.uuid4().hex[:6]}"
    body = client.import_gen_tables(token, missing).json()
    assert body["code"] == 200
    assert (
        db.query_one(
            "select count(*) as c from gen_table where table_name = %s", (missing,)
        )["c"]
        == 0
    )


@allure.story("权限")
@allure.title("无代码生成权限不能查看或操作生成配置")
def test_gen_permissions(client, restricted_token):
    calls = [
        ("list", lambda: client.list_gen_tables(restricted_token)),
        ("dbList", lambda: client.gen_db_tables(restricted_token)),
        ("column", lambda: client.gen_table_columns(restricted_token, 1)),
        ("import", lambda: client.import_gen_tables(restricted_token, "sys_user")),
        (
            "update",
            # @Validated 在参数绑定阶段就执行，比权限校验更早；
            # 请求体不合法会先拿到 500，测不到 403，这里给一份能通过校验的体
            lambda: client.update_gen_table(
                restricted_token,
                {
                    "tableName": "sys_user",
                    "tableComment": "用户信息",
                    "className": "SysUser",
                    "packageName": "com.ruoyi.system",
                    "moduleName": "system",
                    "businessName": "user",
                    "functionName": "用户信息",
                    "functionAuthor": "ruoyi",
                    "columns": [],
                },
            ),
        ),
        ("delete", lambda: client.delete_gen_tables(restricted_token, "1")),
        ("preview", lambda: client.preview_gen_code(restricted_token, 1)),
        ("download", lambda: client.download_gen_code(restricted_token, "sys_user")),
        ("batch", lambda: client.batch_gen_code(restricted_token, "sys_user")),
    ]
    for name, call in calls:
        body = call().json()
        assert body["code"] == 403, f"{name} 应返回 403：{body}"
        assert "没有权限" in body["msg"]
