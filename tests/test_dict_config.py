"""字典与参数：写操作落库，并验证 Redis 缓存随之刷新。

若依把字典和参数缓存在 Redis 的 `sys_dict:<type>`、`sys_config:<key>`：
字典数据增删改会重写缓存，字典类型删除会清缓存；参数增改会立即写缓存，
内置参数（config_type='Y'）不允许删除。这些正是只读用例看不出来的地方。
"""
import uuid
from typing import Any

import allure
import pytest

pytestmark = [
    pytest.mark.api,
    pytest.mark.system,
    allure.epic("若依系统管理"),
    allure.feature("字典与参数"),
]

DICT_KEY = "sys_dict:"
CONFIG_KEY = "sys_config:"


def _dict_type_payload(**overrides: Any) -> dict[str, Any]:
    suffix = uuid.uuid4().hex[:6]
    payload = {
        "dictName": f"自动字典_{suffix}",
        "dictType": f"auto_dict_{suffix}",
        "status": "0",
        "remark": "pytest 自动创建",
    }
    payload.update(overrides)
    return payload


def _dict_data_payload(
    dict_type: str, value: str, label: str, **overrides: Any
) -> dict[str, Any]:
    payload = {
        "dictSort": 1,
        "dictLabel": label,
        "dictValue": value,
        "dictType": dict_type,
        "cssClass": "",
        "listClass": "default",
        "isDefault": "N",
        "status": "0",
        "remark": "pytest 自动创建",
    }
    payload.update(overrides)
    return payload


def _config_payload(config_type: str = "N", **overrides: Any) -> dict[str, Any]:
    suffix = uuid.uuid4().hex[:6]
    payload = {
        "configName": f"自动参数_{suffix}",
        "configKey": f"auto.config.{suffix}",
        "configValue": f"值_{suffix}",
        "configType": config_type,
        "remark": "pytest 自动创建",
    }
    payload.update(overrides)
    return payload


@pytest.fixture
def dict_type_factory(client, token, db, redis_client):
    """创建字典类型，teardown 删数据、删类型、清缓存键。"""
    created: list[dict[str, Any]] = []

    def create(**overrides: Any) -> dict[str, Any]:
        payload = _dict_type_payload(**overrides)
        resp = client.create_dict_type(token, payload)
        assert resp.json().get("code") == 200, f"创建字典类型失败：{resp.text}"
        row = db.query_one(
            "select dict_id from sys_dict_type where dict_type = %s", (payload["dictType"],)
        )
        assert row, "接口返回成功但库里查不到字典类型"
        entry = {**payload, "dictId": row["dict_id"]}
        created.append(entry)
        return entry

    yield create

    for entry in created:
        db.execute("delete from sys_dict_data where dict_type = %s", (entry["dictType"],))
        db.execute("delete from sys_dict_type where dict_type = %s", (entry["dictType"],))
        redis_client.delete(f"{DICT_KEY}{entry['dictType']}")


@pytest.fixture
def dict_data_factory(client, token, db, redis_client):
    """创建字典数据，teardown 按 dictCode 物理删除并清对应缓存键。"""
    created: list[dict[str, Any]] = []

    def create(
        dict_type: str, value: str, label: str, **overrides: Any
    ) -> dict[str, Any]:
        payload = _dict_data_payload(dict_type, value, label, **overrides)
        resp = client.create_dict_data(token, payload)
        assert resp.json().get("code") == 200, f"创建字典数据失败：{resp.text}"
        row = db.query_one(
            "select dict_code from sys_dict_data where dict_type = %s and dict_value = %s",
            (dict_type, value),
        )
        assert row, "接口返回成功但库里查不到字典数据"
        entry = {**payload, "dictCode": row["dict_code"]}
        created.append(entry)
        return entry

    yield create

    for entry in created:
        db.execute("delete from sys_dict_data where dict_code = %s", (entry["dictCode"],))
        redis_client.delete(f"{DICT_KEY}{entry['dictType']}")


