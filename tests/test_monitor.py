"""监控页：Redis 缓存概览/键值/清理与服务器信息。

缓存监控直接操作 Redis：清理单个键用 sys_config 里的种子参数验证，清理后
再调参数接口会从库里重新加载（自愈）；按前缀清理用自定义命名空间，避免误删。
clearCacheAll 会清空整个 Redis（含 token/验证码），用例不主动调用。
"""
import json
import uuid

import allure
import pytest

pytestmark = [
    pytest.mark.api,
    pytest.mark.system,
    allure.epic("若依系统管理"),
    allure.feature("监控"),
]

CACHE_PREFIXES = {
    "login_tokens:",
    "captcha_codes:",
    "sys_config:",
    "sys_dict:",
    "repeat_submit:",
    "rate_limit:",
    "pwd_err_cnt:",
}


@allure.story("缓存概览")
@allure.title("缓存监控返回 Redis 信息、键数量与命令统计")
def test_cache_info(client, token):
    body = client.get_cache_info(token).json()
    assert body["code"] == 200

    data = body["data"]
    info = data["info"]
    assert any(key.startswith("redis_version") for key in info)
    assert isinstance(data["dbSize"], int)

    stats = data["commandStats"]
    assert stats, "命令统计为空"
    for item in stats:
        assert item["name"]
        assert item["value"].isdigit()


@allure.story("缓存概览")
@allure.title("缓存名称列表返回七个内置命名空间")
def test_cache_names(client, token):
    body = client.get_cache_names(token).json()
    assert body["code"] == 200

    items = body["data"]
    assert {item["cacheName"] for item in items} == CACHE_PREFIXES
    for item in items:
        assert item["remark"]


@allure.story("缓存键值")
@allure.title("按前缀查键并读取缓存值，与数据库一致")
def test_cache_keys_and_value(client, token, db):
    config_key = "sys.user.initPassword"
    cache_key = f"sys_config:{config_key}"
    expected = db.query_one(
        "select config_value from sys_config where config_key = %s", (config_key,)
    )["config_value"]

    keys = client.get_cache_keys(token, "sys_config:").json()
    assert keys["code"] == 200
    assert cache_key in keys["data"]

    value = client.get_cache_value(token, "sys_config:", cache_key).json()
    assert value["code"] == 200
    # 回显时 SysCache 会去掉名字里的冒号，并把 cacheKey 里的前缀剥掉；
    # cacheValue 是 Redis 里的原始序列化文本（字符串带引号），需要反序列化再比
    assert value["data"]["cacheName"] == "sys_config"
    assert value["data"]["cacheKey"] == config_key
    assert json.loads(value["data"]["cacheValue"]) == expected


@allure.story("缓存清理")
@allure.title("删除单个缓存键后，参数接口从库重载并写回缓存")
def test_clear_cache_key_reloads_from_db(client, token, db, redis_client):
    config_key = "sys.user.initPassword"
    cache_key = f"sys_config:{config_key}"
    expected = db.query_one(
        "select config_value from sys_config where config_key = %s", (config_key,)
    )["config_value"]

    # 先确保缓存存在，再删
    client.config_by_key(token, config_key)
    assert redis_client.get(cache_key)

    body = client.clear_cache_key(token, cache_key).json()
    assert body["code"] == 200
    assert redis_client.get(cache_key) is None

    again = client.config_by_key(token, config_key).json()
    assert again["code"] == 200
    # 配置值放在 msg 字段，这是若依的契约（F-04）
    assert again["msg"].strip('"') == expected
    assert redis_client.get(cache_key).strip('"') == expected


@allure.story("缓存清理")
@allure.title("按前缀清理自定义命名空间下的所有键")
def test_clear_cache_name(client, token, redis_client):
    prefix = f"auto_cache_{uuid.uuid4().hex[:6]}:"
    keys = [f"{prefix}a", f"{prefix}b"]
    for key in keys:
        redis_client.set(key, "pytest")

    try:
        listing = client.get_cache_keys(token, prefix).json()
        assert listing["code"] == 200
        assert sorted(listing["data"]) == keys

        body = client.clear_cache_name(token, prefix).json()
        assert body["code"] == 200
        assert redis_client.get(keys[0]) is None
        assert redis_client.get(keys[1]) is None
    finally:
        redis_client.delete(*keys)


@allure.story("服务器监控")
@allure.title("服务器监控返回 CPU、内存、JVM、系统与磁盘信息")
def test_server_info(client, token):
    body = client.get_server_info(token).json()
    assert body["code"] == 200

    data = body["data"]
    for field in ("cpu", "mem", "jvm", "sys", "sysFiles"):
        assert field in data, f"缺少字段 {field}"

    assert data["cpu"]["cpuNum"] >= 1
    assert data["mem"]["total"] > 0
    assert data["jvm"]["version"]
    assert data["sys"]["osName"]
    assert isinstance(data["sysFiles"], list)
    for item in data["sysFiles"]:
        assert item["dirName"]
        assert item["sysTypeName"]


@allure.story("权限")
@allure.title("无监控权限不能查看缓存或服务器信息")
def test_monitor_permissions(client, token, restricted_token):
    calls = [
        ("cache", lambda: client.get_cache_info(restricted_token)),
        ("cacheNames", lambda: client.get_cache_names(restricted_token)),
        ("cacheKeys", lambda: client.get_cache_keys(restricted_token, "sys_config:")),
        (
            "cacheValue",
            lambda: client.get_cache_value(
                restricted_token, "sys_config:", "sys_config:sys.user.initPassword"
            ),
        ),
        (
            "clearKey",
            lambda: client.clear_cache_key(restricted_token, "auto_cache_x:a"),
        ),
        (
            "clearName",
            lambda: client.clear_cache_name(restricted_token, "auto_cache_x:"),
        ),
        ("server", lambda: client.get_server_info(restricted_token)),
    ]
    for name, call in calls:
        body = call().json()
        assert body["code"] == 403, f"{name} 应返回 403：{body}"
        assert "没有权限" in body["msg"]
