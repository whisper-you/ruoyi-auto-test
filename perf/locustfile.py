"""若依后端的性能测试场景（Locust）。

跑法（本机需已起后端，且能直连 Redis 读验证码）：

    .\\.venv\\Scripts\\locust.exe -f perf/locustfile.py --headless -u 20 -r 5 -t 60s
    .\\scripts\\run-perf.ps1              # 同上，顺带出 HTML/CSV 报告

场景怎么定的
------------
按「一个管理员在后台干一分钟活」建模，不拿单接口刷总量：打开用户管理页要连发
列表 + 部门树 + 角色下拉三个请求，所以这三个算一个任务。配比按真实使用频度给：
用户管理 > 字典下拉 > 搜索 > 刷新首页 > 角色管理 > 监控页。写接口一律不压——
压测造出来的用户/角色要清理，而且并发新增会撞上 F-22（唯一性只在应用层查），
测出来的数字既脏又难解释。

登录不绕过验证码：和接口层一样从 Redis 的 `captcha_codes:<uuid>` 读答案，
这样压的是完整链路（含 BCrypt 校验）。

`/monitor/server` 单独打了 `monitor` 标签：它服务端固定 sleep 1 秒采样 CPU
（`Server.java` 的 `OSHI_WAIT_SECOND`），单次实测 ~1.05 秒，会把整体 P95 顶到
一千多毫秒。想看纯业务读路径就 `--exclude-tags monitor`。
"""

from __future__ import annotations

import os
import random

import redis
import requests
from locust import HttpUser, between, events, tag, task

BASE_URL = os.getenv("RUOYI_BASE_URL", "http://localhost:8080")
USERNAME = os.getenv("RUOYI_USERNAME", "admin")
PASSWORD = os.getenv("RUOYI_PASSWORD", "admin123")

REDIS_HOST = os.getenv("REDIS_HOST", "127.0.0.1")
REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))
REDIS_DB = int(os.getenv("REDIS_DB", "0"))
CAPTCHA_KEY = "captcha_codes:"

# 思考时间：0 会让压测变成「无限并发」，测出来的 TPS 没有业务含义
WAIT_MIN = float(os.getenv("PERF_WAIT_MIN", "0.5"))
WAIT_MAX = float(os.getenv("PERF_WAIT_MAX", "1.5"))

# 判定阈值。默认值按本机基线留了余量：读接口单机 20 并发下 P95 在 20 ms 以内，
# 整体 P95 被 /monitor/server 的 1 秒采样主导。换环境请先跑一轮看数，再收紧。
MAX_FAIL_RATIO = float(os.getenv("PERF_MAX_FAIL_RATIO", "0.01"))
MAX_P95_MS = int(os.getenv("PERF_MAX_P95_MS", "1500"))
MAX_USER_LIST_P95_MS = int(os.getenv("PERF_MAX_USER_LIST_P95_MS", "300"))

DICT_TYPES = ("sys_user_sex", "sys_normal_disable", "sys_yes_no")
SEARCH_TERMS = ("ad", "ry", "test")

_redis = redis.Redis(host=REDIS_HOST, port=REDIS_PORT, db=REDIS_DB, decode_responses=True)


def _json_or_none(resp) -> dict | None:
    try:
        data = resp.json()
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def _captcha_answer(uuid: str) -> str:
    answer = _redis.get(CAPTCHA_KEY + uuid)
    if not answer:
        raise RuntimeError(f"Redis 里没有 {CAPTCHA_KEY}{uuid}，压测机必须能直连若依的 Redis")
    return answer.strip('"')