@pytest.fixture
def config_factory(client, token, db, redis_client):
    """创建参数，teardown 直接 SQL 删除（内置参数走接口删不掉）并清缓存键。"""
    created: list[dict[str, Any]] = []

    def create(config_type: str = "N", **overrides: Any) -> dict[str, Any]:
        payload = _config_payload(config_type, **overrides)
        resp = client.create_config(token, payload)
        assert resp.json().get("code") == 200, f"创建参数失败：{resp.text}"
        row = db.query_one(
            "select config_id from sys_config where config_key = %s",
            (payload["configKey"],),
        )
        assert row, "接口返回成功但库里查不到参数"
        entry = {**payload, "configId": row["config_id"]}
        created.append(entry)
        return entry

    yield create

    for entry in created:
        db.execute("delete from sys_config where config_id = %s", (entry["configId"],))
        redis_client.delete(f"{CONFIG_KEY}{entry['configKey']}")


@allure.story("字典数据")
@allure.title("新增字典数据后接口与 Redis 缓存都能查到")
def test_create_dict_data_writes_cache(client, token, db, redis_client, dict_type_factory, dict_data_factory):
    dict_type = dict_type_factory()
    dict_data_factory(dict_type["dictType"], "1", "启用中")

    body = client.dict_data(token, dict_type["dictType"]).json()
    assert body["code"] == 200
    assert [item["dictValue"] for item in body["data"]] == ["1"]

    cached = redis_client.get(f"{DICT_KEY}{dict_type['dictType']}")
    assert cached and "启用中" in cached


@allure.story("字典类型")
@allure.title("字典类型重复被拒绝")
def test_duplicate_dict_type_rejected(client, token, db, dict_type_factory):
    existing = dict_type_factory()

    body = client.create_dict_type(
        token, _dict_type_payload(dictType=existing["dictType"])
    ).json()
    assert body["code"] == 500
    assert "字典类型已存在" in body["msg"]
    assert (
        db.query_one(
            "select count(*) as c from sys_dict_type where dict_type = %s",
            (existing["dictType"],),
        )["c"]
        == 1
    )


@allure.story("字典类型")
@allure.title("有字典数据的类型不能删除")
def test_delete_dict_type_with_data_rejected(client, token, db, dict_type_factory, dict_data_factory):
    dict_type = dict_type_factory()
    dict_data_factory(dict_type["dictType"], "1", "启用中")

    body = client.delete_dict_types(token, str(dict_type["dictId"])).json()
    assert body["code"] == 500
    assert "已分配,不能删除" in body["msg"]
    assert (
        db.query_one(
            "select count(*) as c from sys_dict_type where dict_type = %s",
            (dict_type["dictType"],),
        )["c"]
        == 1
    )


@allure.story("字典数据")
@allure.title("同类型字典值唯一，不同类型可复用")
def test_dict_value_unique_within_type(
    client, token, db, dict_type_factory, dict_data_factory
):
    first = dict_type_factory()
    second = dict_type_factory()
    dict_data_factory(first["dictType"], "1", "启用中")

    duplicate = client.create_dict_data(
        token, _dict_data_payload(first["dictType"], "1", "重复值")
    ).json()
    assert duplicate["code"] == 500
    assert "字典值在该字典类型内已存在" in duplicate["msg"]

    dict_data_factory(second["dictType"], "1", "另一个类型")
    assert (
        db.query_one(
            "select count(*) as c from sys_dict_data where dict_value = '1' "
            "and dict_type in (%s, %s)",
            (first["dictType"], second["dictType"]),
        )["c"]
        == 2
    )


