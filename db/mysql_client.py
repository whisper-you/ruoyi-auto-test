"""直连 ry-vue 库做数据校验。

接口测试断言「返回体」只能证明服务端说成功，直连数据库才能证明数据真的落库。
"""
from __future__ import annotations

from typing import Any, Iterable

import pymysql


class MySQLClient:
    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 3306,
        user: str = "root",
        password: str = "123456",
        database: str = "ry-vue",
        charset: str = "utf8mb4",
    ):
        self.conn = pymysql.connect(
            host=host,
            port=port,
            user=user,
            password=password,
            database=database,
            charset=charset,
            cursorclass=pymysql.cursors.DictCursor,
            autocommit=True,
        )

    def query_one(self, sql: str, args: Iterable[Any] | None = None) -> dict[str, Any] | None:
        with self.conn.cursor() as cur:
            cur.execute(sql, args)
            return cur.fetchone()

    def query_all(self, sql: str, args: Iterable[Any] | None = None) -> list[dict[str, Any]]:
        with self.conn.cursor() as cur:
            cur.execute(sql, args)
            return list(cur.fetchall())

    def execute(self, sql: str, args: Iterable[Any] | None = None) -> int:
        with self.conn.cursor() as cur:
            return cur.execute(sql, args)

    def close(self) -> None:
        self.conn.close()