class RuoYiAdmin(HttpUser):
    """一个虚拟用户 = 一个已登录的管理员会话。"""

    host = BASE_URL
    wait_time = between(WAIT_MIN, WAIT_MAX)

    token: str | None = None

    # ---------- 认证 ----------

    def on_start(self) -> None:
        self._login()

    def on_stop(self) -> None:
        # 收尾退出，别在 Redis 里留下一堆 login_tokens；不计入统计（不是业务流量）
        if not self.token:
            return
        try:
            requests.post(
                f"{BASE_URL}/logout",
                headers={"Authorization": f"Bearer {self.token}"},
                timeout=5,
            )
        except requests.RequestException:
            pass

    def _login(self) -> None:
        with self.client.get("/captchaImage", name="/captchaImage", catch_response=True) as resp:
            body = _json_or_none(resp)
            if resp.status_code != 200 or not body or not body.get("uuid"):
                resp.failure(f"验证码接口异常：HTTP {resp.status_code} {resp.text[:80]}")
                raise RuntimeError("登录前置失败")
            resp.success()
            uuid = body["uuid"]

        with self.client.post(
            "/login",
            json={"username": USERNAME, "password": PASSWORD, "code": _captcha_answer(uuid), "uuid": uuid},
            name="/login",
            catch_response=True,
        ) as resp:
            body = _json_or_none(resp)
            if resp.status_code != 200 or not body or not body.get("token"):
                msg = (body or {}).get("msg") or resp.text[:80]
                resp.failure(f"登录失败：HTTP {resp.status_code} {msg}")
                raise RuntimeError("登录失败")
            resp.success()
            self.token = body["token"]

    # ---------- 请求封装 ----------

    def _get(self, path: str, name: str, params: dict | None = None) -> None:
        expired = False
        headers = {"Authorization": f"Bearer {self.token}"} if self.token else {}
        with self.client.get(
            path, params=params, headers=headers, name=name, catch_response=True
        ) as resp:
            if resp.status_code == 401:
                # token 有效期 30 分钟，长压会碰到；记一次失败并重新登录
                resp.failure("HTTP 401，token 已失效")
                expired = True
            else:
                body = _json_or_none(resp)
                if resp.status_code != 200:
                    resp.failure(f"HTTP {resp.status_code} {resp.text[:80]}")
                elif body is None:
                    resp.failure(f"响应不是 JSON：{resp.text[:80]}")
                elif body.get("code") != 200:
                    resp.failure(f"业务 code={body.get('code')} msg={body.get('msg')}")
                else:
                    resp.success()
        if expired:
            self._login()

    # ---------- 业务场景 ----------

    @tag("user")
    @task(5)
    def user_page(self) -> None:
        """打开用户管理页：列表 + 部门树 + 角色下拉，三个请求一起发。"""
        self._get("/system/user/list", "/system/user/list", {"pageNum": 1, "pageSize": 10})
        self._get("/system/dept/list", "/system/dept/list")
        self._get("/system/role/list", "/system/role/list", {"pageNum": 1, "pageSize": 10})

    @tag("user")
    @task(2)
    def search_user(self) -> None:
        """按用户名搜索：`user_name like`，比翻第二页更吃数据库。"""
        self._get(
            "/system/user/list",
            "/system/user/list?userName=",
            {"pageNum": 1, "pageSize": 10, "userName": random.choice(SEARCH_TERMS)},
        )

    @tag("dict")
    @task(3)
    def dict_options(self) -> None:
        """字典下拉，几乎每个表单都要。"""
        self._get(
            f"/system/dict/data/type/{random.choice(DICT_TYPES)}",
            "/system/dict/data/type/[dictType]",
        )

    @tag("home")
    @task(1)
    def home(self) -> None:
        """刷新首页：getInfo 带出权限，getRouters 每次重新拼菜单树。"""
        self._get("/getInfo", "/getInfo")
        self._get("/getRouters", "/getRouters")

    @tag("role")
    @task(1)
    def role_page(self) -> None:
        self._get("/system/role/list", "/system/role/list", {"pageNum": 1, "pageSize": 10})

    @tag("monitor")
    @task(1)
    def monitor_page(self) -> None:
        """监控页。服务端 sleep 1 秒采样 CPU，是这套接口里唯一的长请求。"""
        self._get("/monitor/server", "/monitor/server")


# ---------- 指标判定 ----------


def _p95(entry) -> float:
    if entry is None or entry.num_requests == 0:
        return 0.0
    return entry.get_response_time_percentile(0.95) or 0.0


@events.test_start.add_listener
def _announce(environment, **kwargs) -> None:
    print(
        f"[场景] 目标 {BASE_URL}，账号 {USERNAME}，思考时间 {WAIT_MIN}~{WAIT_MAX}s；"
        f"任务权重 用户页5 / 字典3 / 搜索2 / 首页1 / 角色1 / 监控1（只读，不含写接口）"
    )


@events.quitting.add_listener
def _judge(environment, **kwargs) -> None:
    """把结果和阈值放在一起判，返回码非 0 就能直接接进 CI。"""
    total = environment.stats.total
    if total.num_requests == 0:
        print("[判定] 没有发出任何请求 —— 环境没起来或登录失败")
        environment.process_exit_code = 1
        return

    user_list = next(
        (
            entry
            for entry in environment.stats.entries.values()
            if entry.method == "GET" and entry.name == "/system/user/list"
        ),
        None,
    )
    p95_all = _p95(total)
    p95_user = _p95(user_list)

    checks = [
        (total.fail_ratio <= MAX_FAIL_RATIO, f"失败率 {total.fail_ratio:.2%} ≤ {MAX_FAIL_RATIO:.2%}"),
        (p95_all <= MAX_P95_MS, f"整体 P95 {p95_all:.0f} ms ≤ {MAX_P95_MS} ms"),
        (p95_user <= MAX_USER_LIST_P95_MS, f"/system/user/list P95 {p95_user:.0f} ms ≤ {MAX_USER_LIST_P95_MS} ms"),
    ]
    print(
        f"[判定] 请求 {total.num_requests}，失败 {total.num_failures}，"
        f"吞吐 {total.current_rps:.1f} req/s，平均 {total.avg_response_time:.0f} ms"
    )
    for passed, text in checks:
        print(f"[判定] {'PASS' if passed else 'FAIL'} {text}")
    passed_all = all(ok for ok, _ in checks)
    print(f"[判定] {'通过' if passed_all else '未通过'}")
    environment.process_exit_code = 0 if passed_all else 1
