"""共享 fixture：API 客户端、登录 token、MySQL 直连、用户数据工厂。

所有连接参数都支持环境变量覆盖，本机默认值对应 docker 起的若依环境。
"""
from __future__ import annotations

import os
import platform
import uuid
from importlib.metadata import version
from pathlib import Path
from typing import Any, Callable, Iterator

import pytest
import redis

from client.ruoyi_client import RuoYiClient
from db.mysql_client import MySQLClient

BASE_URL = os.getenv("RUOYI_BASE_URL", "http://localhost:8080")
ADMIN_USERNAME = os.getenv("RUOYI_USERNAME", "admin")
ADMIN_PASSWORD = os.getenv("RUOYI_PASSWORD", "admin123")

MYSQL_HOST = os.getenv("MYSQL_HOST", "127.0.0.1")
MYSQL_PORT = int(os.getenv("MYSQL_PORT", "3306"))
MYSQL_USER = os.getenv("MYSQL_USER", "root")
MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD", "123456")
MYSQL_DATABASE = os.getenv("MYSQL_DATABASE", "ry-vue")

REDIS_HOST = os.getenv("REDIS_HOST", "127.0.0.1")
REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))
REDIS_DB = int(os.getenv("REDIS_DB", "0"))


def pytest_sessionstart(session):
    """有 --alluredir 时，顺手写入报告的环境信息。"""
    allure_dir = getattr(session.config.option, "allure_report_dir", None)
    if not allure_dir:
        return

    out_dir = Path(allure_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    lines = [
        f"OS={platform.platform()}",
        f"Python={platform.python_version()}",
        f"pytest={version('pytest')}",
        f"requests={version('requests')}",
        f"API_BASE_URL={BASE_URL}",
        f"MySQL={MYSQL_HOST}:{MYSQL_PORT}/{MYSQL_DATABASE}",
        f"Redis={REDIS_HOST}:{REDIS_PORT}",
    ]
    (out_dir / "environment.properties").write_text("\n".join(lines) + "\n", encoding="utf-8")


@pytest.fixture(scope="session")
def redis_client() -> Iterator[redis.Redis]:
    r = redis.Redis(host=REDIS_HOST, port=REDIS_PORT, db=REDIS_DB, decode_responses=True)
    yield r
    r.close()


def _captcha_reader(redis_client: redis.Redis) -> Callable[[str], str]:
    """从 Redis 读验证码答案：若依把算术结果写进 captcha_codes:<uuid>。

    值经 JSON 序列化写入，形如 "14"（带引号），需要去掉。
    """

    def read(uuid_str: str) -> str:
        value = redis_client.get(f"captcha_codes:{uuid_str}")
        assert value, f"Redis 中找不到验证码 captcha_codes:{uuid_str}"
        return value.strip('"')

    return read


@pytest.fixture(scope="session")
def client(redis_client: redis.Redis) -> Iterator[RuoYiClient]:
    c = RuoYiClient(BASE_URL, _captcha_reader(redis_client))
    yield c
    c.close()


@pytest.fixture(scope="session", autouse=True)
def clear_login_retry(redis_client: redis.Redis) -> None:
    """清掉 admin 的密码错误计数。

    若依同一账号连续 5 次密码错误会锁 10 分钟（user.password.maxRetryCount），
    负向用例多跑几次就会把 admin 锁死，所以会话开始时先清零。
    """
    redis_client.delete(f"pwd_err_cnt:{ADMIN_USERNAME}")


@pytest.fixture(scope="session")
def token(client: RuoYiClient) -> str:
    """整个会话登录一次，复用 token（有效期 30 分钟，够一次全量跑完）。"""
    resp = client.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    body = resp.json()
    assert body.get("code") == 200 and body.get("token"), f"登录失败：{resp.text}"
    return body["token"]


@pytest.fixture(scope="session")
def db() -> Iterator[MySQLClient]:
    conn = MySQLClient(MYSQL_HOST, MYSQL_PORT, MYSQL_USER, MYSQL_PASSWORD, MYSQL_DATABASE)
    yield conn
    conn.close()


# 若依的 ruoyi.profile，上传文件落在它下面；本机没有 D 盘时可用
# `subst D: <目录>` 临时映射，CI 的 Linux 会把它当成相对路径。
UPLOAD_PROFILE = os.getenv("RUOYI_PROFILE", "D:/ruoyi/uploadPath")


def upload_path(file_name: str) -> Path:
    """把接口返回的 `/profile/...` 映射成服务器上的真实路径。"""
    relative = file_name.split("/profile", 1)[-1].lstrip("/")
    return Path(UPLOAD_PROFILE) / relative


@pytest.fixture
def uploaded_files():
    """登记用例上传的文件，结束后从上传目录删除，避免残留占空间。"""
    paths: list[Path] = []

    def track(file_name: str) -> Path:
        path = upload_path(file_name)
        paths.append(path)
        return path

    yield track

    for path in paths:
        try:
            if path.is_file():
                path.unlink()
        except OSError:
            pass


RESIDUE_QUERIES = {
    "用户": r"select count(*) as c from sys_user where user_name like 'auto\_%'",
    "角色": r"select count(*) as c from sys_role where role_key like 'auto\_%'",
    "部门": r"select count(*) as c from sys_dept where dept_name like '测试部门\_%'",
    "岗位": r"select count(*) as c from sys_post where post_code like 'auto\_%'",
    "公告": "select count(*) as c from sys_notice where notice_title like '自动化%'",
    "定时任务": "select count(*) as c from sys_job where job_name like '自动化%'",
    "调度日志": "select count(*) as c from sys_job_log where job_name like '自动化%'",
    "字典类型": r"select count(*) as c from sys_dict_type where dict_type like 'auto\_%'",
    "参数": r"select count(*) as c from sys_config where config_key like 'auto\_%'",
    "生成配置": r"select count(*) as c from gen_table where table_name like 'auto\_%'",
    "临时业务表": (
        "select count(*) as c from information_schema.tables "
        r"where table_schema = database() and table_name like 'auto\_%'"
    ),
}


def collect_residue() -> list[str]:
    """按前缀扫描工厂产物，返回尚未清理的条目（空列表代表干净）。"""
    conn = MySQLClient(MYSQL_HOST, MYSQL_PORT, MYSQL_USER, MYSQL_PASSWORD, MYSQL_DATABASE)
    try:
        leftovers = []
        for name, sql in RESIDUE_QUERIES.items():
            count = conn.query_one(sql)["c"]
            if count:
                leftovers.append(f"{name}={count}")
    finally:
        conn.close()

    upload_root = Path(UPLOAD_PROFILE)
    if upload_root.exists():
        files = [path for path in upload_root.rglob("auto_*") if path.is_file()]
        if files:
            leftovers.append(f"上传文件={len(files)}")
    return leftovers


def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    """全量跑完后兜底校验：工厂创建的数据和上传文件都必须清干净。

    放在 sessionfinish 而不是 session fixture 里，是因为 xdist 每个 worker
    都会结束自己的会话——那时别的 worker 还在建数据，会把别人的中间态
    当成残留。这里只在主进程（没有 workerinput）跑一次。
    """
    if hasattr(session.config, "workerinput"):
        return

    leftovers = collect_residue()
    if not leftovers:
        return

    message = "测试数据未清理干净：" + "，".join(leftovers)
    reporter = session.config.pluginmanager.get_plugin("terminalreporter")
    if reporter is not None:
        reporter.write_line("")
        reporter.write_line("RESIDUE " + message, red=True)
    # 脏数据也算失败，避免 CI 绿灯掩盖问题
    session.exitstatus = pytest.ExitCode.TESTS_FAILED


def user_payload(**overrides: Any) -> dict[str, Any]:
    """一份合法的用户数据；账号带随机后缀，避免和历史数据撞车。

    手机号也必须随机：若依 3.9.3 的新增用户会校验手机号唯一，
    写死号码的话一个用例里建第二个账号就会 500。
    """
    suffix = uuid.uuid4().hex[:6]
    payload = {
        "userName": f"auto_{suffix}",
        "nickName": f"自动化_{suffix}",
        "password": "Auto@123456",
        "deptId": 100,
        "email": f"{suffix}@example.com",
        "phonenumber": f"138{uuid.uuid4().int % 10**8:08d}",
        "sex": "0",
        "status": "0",
        "roleIds": [],
        "postIds": [],
        "remark": "pytest 自动创建",
    }
    payload.update(overrides)
    return payload


def post_payload(**overrides: Any) -> dict[str, Any]:
    """一份合法的岗位数据；名称和编码都带随机后缀，避免撞唯一约束。"""
    suffix = uuid.uuid4().hex[:6]
    payload = {
        "postCode": f"auto_post_{suffix}",
        "postName": f"自动化岗位_{suffix}",
        "postSort": 99,
        "status": "0",
        "remark": "pytest 自动创建",
    }
    payload.update(overrides)
    return payload


def notice_payload(**overrides: Any) -> dict[str, Any]:
    """一份合法的通知公告；标题带随机后缀，列表查询不会串到种子数据。"""
    suffix = uuid.uuid4().hex[:6]
    payload = {
        "noticeTitle": f"自动化公告_{suffix}",
        "noticeType": "1",
        "noticeContent": f"<p>pytest 自动创建 {suffix}</p>",
        "status": "0",
    }
    payload.update(overrides)
    return payload


def job_payload(**overrides: Any) -> dict[str, Any]:
    """一份合法的定时任务。

    cron 定在凌晨 3 点，跑测试期间不会被调度器自己触发，日志只来自手动 run；
    实际入库的 status 由后端强制写成 1（暂停），与这里提交的 0 无关。
    """
    suffix = uuid.uuid4().hex[:6]
    payload = {
        "jobName": f"自动化任务_{suffix}",
        "jobGroup": "DEFAULT",
        "invokeTarget": "ryTask.ryNoParams()",
        "cronExpression": "0 0 3 * * ?",
        "misfirePolicy": "3",
        "concurrent": "1",
        "status": "0",
        "remark": "pytest 自动创建",
    }
    payload.update(overrides)
    return payload


def _drop_login_tokens(redis_client: redis.Redis, user_name: str) -> None:
    """删掉该用户名残留的 login_tokens:<uuid>。

    若依删除用户时不会清理 Redis 里的登录态，用例里直接调 client.login 的会话
    会一直挂到过期；顺着原始值里的 userName 精确匹配删除，避免污染在线用户列表。
    """
    needle = f'"userName":"{user_name}"'
    for key in redis_client.scan_iter("login_tokens:*"):
        if needle in (redis_client.get(key) or ""):
            redis_client.delete(key)


@pytest.fixture
def user_factory(client: RuoYiClient, token: str, db: MySQLClient, redis_client: redis.Redis):
    """通过接口创建用户，用例结束后物理删除，接口和数据库两边都不留垃圾。"""
    created: list[tuple[int, str]] = []

    def create(**overrides: Any) -> dict[str, Any]:
        payload = user_payload(**overrides)
        resp = client.create_user(token, payload)
        body = resp.json()
        assert body.get("code") == 200, f"创建用户失败：{resp.text}"
        row = db.query_one(
            "select user_id from sys_user where user_name = %s", (payload["userName"],)
        )
        assert row, "接口返回成功但库里查不到用户"
        created.append((row["user_id"], payload["userName"]))
        return {**payload, "userId": row["user_id"]}

    yield create

    for user_id, user_name in created:
        # 生命周期用例会故意用错密码登录，计数键也要跟着清掉
        redis_client.delete(f"pwd_err_cnt:{user_name}")
        _drop_login_tokens(redis_client, user_name)
        try:
            client.delete_user(token, str(user_id))
        except Exception:
            pass
        try:
            db.execute("delete from sys_user_role where user_id = %s", (user_id,))
            db.execute("delete from sys_user_post where user_id = %s", (user_id,))
            db.execute("delete from sys_notice_read where user_id = %s", (user_id,))
            db.execute("delete from sys_user where user_id = %s", (user_id,))
        except Exception:
            pass


@pytest.fixture
def post_factory(client: RuoYiClient, token: str, db: MySQLClient):
    """创建岗位，用例结束后先解绑用户再物理删除（sys_post 没有 del_flag）。"""
    created: list[int] = []

    def create(**overrides: Any) -> dict[str, Any]:
        payload = post_payload(**overrides)
        resp = client.create_post(token, payload)
        body = resp.json()
        assert body.get("code") == 200, f"创建岗位失败：{resp.text}"
        row = db.query_one(
            "select post_id from sys_post where post_code = %s", (payload["postCode"],)
        )
        assert row, "接口返回成功但库里查不到岗位"
        created.append(row["post_id"])
        return {**payload, "postId": row["post_id"]}

    yield create

    for post_id in created:
        try:
            client.delete_posts(token, str(post_id))
        except Exception:
            pass
        try:
            db.execute("delete from sys_user_post where post_id = %s", (post_id,))
            db.execute("delete from sys_post where post_id = %s", (post_id,))
        except Exception:
            pass


@pytest.fixture
def notice_factory(client: RuoYiClient, token: str, db: MySQLClient):
    """创建通知公告，用例结束后清已读记录再物理删除公告。"""
    created: list[int] = []

    def create(**overrides: Any) -> dict[str, Any]:
        payload = notice_payload(**overrides)
        resp = client.create_notice(token, payload)
        body = resp.json()
        assert body.get("code") == 200, f"创建公告失败：{resp.text}"
        row = db.query_one(
            "select notice_id from sys_notice where notice_title = %s",
            (payload["noticeTitle"],),
        )
        assert row, "接口返回成功但库里查不到公告"
        created.append(row["notice_id"])
        return {**payload, "noticeId": row["notice_id"]}

    yield create

    for notice_id in created:
        try:
            client.delete_notices(token, str(notice_id))
        except Exception:
            pass
        try:
            db.execute("delete from sys_notice_read where notice_id = %s", (notice_id,))
            db.execute("delete from sys_notice where notice_id = %s", (notice_id,))
        except Exception:
            pass


@pytest.fixture
def job_factory(client: RuoYiClient, token: str, db: MySQLClient):
    """创建定时任务，用例结束后先清调度日志再物理删除任务。"""
    created: list[tuple[int, str]] = []

    def create(**overrides: Any) -> dict[str, Any]:
        payload = job_payload(**overrides)
        resp = client.create_job(token, payload)
        body = resp.json()
        assert body.get("code") == 200, f"创建定时任务失败：{resp.text}"
        row = db.query_one(
            "select job_id from sys_job where job_name = %s", (payload["jobName"],)
        )
        assert row, "接口返回成功但库里查不到定时任务"
        created.append((row["job_id"], payload["jobName"]))
        return {**payload, "jobId": row["job_id"]}

    yield create

    for job_id, job_name in created:
        try:
            client.delete_jobs(token, str(job_id))
        except Exception:
            pass
        try:
            db.execute("delete from sys_job_log where job_name = %s", (job_name,))
            db.execute("delete from sys_job where job_id = %s", (job_id,))
        except Exception:
            pass


GEN_SOURCE_TABLE_SQL = (
    "create table {name} ("
    "id bigint not null auto_increment,"
    "name varchar(64) default '' comment '名称',"
    "amount decimal(10,2) default null comment '金额',"
    "create_time datetime default null comment '创建时间',"
    "primary key (id)) engine=innodb comment='自动化代码生成表'"
)


def create_gen_source_table(db: MySQLClient, table_name: str) -> None:
    """给代码生成用例建一张临时业务表；表名只用小写字母和下划线。"""
    db.execute(f"drop table if exists {table_name}")
    db.execute(GEN_SOURCE_TABLE_SQL.format(name=table_name))


def drop_gen_source_table(db: MySQLClient, table_name: str) -> None:
    db.execute(f"drop table if exists {table_name}")


@pytest.fixture
def gen_source(db: MySQLClient):
    """创建临时业务表，用例结束后清掉 gen_table/gen_table_column 并删表。"""
    names: list[str] = []

    def create() -> str:
        table_name = f"auto_gen_{uuid.uuid4().hex[:6]}"
        create_gen_source_table(db, table_name)
        names.append(table_name)
        return table_name

    yield create

    for table_name in names:
        try:
            db.execute(
                "delete from gen_table_column where table_id in "
                "(select table_id from gen_table where table_name = %s)",
                (table_name,),
            )
            db.execute("delete from gen_table where table_name = %s", (table_name,))
        except Exception:
            pass
        try:
            drop_gen_source_table(db, table_name)
        except Exception:
            pass


@pytest.fixture
def gen_factory(client: RuoYiClient, token: str, db: MySQLClient, gen_source):
    """建临时表并通过接口导入代码生成配置，清理统一交给 gen_source。"""

    def create(**overrides: Any) -> dict[str, Any]:
        table_name = overrides.get("tableName") or gen_source()
        resp = client.import_gen_tables(
            token, table_name, overrides.get("tplWebType", "element-plus")
        )
        body = resp.json()
        assert body.get("code") == 200, f"导入代码生成表失败：{resp.text}"
        row = db.query_one(
            "select table_id, class_name, business_name, function_name "
            "from gen_table where table_name = %s",
            (table_name,),
        )
        assert row, "接口返回成功但库里查不到 gen_table 记录"
        return {"tableName": table_name, **row}

    return create


ROLE_MENU_USER_LIST = 100  # 菜单「用户管理」的权限标识：system:user:list
ROLE_MENU_DEPT_LIST = 103  # 菜单「部门管理」的权限标识：system:dept:list
ROOT_DEPT_ID = 100  # 种子数据「若依科技」，测试部门都挂在它下面


@pytest.fixture
def dept_factory(client: RuoYiClient, token: str, db: MySQLClient):
    """创建部门，用例结束后接口删除 + SQL 物理删除。

    部门接口有「存在下级部门 / 存在用户」的删除保护，teardown 里先清掉
    本部门下的用户关联再删部门，避免测试数据把后续用例卡住。
    """

    created: list[int] = []

    def create(parent_id: int = ROOT_DEPT_ID) -> dict[str, Any]:
        suffix = uuid.uuid4().hex[:6]
        payload = {
            "parentId": parent_id,
            "deptName": f"测试部门_{suffix}",
            "orderNum": 99,
            "status": "0",
        }
        resp = client.create_dept(token, payload)
        assert resp.json().get("code") == 200, f"创建部门失败：{resp.text}"
        row = db.query_one(
            "select dept_id from sys_dept where dept_name = %s", (payload["deptName"],)
        )
        assert row, "接口返回成功但库里查不到部门"
        created.append(row["dept_id"])
        return {**payload, "deptId": row["dept_id"]}

    yield create

    # 先删子部门再删父部门
    for dept_id in reversed(created):
        try:
            client.delete_dept(token, str(dept_id))
        except Exception:
            pass
        db.execute("delete from sys_role_dept where dept_id = %s", (dept_id,))
        for table in ("sys_user_role", "sys_user_post"):
            db.execute(
                f"delete t from {table} t join sys_user u on t.user_id = u.user_id "
                "where u.dept_id = %s",
                (dept_id,),
            )
        db.execute("delete from sys_user where dept_id = %s", (dept_id,))
        db.execute("delete from sys_dept where dept_id = %s", (dept_id,))


@pytest.fixture
def role_factory(client: RuoYiClient, token: str, db: MySQLClient):
    """创建指定菜单集合、数据范围的角色，用例结束后接口删除 + SQL 物理删除。"""

    created: list[int] = []

    def create(
        menu_ids: list[int] | None = None,
        data_scope: str = "1",
        dept_ids: list[int] | None = None,
    ) -> dict[str, Any]:
        suffix = uuid.uuid4().hex[:6]
        payload = {
            "roleName": f"测试角色_{suffix}",
            "roleKey": f"auto_{suffix}",
            "roleSort": 99,
            "status": "0",
            "dataScope": data_scope,
            "menuIds": menu_ids or [],
            "deptIds": dept_ids or [],
            "remark": "pytest 自动创建",
        }
        resp = client.create_role(token, payload)
        assert resp.json().get("code") == 200, f"创建角色失败：{resp.text}"
        row = db.query_one(
            "select role_id, data_scope from sys_role where role_key = %s",
            (payload["roleKey"],),
        )
        assert row, "接口返回成功但库里查不到角色"
        assert row["data_scope"] == data_scope, "角色数据范围没有按请求落库"
        created.append(row["role_id"])
        # POST /system/role 只落角色本身和菜单，自定义数据权限的部门
        # 要走单独的 /system/role/dataScope 接口才会写进 sys_role_dept
        if data_scope == "2":
            resp = client.update_role_data_scope(
                token,
                {"roleId": row["role_id"], "dataScope": data_scope, "deptIds": dept_ids or []},
            )
            assert resp.json().get("code") == 200, f"保存数据权限失败：{resp.text}"
            saved = db.query_all(
                "select dept_id from sys_role_dept where role_id = %s", (row["role_id"],)
            )
            assert {item["dept_id"] for item in saved} == set(dept_ids or [])
        return {**payload, "roleId": row["role_id"]}

    yield create

    for role_id in created:
        try:
            client.delete_role(token, str(role_id))
        except Exception:
            pass
        for table in ("sys_role_menu", "sys_role_dept", "sys_user_role"):
            db.execute(f"delete from {table} where role_id = %s", (role_id,))
        db.execute("delete from sys_role where role_id = %s", (role_id,))


@pytest.fixture
def restricted_role(role_factory):
    """没有任何菜单权限的角色。

    不用种子里的「普通角色」：默认数据给它配了 85 个菜单（含增删改），
    用它测不出真正的无权限行为。
    """
    return role_factory()


@pytest.fixture
def restricted_user(user_factory, restricted_role):
    """挂了无权限角色的普通账号。"""
    return user_factory(roleIds=[restricted_role["roleId"]])


def _login_as(client: RuoYiClient, user: dict[str, Any]) -> str:
    resp = client.login(user["userName"], user["password"])
    body = resp.json()
    assert body.get("code") == 200 and body.get("token"), f"受限用户登录失败：{resp.text}"
    return body["token"]


@pytest.fixture
def login_as(client: RuoYiClient):
    """登录并登记 token，teardown 逐个登出，避免在线用户和 login_tokens 残留。"""
    tokens: list[str] = []

    def login(user: dict[str, Any], password: str | None = None) -> str:
        resp = client.login(user["userName"], password or user["password"])
        body = resp.json()
        assert body.get("code") == 200 and body.get("token"), f"登录失败：{resp.text}"
        tokens.append(body["token"])
        return body["token"]

    yield login

    for token in tokens:
        try:
            client.logout(token)
        except Exception:
            pass


@pytest.fixture
def restricted_token(client, restricted_user):
    return _login_as(client, restricted_user)


@pytest.fixture
def list_only_role(role_factory):
    """只挂「用户管理」查看权限的角色，用于按钮级权限边界。"""
    return role_factory(menu_ids=[ROLE_MENU_USER_LIST])


@pytest.fixture
def list_only_user(user_factory, list_only_role):
    return user_factory(roleIds=[list_only_role["roleId"]])


@pytest.fixture
def list_only_token(client, list_only_user):
    return _login_as(client, list_only_user)


@pytest.fixture
def lockout_user(user_factory, redis_client: redis.Redis):
    """专供登录失败/锁定用例的一次性账号。

    锁定计数按用户名记，用完必须清掉 pwd_err_cnt，否则会留下 10 分钟残留。
    """
    user = user_factory()
    yield user
    redis_client.delete(f"pwd_err_cnt:{user['userName']}")
