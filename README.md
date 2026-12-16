# ruoyi-auto-test

[![api-test](https://github.com/whisper-you/ruoyi-auto-test/actions/workflows/test.yml/badge.svg)](https://github.com/whisper-you/ruoyi-auto-test/actions/workflows/test.yml)
[![ui-test](https://github.com/whisper-you/ruoyi-auto-test/actions/workflows/ui-test.yml/badge.svg)](https://github.com/whisper-you/ruoyi-auto-test/actions/workflows/ui-test.yml)
[![Allure 报告](https://img.shields.io/badge/Allure-在线报告-brightgreen)](https://whisper-you.github.io/ruoyi-auto-test/)

基于 **RuoYi-Vue（若依）真实系统** 的自动化测试项目：pytest + requests + Playwright + PyMySQL + Redis + Locust + Allure，接口层 183 条（含 12 条 JSON Schema 契约校验）+ 浏览器端到端 8 条 + Locust 性能基线。

与常见的「公开 Demo 站点」不同，被测系统是本地完整部署的若依 3.9.3（Spring Boot 3 + MySQL 8 + Redis 7 + Vue 3），因此测试不仅能断言接口返回、直连数据库和缓存验证数据一致性，还能在真实浏览器里验证菜单、按钮、路由的裁剪是否与后端权限一致。

## 技术栈

| 层 | 选型 |
|---|---|
| 测试框架 | pytest 9 + allure-pytest |
| 并行执行 | pytest-xdist（本地 `-n 4` 加速，CI 仍串行） |
| 接口调用 | requests（Session 复用连接） |
| 数据库断言 | PyMySQL（直连 `ry-vue` 库） |
| 缓存断言 | redis-py（读验证码、清登录失败计数） |
| 文件断言 | openpyxl（读导出 xlsx、往导入模板里填数据） |
| 契约校验 | jsonschema + referencing（Draft 2020-12，跨文件 `$ref`） |
| UI 自动化 | Playwright 1.66 + pytest-playwright（Chromium 无头） |
| 性能测试 | Locust 2.48（HttpUser，验证码仍从 Redis 读答案） |
| 被测系统 | RuoYi-Vue 3.9.3（Docker 起 MySQL/Redis，后端 jar，前端 Vite） |

## 目录结构

```
ruoyi-auto-test/
├── client/ruoyi_client.py      # 接口封装：URL、超时、token 头、验证码自动读取
├── db/mysql_client.py          # MySQL 直连（DictCursor）
├── contracts/                  # 接口契约（JSON Schema Draft 2020-12）
│   ├── registry.py             # 加载 schema、按 $id 跨文件解析 $ref、报错定位到字段路径
│   └── schemas/                # 8 个核心接口各一份 + 实体公共定义 defs.json
├── conftest.py                 # 客户端 / token / 数据库 / 用户与角色工厂 fixture
├── tests/
│   ├── test_login.py           # 登录认证 + 锁定/账号状态/token（12 条）
│   ├── test_permission.py      # 403 与按钮级权限边界（4 条）
│   ├── test_data_scope.py      # 数据权限横向越权（4 条）
│   ├── test_data_scope_write.py # 跨部门写操作越权（1 条 5 步）
│   ├── test_input_validation.py # 入参校验与分页边界（11 条）
│   ├── test_user.py            # 用户管理 CRUD + 落库断言（7 条）
│   ├── test_user_lifecycle.py  # 账号生命周期：登录/授权/启停用/改密（6 条，1 条 xfail）
│   ├── test_role_crud.py       # 角色增改删、菜单关联、在线权限刷新（6 条）
│   ├── test_dept_crud.py       # 部门树、改名、重名与删除保护（6 条）
│   ├── test_menu_crud.py       # 菜单层级、重名/环路、删除保护、角色菜单树、排序（8 条）
│   ├── test_import_export.py   # 导入模板、导入新增/重复/覆盖、导出内容（6 条）
│   ├── test_dict_config.py     # 字典/参数写操作与 Redis 缓存刷新（10 条）
│   ├── test_role_auth.py       # 角色授权用户、批量分配、停用角色权限回收（5 条）
│   ├── test_online_user.py     # 在线会话、强制下线、监控权限（3 条）
│   ├── test_profile.py         # 个人资料、本人改密与会话撤销（6 条，1 条 xfail）
│   ├── test_login_log.py       # 登录日志落库/删除/清空、账号解锁（5 条）
│   ├── test_routers.py         # getRouters 路由树按角色裁剪（3 条）
│   ├── test_post_crud.py       # 岗位增改查、唯一约束、删除保护（7 条）
│   ├── test_notice.py          # 公告增改删、标题校验、已读标记（8 条）
│   ├── test_job.py             # 定时任务增改删、启停、执行与调度日志（11 条）
│   ├── test_monitor.py         # 缓存概览/键值/清理、服务器信息（7 条）
│   ├── test_generator.py       # 代码生成导入/配置/预览/下载/删除（11 条）
│   ├── test_upload.py          # 通用上传/头像/资源下载（12 条）
│   ├── test_robustness.py      # 畸形请求、重复提交、并发写（7 条，1 条 xfail）
│   ├── test_oper_log.py        # 操作日志落库/导出/删除/清空（4 条）
│   └── test_contracts.py       # 核心接口 JSON Schema 契约 + 契约自测（12 条）
├── ui/                         # 浏览器端到端，`pytest ui` 单独跑
│   ├── helpers.py              # 验证码桥接、登录提交、表格/提示/弹窗动作
│   ├── conftest.py             # admin 登录态复用、任意账号现场登录、页面建号清理
│   ├── test_login_ui.py        # 真实验证码、错误验证码、初始密码提示、退出登录（4 条）
│   ├── test_user_crud_ui.py    # 弹窗新增到删除的全链路、必填校验拦住请求（2 条）
│   └── test_permission_ui.py   # 菜单/按钮/路由三处收窄（2 条）
├── perf/
│   ├── locustfile.py           # 性能场景：登录 + 六个只读任务，带阈值判定
│   └── report/                 # 运行产物（HTML/CSV），已 gitignore
├── scripts/
│   ├── start-env.ps1           # 一键起环境：容器 + 后端（可选前端）
│   ├── stop-env.ps1            # 停后端/前端（可选停容器）
│   └── run-perf.ps1            # 跑一轮性能基线，输出 HTML/CSV
├── TEST_PLAN.md                # 测试计划：范围、准出标准、里程碑、风险应对
├── TEST_DESIGN.md              # 测试设计：范围、风险优先级、用例清单
├── TEST_REPORT.md              # 测试报告：结论、执行结果、缺陷分析、性能基线
├── DEFECTS.md                  # 缺陷单：模板、6 份完整单、24 条全量索引、回归约定
├── fixes/                      # 缺陷修复验证：F-22 索引补丁、F-09/F-11 源码补丁、应用与回归记录
├── pytest.ini                  # 标记定义
├── .github/workflows/test.yml  # 接口 CI：起 MySQL/Redis + 构建若依 + 跑用例
└── .github/workflows/ui-test.yml # UI CI：手动/定时起前端 + Chromium 跑 8 条
```

## 前置条件

1. Docker Desktop 已启动，MySQL（3306，root/123456，库 `ry-vue`）与 Redis（6379）容器在运行。
2. 若依后端已启动：http://localhost:8080 可访问 `/captchaImage`。
3. 跑 UI 用例（`pytest ui`）时还需要前端：http://localhost 能打开登录页，用 `.\scripts\start-env.ps1 -WithFrontend` 一起拉起。只跑接口层不需要前端。CI 里这批用例由 `.github/workflows/ui-test.yml` 跑，Vite 端口覆盖到 8081。
4. 上传用例要求后端的 `ruoyi.profile` 可写，默认是 `D:/ruoyi/uploadPath`。本机没有 D 盘时，先映射一个临时盘再跑上传用例（重启后失效），或者启动后端时加 `--ruoyi.profile=<可写目录>`；CI 的 Linux 会把它当相对路径，无需额外配置。

```powershell
subst D: "C:\Users\27860\Desktop\my-project\自动化测试\ruoyi-upload"
```

## 本地环境脚本

容器只创建一次（一次性命令，之后不用重复）：

```powershell
docker run -d --name ruoyi-mysql -p 3306:3306 -e MYSQL_ROOT_PASSWORD=123456 -e MYSQL_DATABASE=ry-vue -v ruoyi-mysql-data:/var/lib/mysql mysql:8.0
docker run -d --name ruoyi-redis -p 6379:6379 redis:7
```

日常启动和关闭：

```powershell
# 起容器 + 后端 jar（不重新构建）
.\scripts\start-env.ps1

# 同时起前端 Vite（端口 80）
.\scripts\start-env.ps1 -WithFrontend

# 只停后端和前端
.\scripts\stop-env.ps1

# 连容器一起停
.\scripts\stop-env.ps1 -WithDocker
```

脚本是幂等的：已在运行的服务会跳过，重复执行不会起第二份。首次使用前需要确认若依源码位于 `自动化测试\ruoyi\`，且后端已 `mvn package` 出 `ruoyi-admin\target\ruoyi-admin.jar`。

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
pytest -m smoke     # 4 条核心冒烟
pytest -m login     # 登录认证与登录安全
pytest -m permission # 权限边界与路由树
pytest -m validation # 入参校验与分页边界
pytest -m user      # 用户管理、导入导出、个人中心
pytest -m system    # 菜单/角色/部门/岗位/公告、字典/参数、定时任务、缓存监控、代码生成、文件上传
pytest -m log       # 操作日志、登录日志
pytest -m robustness # 畸形请求、重复提交与并发写
pytest -m contract  # 核心接口的 JSON Schema 契约 + 契约自测
pytest -m api       # 全部接口用例
pytest ui           # 浏览器端到端 8 条（需前端在 80 端口）
```

本地想跑快一点可以开并行（`--dist loadgroup` 已写在 `pytest.ini` 里，会互相踩日志/公告/代码生成的用例各自钉在一个 worker 上；在线用户的 3 条在并行下自动跳过）：

```bash
pytest -n 4
```

## 性能测试（Locust）

需要后端已启动，且压测机（本机）能直连 Redis——登录不绕过验证码，答案仍从 `captcha_codes:<uuid>` 读。

```powershell
# 默认 20 并发、60 秒，全场景（含监控页）
.\scripts\run-perf.ps1

# 30 并发 90 秒，排除 /monitor/server（它固定 sleep 1 秒采样 CPU）
.\scripts\run-perf.ps1 -Users 30 -Duration 90s -ExcludeMonitor

# 开 Web UI 手动调并发（需要 venv 已激活）
locust -f perf/locustfile.py
```

报告落在 `perf/report/report.html`（同前缀还有 CSV）。跑完会打印判定结果，未达标退出码为 1：

| 指标 | 阈值 | 环境变量 |
|---|---|---|
| 失败率 | ≤ 1% | `PERF_MAX_FAIL_RATIO` |
| 整体 P95 | ≤ 1500 ms | `PERF_MAX_P95_MS` |
| `/system/user/list` P95 | ≤ 300 ms | `PERF_MAX_USER_LIST_P95_MS` |

本机基线（20 并发 60 秒）：1982 个请求、0 失败、33.3 req/s，业务读 P95 11 ms；整体 P95 180 ms 是被 `/monitor/server` 的 1 秒采样拉高的。60 并发时吞吐 111 req/s、业务读 P95 仍是 13 ms，登录 P95 从 180 ms 涨到 310 ms（BCrypt 吃 CPU）。场景设计与完整数据见 [TEST_DESIGN.md](TEST_DESIGN.md) 第 10 节。

## 环境变量

| 变量 | 默认值 | 说明 |
|---|---|---|
| `RUOYI_BASE_URL` | `http://localhost:8080` | 后端地址 |
| `RUOYI_USERNAME` / `RUOYI_PASSWORD` | `admin` / `admin123` | 登录账号 |
| `MYSQL_HOST` / `MYSQL_PORT` | `127.0.0.1` / `3306` | 数据库 |
| `MYSQL_USER` / `MYSQL_PASSWORD` | `root` / `123456` | 数据库账号 |
| `MYSQL_DATABASE` | `ry-vue` | 库名 |
| `REDIS_HOST` / `REDIS_PORT` | `127.0.0.1` / `6379` | 缓存 |
| `RUOYI_UI_BASE_URL` | `http://localhost` | UI 用例访问的前端地址（Vite 默认 80 端口） |
| `PERF_WAIT_MIN` / `PERF_WAIT_MAX` | `0.5` / `1.5` | 压测任务之间的思考时间（秒），为 0 会变成无限并发 |
| `PERF_MAX_FAIL_RATIO` / `PERF_MAX_P95_MS` | `0.01` / `1500` | 性能判定阈值 |
| `PERF_MAX_USER_LIST_P95_MS` | `300` | `/system/user/list` 单独的 P95 阈值 |

## 设计要点

- **验证码自动化**：若依把验证码算术答案写进 Redis 的 `captcha_codes:<uuid>`，客户端读取后直接提交，测试不需要 OCR；同时验证验证码一次性使用。
- **防账号锁定**：负向登录用例全部使用一次性账号，跑完清理 `pwd_err_cnt:<user>`；会话开始时清零 `pwd_err_cnt:admin` 只作兜底。同时覆盖禁用/删除账号、登出后 token 失效和伪造 token。
- **权限边界**：不复用种子里的「普通角色」（默认有 85 个菜单权限），现场创建 `menuIds=[]` 和只挂 `system:user:list` 两种角色，分别验证 403 和「能查不能改」，且数据不落库。
- **数据权限**：现场建两个部门、一个 `dataScope=2/4/5` 的角色和越权目标账号，验证用户列表与部门列表只返回授权范围；再直接拿越权目标的 ID 依次调详情/修改/删除/重置密码/改状态——一条用例五个 step，确认 `checkUserDataScope` 五处都拦截，且操作前后 `nick_name/del_flag/password/status` 快照一致。自定义范围需单独调 `PUT /system/role/dataScope` 才会写 `sys_role_dept`。
- **入参与分页边界**：邮箱/长度/唯一约束/缺密码逐项验证且断言不落库；XSS 按「先清洗再校验」的真实现象断言（`<script>` 清洗后入库，`<img onerror>` 被拒）；分页覆盖 pageNum 为 0、负数和超界，以及 pageSize 为 0、负数。
- **用户生命周期**：把「管理员改完，账号行为是否跟着变」串起来——新号能登录、授权后重新登录权限生效、撤销后 403、接口停用后登录被拒、启用后恢复、重置密码后旧口令失效。删除用户后旧 token 仍可用（F-09）用 `xfail` 记录现状，若依修复后会自动转为 XPASS。
- **角色与部门**：角色改菜单会触发 `refreshPermissionByRoleId`，在线用户权限当场刷新（R-06 故意不重新登录）；删除保护分三种拒绝场景验证——角色已分配用户、部门有子部门、部门有用户，其中部门返回的是警告码 601 而非 500。角色删除是逻辑删除，但菜单关联会被物理清掉（F-10）。
- **字典与参数**：不只读值，而是写完之后看 Redis——字典数据增删改会重写 `sys_dict:<type>`，停用的数据同步从缓存和 `/data/type` 消失；参数新增/改值立即写 `sys_config:<key>`；内置参数（`config_type='Y'`）删不掉；`refreshCache` 先污染缓存再刷新，确认是从库重载。字典类型下有数据时删除被拦（「已分配,不能删除」）。
- **菜单管理**：补上权限来源本身——新增目录与子菜单后用 `treeselect` 验层级，同上级重名被拒而不同上级可同名，上级选自己或子菜单被环路校验拦下；删除保护分「有子菜单」和「已分配角色」两种，都返回 601 而非 500。角色绑定一侧用 `roleMenuTreeselect` 验证 `checkedKeys` 与 `sys_role_menu` 一致。
- **角色授权与在线用户**：角色页的「分配用户」验证已分配/未分配列表联动、批量授权与取消、数据权限部门树回显；停用角色后重新登录，权限从 `["system:user:list"]` 变为空，启用后恢复（`changeStatus` 不刷新在线快照）。在线用户按 `login_tokens:*` 扫描，强制下线直接删 Redis 键，旧 JWT 立即 401；无 `monitor:online:*` 权限的角色两个接口都返回 403。
- **个人中心与登录日志**：改资料只落昵称/邮箱/手机号/性别，账号和部门不跟着变，重复邮箱/手机号被拒；本人改密校验旧密码，改完旧密码立即失效、`pwd_update_date` 落库，但其他已登录会话仍然有效（F-11，xfail 记录）。登录日志按用户名轮询异步写入的记录，覆盖删除、清空和 `unlock` 解锁——锁定账号解锁后错误密码回到普通提示、正确密码可立即登录。
- **路由树**：`getRouters` 只返回目录和菜单，且父目录未授权时子菜单不会挂上去；用「目录 + 用户管理」的角色验证路由只含用户管理，无菜单权限的角色拿到空数组。
- **岗位管理**：岗位名称/编码分别唯一；`sys_post` 没有 `del_flag`，删除是物理删除，被用户引用时返回「已分配,不能删除」，删掉用户解绑后才能删。`optionselect` 没有权限注解，登录即可读全量岗位（F-12，用例按现状断言）。
- **通知公告**：公告是物理删除，服务端会级联清理 `sys_notice_read` 已读记录；`markRead` 走 `insert ignore`，重复标记不报错也不重复。`listTop` 只返回最近 5 条正常公告并带 `isRead`/`unreadCount`，用例验证标记前后未读数减 1；标题有 `@Xss @NotBlank @Size(50)` 三条校验，类型/状态/正文不校验。详情接口没有权限注解，任意登录用户可按 ID 读取（F-13，用例按现状断言）。
- **定时任务**：新增任务时后端强制写成暂停（提交 `status=0` 不生效），暂停中的任务仍可手动 `run`，执行结果异步写 `sys_job_log`（表里只有任务名，按 `job_log_id` 水位轮询）。调用目标只能指向 `com.ruoyi.quartz.task` 下的 bean，用例覆盖 `rmi/ldap/http`、违规包和白名单外的 bean 四种拒绝分支；删除任务会同步移除调度器里的 job，再执行返回「任务不存在或已过期」。控制器缺 `@Valid`，`@NotBlank/@Size` 都没有生效，空任务名也能入库（F-14，用例按现状断言并清理脏数据）。
- **监控页**：缓存监控直接读 Redis——`getNames` 固定返回七个内置命名空间，`getKeys` 按前缀扫，`getValue` 回显的是 Redis 里的原始序列化文本（字符串带引号、对象带 `@type`），且 `cacheName` 会去掉冒号、`cacheKey` 会剥掉前缀。删单个键用种子参数 `sys.user.initPassword` 验证：删掉后再调参数接口会从库重载并写回缓存（自愈）；按前缀清理只用自己的 `auto_cache_*` 命名空间。`clearCacheAll` 会清空整个 Redis（含登录态、验证码），用例不主动调用。服务器监控校验 cpu/mem/jvm/sys/sysFiles 五块的结构与关键字段。
- **导入导出**：不手写 Excel，先下载 `/importTemplate` 官方模板、按表头名填一行再上传；导入后的账号用 `sys_config` 里的初始密码真实登录一次，重复账号在未勾选覆盖时整批失败，勾选后昵称被覆盖。导出按用户名过滤后解析 xlsx，断言数据与库中一致；另用只读角色验证导出按钮权限返回 403。
- **报告趋势**：CI 用 `actions/cache` 在运行之间传递 `allure-report/history`，生成报告前回填到 `allure-results/history`，Pages 上就能看到通过率趋势和历史对比；首次运行没有历史时自动按基线处理，不会报错。
- **日志断言可定位**：按 `oper_id` 水位 + 本次 `userName` 匹配异步日志，历史记录不会再让用例假绿。
- **操作日志管理**：导出按 `title` 过滤后解析 xlsx，断言每行「操作模块」一致；删除按 `operId` 定位；`clean` 清空后按「旧 `oper_id` 区间为 0」断言，而不是断言全表为 0——清空动作自身也会异步写一条日志。
- **代码生成**：现场建临时表再走 `/importTable`，验证类名/业务名/功能名和字段类型的推导；配置落在 `gen_table`/`gen_table_column`，删除只删配置、不动业务表。下载直接解析内存 zip 校验源码内容。用例同时记录三处现状：重复导入同一张表不报错，之后按表名下载 500（F-15）；导入不存在的表静默返回成功（F-16）；`/tool/gen/column/{tableId}` 缺 `@PathVariable`，恒返回空列表（F-17）。
- **文件上传下载**：上传真的落盘——按接口返回的 `/profile/...` 找到磁盘文件比对字节，再匿名访问 `/profile/**` 确认静态资源可读；扩展名白名单、100 字符文件名、multipart 10MB 上限分别验证。头像上传后查 `sys_user.avatar` 与 `getInfo` 快照，并确认第二次上传会删掉旧头像文件。下载覆盖 `/common/download/resource` 与 `/common/download`（含 `delete=true`）；非法路径/不存在的文件按现状断言为 200 空响应（F-19）。上传的文件由 `uploaded_files` 登记后删除。
- **健壮性与并发**：畸形 JSON、错误 Content-Type、未知字段、非数字分页参数逐一验证，断言的是「返回可预期的错误体」而不是白屏；重复提交和并发写不看接口 code，直接查库——同一请求连发两次会写两条（F-20），4 个线程同时建同名账号全部成功（F-22，xfail 记录），两个请求同时改同一用户是后写覆盖。并行跑全量时还顺带暴露了两个服务端问题：`/monitor/online/list` 的 TOCTOU 空指针（F-23）和代码生成并发导入的 MySQL 死锁（F-24）。
- **数据零残留**：`user_factory` / `role_factory` / `dept_factory` / `post_factory` / `notice_factory` / `job_factory` / `gen_source` 创建的数据在 teardown 中接口删除 + SQL 物理删除，关联表（含 `sys_notice_read`、`sys_job_log`、`gen_table_column`）一并清理，临时业务表直接 drop，上传的文件按 `uploaded_files` 从磁盘删掉；账号清理还会按 userName 删掉残留的 `login_tokens:*`（导入账号同样处理），避免已删用户的会话继续出现在在线用户列表里。整轮结束时 `pytest_sessionfinish` 再按前缀扫一遍数据库和上传目录，有残留就打印 `RESIDUE ...` 并让退出码变 1。
- **并行执行**：`pytest -n 4` 本地约 20 秒（串行约 49 秒）。代价是共享状态会打架，所以 `pytest.ini` 设了 `--dist loadgroup`，操作/登录日志（有全局 `clean`）、公告（`unreadCount` 是全站聚合值）、代码生成（并发导入死锁）各自成组；在线用户依赖全局会话快照，`-n` 下整体跳过，串行跑法（CI）覆盖。CI 仍用串行，并行只作本地加速。
- **UI 端到端**：验证码不 mock——拦页面自己发出的 `/dev-api/captchaImage` 响应拿 `uuid`，答案仍从 Redis 的 `captcha_codes:<uuid>` 读，测的是同一套验证码链路，只是跳过识图；登录成功后反过来断言这枚验证码已被消费。admin 登录态用 `storage_state` 在会话内复用，只有「退出登录」那条用独立上下文（logout 会把共享 token 从 Redis 删掉，复用会连累后面的用例）。用户管理一条链路走「弹窗新增 → 搜索命中 → 库里字段核对 → 页面删除 → 库里逻辑删除」，只断言接口 200 抓不到「提示成功但列表没刷新」。权限用例现场建只挂「系统管理 > 用户管理」的角色，同时验侧边栏只渲染授权菜单、`v-hasPermi` 把新增/删除按钮从 DOM 移除、直接敲 `/system/role` 落到 404——接口层的 403 证明不了前端会不会把没授权的入口画出来。
- **接口契约（JSON Schema）**：`contracts/schemas/` 给 8 个核心接口写 Draft 2020-12 契约，`$ref` 落到 `defs.json` 的实体定义、由 `referencing.Registry` 按 `$id` 跨文件解析（不靠文件路径）。严格程度是分层的：信封层（`code`/`msg`/`data`/`rows`/`total`）`additionalProperties: false`，多一个少一个键都红；实体层（user/role/dept/post/dictData）故意宽松，后端加业务字段不打扰，但类型改错、必需字段消失会红；路由和监控这类键集固定的 VO 整棵树严格。另有 3 条自测故意改坏真实响应（类型、多余字段、缺必需字段），证明契约真会拦——把 `user_list.json` 里 `total` 的 `integer` 改成 `string`，`test_user_list_contract` 立刻报 `total: 2 is not of type 'string'`，其余用例不受影响。和已有的值断言正好互补：加字段不假红，悄悄改类型不假绿。
- **性能基线（Locust）**：按「一个管理员在后台干活」建模，不拿单接口刷总量——打开用户管理页要连发列表 + 部门树 + 角色下拉三个请求，算一个任务；权重按真实使用频度给（用户页 5 / 字典 3 / 搜索 2 / 首页 1 / 角色 1 / 监控 1），中间留 0.5~1.5 秒思考时间。写接口一律不压：造出来的数据要清理，并发新增还会撞上 F-22。登录不绕过验证码，压的是完整链路。`/monitor/server` 单独打 `monitor` 标签——它服务端固定 sleep 1 秒采样 CPU，不排除会把整体 P95 顶到一千多毫秒，掩盖业务接口的真实表现。阈值写在 `quitting` 事件里、以退出码体现（`PERF_MAX_*` 可覆盖），想接 CI 直接接。
- **缺陷闭环**：`fixes/` 里放三类补丁——F-01 用 SQL 把种子「普通角色」收窄为只读（备份后可回滚），F-22 用 SQL（生成列 + 唯一索引，只约束未删除账号），F-09/F-11 用 Java（`TokenService.revokeUserTokens` 在删除、停用、重置密码、本人改密四个入口清会话）。F-09/F-11、F-22 应用后 RO-07、W-05、W-07、PR-06 共 4 条用例从 `xfail` 转 `XPASS`，`--runxfail` 下 PASSED；CI 仍针对上游原版，保持 `xfailed`，两种情况都不会把构建打红。F-01 没有对应用例，本机已执行脚本并用接口复核：普通角色只剩只读权限，写接口返回 403。
- **三层断言**：接口契约 → 数据库 → 缓存，见 [TEST_DESIGN.md](TEST_DESIGN.md)。
