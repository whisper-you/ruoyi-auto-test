# ruoyi-auto-test

[![api-test](https://github.com/whisper-you/ruoyi-auto-test/actions/workflows/test.yml/badge.svg)](https://github.com/whisper-you/ruoyi-auto-test/actions/workflows/test.yml)
[![Allure 报告](https://img.shields.io/badge/Allure-在线报告-brightgreen)](https://whisper-you.github.io/ruoyi-auto-test/)

基于 **RuoYi-Vue（若依）真实系统** 的接口自动化测试项目：pytest + requests + PyMySQL + Redis + Allure。

与常见的「公开 Demo 站点」不同，被测系统是本地完整部署的若依 3.9.3（Spring Boot 3 + MySQL 8 + Redis 7），因此测试不仅能断言接口返回，还能直连数据库和缓存验证数据一致性。

## 技术栈

| 层 | 选型 |
|---|---|
| 测试框架 | pytest 9 + allure-pytest |
| 接口调用 | requests（Session 复用连接） |
| 数据库断言 | PyMySQL（直连 `ry-vue` 库） |
| 缓存断言 | redis-py（读验证码、清登录失败计数） |
| 被测系统 | RuoYi-Vue 3.9.3（Docker 起 MySQL/Redis，后端 jar，前端 Vite） |

## 目录结构

```
ruoyi-auto-test/
├── client/ruoyi_client.py      # 接口封装：URL、超时、token 头、验证码自动读取
├── db/mysql_client.py          # MySQL 直连（DictCursor）
├── conftest.py                 # 客户端 / token / 数据库 / 用户与角色工厂 fixture
├── tests/
│   ├── test_login.py           # 登录认证 + 锁定/验证码（8 条）
│   ├── test_permission.py      # 无权限角色 403 边界（3 条）
│   ├── test_user.py            # 用户管理 CRUD + 落库断言（7 条）
│   ├── test_system_query.py    # 角色/部门/字典/参数（4 条）
│   └── test_oper_log.py        # 操作日志异步落库（2 条）
├── TEST_DESIGN.md              # 测试设计：范围、风险优先级、用例清单
├── pytest.ini                  # 标记定义
└── .github/workflows/test.yml  # CI：起 MySQL/Redis + 构建若依 + 跑用例
```

## 前置条件

1. Docker Desktop 已启动，MySQL（3306，root/123456，库 `ry-vue`）与 Redis（6379）容器在运行。
2. 若依后端已启动：http://localhost:8080 可访问 `/captchaImage`。

## 快速开始

```bash
# 1. 创建虚拟环境并安装依赖
py -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt

# 2. 运行全量（生成 Allure 原始结果）
pytest -v --alluredir=allure-results --clean-alluredir

# 3. 查看报告
allure serve allure-results
```

## 按分类运行

```bash
pytest -m smoke     # 3 条核心冒烟
pytest -m login     # 登录认证与登录安全
pytest -m permission # 权限边界
pytest -m user      # 用户管理
pytest -m system    # 角色/部门/字典/参数
pytest -m log       # 操作日志
pytest -m api       # 全部接口用例
```

## 环境变量

| 变量 | 默认值 | 说明 |
|---|---|---|
| `RUOYI_BASE_URL` | `http://localhost:8080` | 后端地址 |
| `RUOYI_USERNAME` / `RUOYI_PASSWORD` | `admin` / `admin123` | 登录账号 |
| `MYSQL_HOST` / `MYSQL_PORT` | `127.0.0.1` / `3306` | 数据库 |
| `MYSQL_USER` / `MYSQL_PASSWORD` | `root` / `123456` | 数据库账号 |
| `MYSQL_DATABASE` | `ry-vue` | 库名 |
| `REDIS_HOST` / `REDIS_PORT` | `127.0.0.1` / `6379` | 缓存 |

## 设计要点

- **验证码自动化**：若依把验证码算术答案写进 Redis 的 `captcha_codes:<uuid>`，客户端读取后直接提交，测试不需要 OCR；同时验证验证码一次性使用。
- **防账号锁定**：负向登录用例全部使用一次性账号，跑完清理 `pwd_err_cnt:<user>`；会话开始时清零 `pwd_err_cnt:admin` 只作兜底。
- **权限边界**：不复用种子里的「普通角色」（默认有 85 个菜单权限），而是现场创建 `menuIds=[]` 的角色，验证 403 且数据不落库。
- **数据零残留**：`user_factory` / `restricted_role` 创建的账号和角色在 teardown 中接口删除 + SQL 物理删除，关联表一并清理。
- **三层断言**：接口契约 → 数据库 → 缓存，见 [TEST_DESIGN.md](TEST_DESIGN.md)。
