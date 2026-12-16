"""把「接口响应长什么样」写成 JSON Schema，再拿真实响应去校验。

和 tests/ 里已有的断言是两回事：

- 已有断言盯的是**值**——「这个字段等于这个值」；接口新增字段、把 int 改成
  string，只要原字段还在、值还对，用例就不会红。
- 这里盯的是**结构**——响应不符合约定就红，不依赖具体数据。

严格程度是分层的，这是有意的取舍：

- 信封层（`code`/`msg`/`data`/`rows`/`total`）用 `additionalProperties: false`
  锁死。前端解包逻辑只认这几个键，多一个少一个都该被注意到。
- 实体层（user/role/dept/post/dictData）故意宽松（`additionalProperties: true`）。
  后端给用户加个备注字段是常态，不该让契约测试红；但必需字段消失、字段类型
  从 int 变成 string 会红——这才是真正会把前端打挂的改动。
- 路由（route）和监控（server）这类结构固定的 VO，键集本身就是契约，
  所以整棵树也用 `additionalProperties: false`。

schema 之间靠 `$ref` 复用（`defs.json#/$defs/user`），由 `referencing.Registry`
按每个文件的 `$id` 解析——不靠文件系统路径，跨文件引用才有意义。
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012

SCHEMA_DIR = Path(__file__).with_name("schemas")
DRAFT_URL = "https://json-schema.org/draft/2020-12/schema"


@lru_cache(maxsize=1)
def _store() -> tuple[dict[str, dict[str, Any]], Registry]:
    """加载 contracts/schemas 下的全部 schema：名字 → schema，外加一个共享 registry。"""
    schemas: dict[str, dict[str, Any]] = {}
    resources: list[tuple[str, Resource]] = []

    for path in sorted(SCHEMA_DIR.glob("*.json")):
        schema = json.loads(path.read_text(encoding="utf-8"))
        if schema.get("$schema") != DRAFT_URL:
            raise ValueError(f"{path.name} 缺 $schema 或版本不是 Draft 2020-12")
        if "$id" not in schema:
            raise ValueError(f"{path.name} 缺 $id，无法被其它 schema 引用")
        # 只校验 schema 自身合法，不解析跨文件 $ref
        Draft202012Validator.check_schema(schema)
        schemas[path.stem] = schema
        resources.append(
            (schema["$id"], Resource.from_contents(schema, default_specification=DRAFT202012))
        )

    return schemas, Registry().with_resources(resources)


def names() -> list[str]:
    """全部契约名（即 schema 文件名去掉 .json）。"""
    return sorted(_store()[0])


def schema(name: str) -> dict[str, Any]:
    try:
        return _store()[0][name]
    except KeyError:
        raise KeyError(f"没有名为 {name} 的契约，可选：{', '.join(names())}") from None


@lru_cache(maxsize=None)
def validator(name: str) -> Draft202012Validator:
    return Draft202012Validator(schema(name), registry=_store()[1])


def errors(payload: Any, name: str) -> list[str]:
    """返回全部不符项，形如 ``rows/0/userId: '1' is not of type 'integer'``。

    一次列全而不是遇错就停：排查时想知道的是「一共错了几处」，不是第一处。
    """
    found = sorted(
        validator(name).iter_errors(payload),
        key=lambda e: [str(p) for p in e.absolute_path],
    )
    return [f"{'/'.join(map(str, e.absolute_path)) or '<root>'}: {e.message}" for e in found]


def assert_contract(payload: Any, name: str) -> None:
    found = errors(payload, name)
    if found:
        detail = "\n  ".join(found[:20])
        more = f"\n  ……另有 {len(found) - 20} 处" if len(found) > 20 else ""
        raise AssertionError(f"响应不符合 {name} 契约，共 {len(found)} 处：\n  {detail}{more}")