@allure.story("字典数据")
@allure.title("停用字典数据后接口与缓存都不再返回")
def test_disabled_dict_data_dropped_from_cache(
    client, token, redis_client, dict_type_factory, dict_data_factory
):
    dict_type = dict_type_factory()
    data = dict_data_factory(dict_type["dictType"], "1", "启用中")

    body = client.update_dict_data(token, {**data, "status": "1"}).json()
    assert body["code"] == 200

    values = [
        item["dictValue"]
        for item in client.dict_data(token, dict_type["dictType"]).json()["data"]
    ]
    assert values == []
    cached = redis_client.get(f"{DICT_KEY}{dict_type['dictType']}")
    assert cached and "启用中" not in cached


@allure.story("字典数据")
@allure.title("删除字典数据后接口与缓存同步移除")
def test_delete_dict_data_updates_cache(
    client, token, db, redis_client, dict_type_factory, dict_data_factory
):
    dict_type = dict_type_factory()
    data = dict_data_factory(dict_type["dictType"], "1", "启用中")

    assert client.delete_dict_data(token, str(data["dictCode"])).json()["code"] == 200
    assert (
        db.query_one(
            "select count(*) as c from sys_dict_data where dict_code = %s",
            (data["dictCode"],),
        )["c"]
        == 0
    )
    assert client.dict_data(token, dict_type["dictType"]).json()["data"] == []
    cached = redis_client.get(f"{DICT_KEY}{dict_type['dictType']}")
    assert cached and "启用中" not in cached


@allure.story("参数")
@allure.title("新增与修改参数会立即刷新 Redis 缓存")
def test_config_write_refreshes_cache(client, token, db, redis_client, config_factory):
    config = config_factory()
    cached = redis_client.get(f"{CONFIG_KEY}{config['configKey']}")
    assert cached and config["configValue"] in cached

    new_value = "修改后的值"
    body = client.update_config(
        token, {**config, "configValue": new_value}
    ).json()
    assert body["code"] == 200

    assert client.config_by_key(token, config["configKey"]).json()["msg"] == new_value
    cached = redis_client.get(f"{CONFIG_KEY}{config['configKey']}")
    assert cached and new_value in cached
    assert (
        db.query_one(
            "select config_value from sys_config where config_id = %s",
            (config["configId"],),
        )["config_value"]
        == new_value
    )


@allure.story("参数")
@allure.title("内置参数不能删除")
def test_builtin_config_cannot_be_deleted(client, token, db, config_factory):
    config = config_factory(config_type="Y")

    body = client.delete_configs(token, str(config["configId"])).json()
    assert body["code"] == 500
    assert "内置参数" in body["msg"] and "不能删除" in body["msg"]
    assert (
        db.query_one(
            "select count(*) as c from sys_config where config_id = %s",
            (config["configId"],),
        )["c"]
        == 1
    )


@allure.story("参数")
@allure.title("刷新参数缓存会从数据库重载")
def test_refresh_config_cache_reloads_from_db(
    client, token, redis_client, config_factory
):
    config = config_factory()
    key = f"{CONFIG_KEY}{config['configKey']}"
    redis_client.set(key, "旧值")

    body = client.refresh_config_cache(token).json()
    assert body["code"] == 200

    cached = redis_client.get(key)
    assert cached and config["configValue"] in cached and "旧值" not in cached


@allure.story("参数")
@allure.title("configKey 接口把值放在 msg 而不是 data，且与库里一致（F-04）")
def test_config_value_by_key_returns_msg(client, token, db):
    """从只读接口搬到这里的唯一一条：验证接口契约与库中数据。

    若依这里走的是 success(String msg) 重载，`data` 是空的；前端
    `useDict`/配置读取都依赖这个字段位置，加字段或改结构都会让页面静默取空。
    """
    body = client.config_by_key(token, "sys.account.captchaEnabled").json()
    assert body["code"] == 200
    assert "data" not in body or body["data"] is None
    row = db.query_one(
        "select config_value from sys_config where config_key = %s",
        ("sys.account.captchaEnabled",),
    )
    assert body["msg"] == row["config_value"]
