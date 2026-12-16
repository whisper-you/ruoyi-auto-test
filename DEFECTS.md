# 缺陷记录

本文件把 [TEST_DESIGN.md](TEST_DESIGN.md) 第 9 节的 24 条发现整理成可流转的缺陷单。完整填写 6 条（覆盖配置、会话、边界、幂等、并发、稳定性六类），其余 18 条给索引；编号沿用 `F-01 ~ F-24`，不另起一套，避免和用例的 `xfail` 原因、测试报告里的引用对不上。

汇总统计与放行建议见 [TEST_REPORT.md](TEST_REPORT.md) 第 1、5 节；每条缺陷的原始证据见 [TEST_DESIGN.md](TEST_DESIGN.md) 第 9 节。

## 1. 缺陷单模板

复制下面这段填写，标题用「什么条件下什么坏了」的句式，不要写「功能异常」这种无法复现的描述。

```markdown
### F-xx 标题

| 字段 | 内容 |
|---|---|
| 编号 | F-xx |
| 严重程度 | 高 / 中 / 低 |
| 优先级 | P0 上线前必须修 / P1 下个迭代 / P2 择机 |
| 状态 | 新建 → 已确认 → 修复中 → 待回归 → 已关闭（或「不予修复」「外部依赖」） |
| 发现版本 | RuoYi-Vue 3.9.3 |
| 发现日期 | YYYY-MM-DD |
| 关联用例 | 用例编号（见 TEST_DESIGN 第 5 节） |
| 环境 | 后端 / 数据库 / 前端 / 执行机 |

**前置条件**

**复现步骤**
1.
2.

**期望结果**

**实际结果**

**证据**（请求响应、SQL、日志行号、代码位置，缺一项就不算「已确认」）

**影响范围**

**建议修复**

**回归方式**（哪条用例、修好后期望变成什么）
```

## 2. 分级与优先级约定

严重程度看后果，优先级看什么时候修，两者不总一致：

| 级别 | 判定标准 | 本轮数量 |
|---|---|---|
| 高 | 不用特殊条件就能触发，直接导致权限失控或数据损坏 | 1 |
| 中 | 特定条件（并发、特定接口、特定配置）下导致会话无法撤销、脏数据或功能不可用，通常有绕行手段 | 10 |
| 低 | 文案、契约不一致、异常信息暴露等，不影响主流程 | 13 |

P0 只给「上线前必须修」：F-01、F-09、F-11、F-22。F-02 列在 P1，但服务一旦暴露在公网就应提到 P0——它能让任何人锁死 admin。

## 3. 重点缺陷单

### F-01 默认「普通角色」持有 85 个菜单权限，包含增删改

| 字段 | 内容 |
|---|---|
| 编号 | F-01 |
| 严重程度 | 高 |
| 优先级 | P0 |
| 状态 | 已验证修复（本机已执行；上游种子未改，CI 建库仍是原版） |
| 发现版本 | RuoYi-Vue 3.9.3 |
| 发现日期 | 2026-12-16 |
| 关联用例 | 无直接断言，靠 SQL 与页面复核；P-01 ~ P-04、RT-02、RT-03 验证的是权限收窄是否生效 |
| 环境 | 本机 MySQL 8 全新初始化（若依自带 SQL） |

**前置条件**：按若依仓库的初始化 SQL 建库，未做任何权限调整。

**复现步骤**
1. `select count(*) from sys_role_menu where role_id = 2;`（role_id=2 即种子「普通角色」）
2. 登录后台，系统管理 → 角色管理 → 编辑「普通角色」→ 展开菜单权限树。

**期望结果**：普通角色只持有日常操作所需的权限；新增/删除用户、角色、菜单这类高危权限不应默认授予。

**实际结果**：角色关联 85 个菜单，权限树里勾选了 `system:user:add`、`system:user:remove`、`system:role:*`、`system:menu:*` 等。

**证据**
- SQL 返回 `85`（2026-12-16 实测）。
- 权限边界用例改用现场创建的空权限角色后，同一批接口才返回 403——说明差异来自角色配置，不是接口缺陷。

**影响范围**：任何被分配「普通角色」的账号都能改用户、角色和菜单，等同管理员。二开时照抄种子数据会把这套权限带进生产。

**建议修复**：不改种子 SQL 的话，部署脚本必须重建最小权限角色，或删除该角色除只读外的菜单关联；二开项目在初始化文档里显式标注「普通角色需按业务重建」。本机已有脚本 [fixes/F-01-common-role-least-privilege.sql](fixes/F-01-common-role-least-privilege.sql)：备份现有授权后，按 `perms` 后缀回收 47 条写操作授权，保留只读。

**回归方式**：人工复核角色菜单数；P-01 ~ P-04 不依赖该种子角色，修复后不受影响。

**验证状态（2026-12-16）**：脚本已在本机执行。`remaining_write_perms = 0`，`read_grants = 38`（85 条减掉 47 条写权限）；只挂「普通角色」的新账号 `getInfo` 返回 32 个只读权限，`POST /system/user` 返回 403「没有权限，请联系管理员授权」，`GET /system/user/list` 仍为 200；全量接口层 `179 passed, 4 xpassed in 47.36s`，无回归。

### F-09 删除/停用用户不撤销已签发 token，封禁延后 30 分钟生效

| 字段 | 内容 |
|---|---|
| 编号 | F-09 |
| 严重程度 | 中 |
| 优先级 | P0 |
| 状态 | 已验证修复（本地补丁；上游未合入，CI 仍按 `xfail` 记录） |
| 发现版本 | RuoYi-Vue 3.9.3 |
| 发现日期 | 2026-12-16 |
| 关联用例 | W-05、W-07 |
| 环境 | 本机后端 + Redis 7 |

**前置条件**：账号 A 已登录，持有一个有效 token；管理员账号在线。

**复现步骤**
1. 管理员调用 `DELETE /system/user/{A.id}` 删除 A。
2. 用 A 的旧 token 调 `GET /getInfo`。
3. 用 A 的账号密码重新登录。

**期望结果**：第 2 步返回 401——账号已删除，会话应同时失效。

**实际结果**：第 2 步返回 200；第 3 步被拒（「用户不存在/密码错误」）。旧 token 在过期前（默认 30 分钟）仍可访问所有有权限的接口。

**证据**
- 用例 W-05，令牌有效期内 `/getInfo` 返回 200。
- 代码：`SysUserServiceImpl.deleteUserById`（`SysUserServiceImpl.java:460`）只删 `sys_user_role` / `sys_user_post` 关联并逻辑删除，不触碰 `login_tokens:*`；`TokenService` 只提供按 token 删除的 `delLoginUser`，没有「按 userId 清理全部会话」的入口。

**影响范围**：封禁、删除都挡不住已登录会话；安全事件中「立即踢下线」无法实现，只能去在线用户页逐个强制下线（F-09 与 F-11 是同一根因的两个入口）。

**建议修复**：删除、停用、重置密码时同步清理该用户的所有 token（需维护 userId → token 的索引，或在 `login_tokens:*` 上按 `LoginUser.userId` 扫描）；也可以在鉴权过滤器里校验账号状态与 `del_flag`，用一次查询换即时生效。本机已按「扫描 + 删除会话 key」实现并验证，补丁见 [fixes/F-09-F-11-token-revocation.patch](fixes/F-09-F-11-token-revocation.patch)。

**回归方式**：W-05、W-07 保持 `xfail(strict=False)`，修复后会自动转为 XPASS；同时删掉用例里的 xfail 标记。

**修复验证（2026-12-16，本机）**
- `TokenService` 新增 `revokeUserTokens(userId, keepToken)`：遍历 `login_tokens:*`，删掉该用户的会话 key。鉴权过滤器每次请求都从 Redis 取 `LoginUser`，key 一删立即 401，不用等 JWT 过期。
- 调用点四处：删除用户、停用用户、管理员重置密码（`SysUserController`）；本人改密（`SysProfileController`）保留当前 token，避免本人被当场踢下线（F-11 的另一半）。
- W-05 普通运行 `1 xpassed`，`--runxfail` 下 `1 passed`；新增 W-07（停用后旧 token 失效）`1 xpassed`；PR-06（F-11）`1 xpassed`。
- 全量接口层无回归：`179 passed, 4 xpassed in 49.01s`；UI 层 `8 passed in 32.11s`。管理员重置密码这条路径没有现成用例，用临时脚本确认旧 token 返回 401 后即删除。
- CI 仍构建上游原版，W-05、W-07、PR-06 在 CI 中记为 `xfailed`；应用步骤见 [fixes/README.md](fixes/README.md)。

### F-11 本人修改密码不撤销其他已登录会话

| 字段 | 内容 |
|---|---|
| 编号 | F-11 |
| 严重程度 | 中 |
| 优先级 | P0 |
| 状态 | 已验证修复（本地补丁；上游未合入，CI 仍按 `xfail` 记录） |
| 发现版本 | RuoYi-Vue 3.9.3 |
| 发现日期 | 2026-12-16 |
| 关联用例 | PR-06 |
| 环境 | 本机后端 + Redis 7 |

**前置条件**：账号 A 在两处登录，持有 token_a、token_b。

**复现步骤**
1. 用 token_a 调 `PUT /system/user/profile/updatePwd` 修改密码。
2. 用 token_b 调 `GET /getInfo`。

**期望结果**：第 2 步返回 401——密码已变，其他会话应被撤销。

**实际结果**：第 2 步返回 200。只有重新登录才会因新密码生效而被拦，已登录的会话可以继续用到 token 过期（默认 30 分钟）。

**证据**
- 用例 PR-06（`xfail`）：改密后 token_b 调 `/getInfo` 仍为 200。
- 代码：`SysProfileController.updatePwd` 只刷新当前 `loginUser` 的缓存，不清理同一用户的其他 `login_tokens:*`。

**影响范围**：密码泄露后的补救动作无效——攻击者会话不受改密影响，只能靠管理员去在线用户页手动踢人。

**建议修复**：与 F-09 同源，改密后吊销该用户的全部会话、保留当前 token（否则本人也会被踢下线）。补丁见 [fixes/F-09-F-11-token-revocation.patch](fixes/F-09-F-11-token-revocation.patch)。

**回归方式**：PR-06 去掉 xfail，断言 token_b 返回 401、token_a 仍可用。

**修复验证（2026-12-16，本机）**：与 F-09 同一补丁。PR-06 普通运行 `1 xpassed`；`--runxfail` 下 PASSED；全量 `179 passed, 4 xpassed in 49.01s`。

### F-08 分页参数无上限，单请求可拉全表

| 字段 | 内容 |
|---|---|
| 编号 | F-08 |
| 严重程度 | 中 |
| 优先级 | P1 |
| 状态 | 待修复 |
| 发现版本 | RuoYi-Vue 3.9.3 |
| 发现日期 | 2026-12-16 |
| 关联用例 | V-09 ~ V-11 |
| 环境 | 本机后端 + MySQL 8 |

**前置条件**：admin 登录。

**复现步骤**
1. `GET /system/user/list?pageNum=1&pageSize=100000`
2. `GET /system/user/list?pageNum=1&pageSize=0`
3. `GET /system/user/list?pageNum=99999&pageSize=10`

**期望结果**：`pageSize` 超过约定上限时被拒绝或钳制到上限；非正数回退默认分页；超界页码返回空页或明确提示。

**实际结果**：第 1 步返回全表数据；第 2 步返回空 `rows`；第 3 步被静默改到最后一页，调用方无法察觉。

**证据**
- 用例 V-09 ~ V-11 实测；`pageSize` 为 0 时 `total` 正常但 `rows` 为空。
- 代码：`PageDomain.reasonable` 默认 `true`（`PageDomain.java:25`），只处理页码越界；`PageUtils.startPage()` 未限制 `pageSize` 上限。

**影响范围**：任何登录用户都能用一次请求拖走全表，也是慢查询和内存压力的入口；前端翻页参数被篡改时行为不可预期。

**建议修复**：在 `PageUtils.startPage()` 或 `PageDomain` 里加 `pageSize` 上限（如 500）与默认值；`pageSize <= 0` 回退默认；若产品要求超界返回空页，关闭 `reasonable` 并显式判断。

**回归方式**：V-09 ~ V-11 按新约定调整断言（超上限返回错误码或钳制后的 `pageSize`）。

### F-20 重复提交没有任何防护，写接口会被执行两次

| 字段 | 内容 |
|---|---|
| 编号 | F-20 |
| 严重程度 | 中 |
| 优先级 | P1 |
| 状态 | 待修复 |
| 发现版本 | RuoYi-Vue 3.9.3 |
| 发现日期 | 2026-12-16 |
| 关联用例 | RO-05 |
| 环境 | 本机后端 + MySQL 8 + Redis 7 |

**前置条件**：admin 登录；准备一条公告数据。

**复现步骤**
1. 构造 `POST /system/notice` 请求体，连续发送两次（间隔约 300 ms）。
2. 查 `sys_notice` 中该标题的记录数。
3. 扫 Redis `repeat_submit:*`。

**期望结果**：第二次请求被拦截（提示重复提交）或按幂等处理，库中只有 1 条。

**实际结果**：两次都返回 200，库中 2 条；Redis 中没有任何 `repeat_submit:*`。

**证据**
- 用例 RO-05 实测。
- 代码：`@RepeatSubmit` 注解与 `SameUrlDataInterceptor` 都在（`RepeatSubmit.java` 存在），但全仓搜索注解使用处为 0——拦截器永远不会被触发。

**影响范围**：网络重试、用户双击、前端重复提交都会落两份数据；对「新增用户」「导入」这类接口后果更明显。

**建议修复**：给需要的写接口补 `@RepeatSubmit`（并在网关层限制重复请求）；或由前端按钮防抖 + 服务端幂等键双保险；同时把 `repeat_submit:*` 的写入量纳入监控，确认拦截真的生效。

**回归方式**：RO-05 改为断言第二次返回重复提交错误且库中 1 条。

### F-22 并发新增同名账号全部成功，唯一性只靠应用层先查后插

| 字段 | 内容 |
|---|---|
| 编号 | F-22 |
| 严重程度 | 中 |
| 优先级 | P0 |
| 状态 | 已验证修复（本地补丁；上游未合入，CI 仍按 `xfail` 记录） |
| 发现版本 | RuoYi-Vue 3.9.3 |
| 发现日期 | 2026-12-16 |
| 关联用例 | RO-07 |
| 环境 | 本机后端 + MySQL 8 |

**前置条件**：admin 登录；准备 4 个并发请求，`userName` 相同。

**复现步骤**
1. 4 个线程用 `threading.Barrier` 对齐后同时 `POST /system/user`。
2. 查 `sys_user` 中该 `user_name` 的记录数。
3. `show index from sys_user;`

**期望结果**：只有 1 个请求成功，其余返回「登录账号已存在」；数据库层有唯一约束兜底。

**实际结果**：4 个请求全部 200，库中 4 条同名记录；`sys_user` 上只有 `PRIMARY (user_id)` 索引，`user_name` 无唯一索引。

**证据**
- 用例 RO-07（`xfail`）：4 条记录、`total=4`。
- 索引实测（2026-12-16）：`show index from sys_user` 仅返回 PRIMARY。
- `SysUserServiceImpl.checkUserNameUnique` 是先查后插，两个事务都能查到「不存在」。

**影响范围**：同名账号会导致 `selectUserByUserName` 的语义不确定（取到哪条取决于执行计划），登录、权限、审计都会受影响；手工制造或并发脚本就能触发，不需要恶意手段。

**建议修复**：给 `user_name` 加唯一约束。若保留逻辑删除，用生成列（`del_flag='0'` 时取 `user_name`，否则 `NULL`）+ 唯一索引，或 `(user_name, del_flag)` 组合索引并在删除时改写 `user_name`；应用层校验只作为友好提示。本机已按生成列方案实现并验证，SQL 与回滚见 [fixes/F-22-unique-user-name.sql](fixes/F-22-unique-user-name.sql)。

**回归方式**：RO-07 去掉 xfail，断言 1 成功 3 失败、库中 1 条。

**修复验证（2026-12-16，本机）**
- 应用补丁后 `show index from sys_user` 出现 `uk_sys_user_name_active`，生成列在 `del_flag='0'` 时取 `user_name`、删除后为 `NULL`。
- RO-07 普通运行：`1 xpassed in 0.49s`；`--runxfail` 下：`1 passed in 0.40s`。
- 全量接口层无回归：`179 passed, 4 xpassed in 49.01s`（含 F-09/F-11 补丁后的基线）。
- CI 仍从上游 SQL 建库、不含补丁，因此 RO-07 在 CI 里保持 `xfailed`；应用与回滚步骤见 [fixes/README.md](fixes/README.md)。

### F-23 在线用户列表存在 TOCTOU 空指针，接口偶发 500

| 字段 | 内容 |
|---|---|
| 编号 | F-23 |
| 严重程度 | 中 |
| 优先级 | P1 |
| 状态 | 待修复 |
| 发现版本 | RuoYi-Vue 3.9.3 |
| 发现日期 | 2026-12-15（并行跑用例时复现） |
| 关联用例 | ON-02（`pytest -n 4` 下偶发） |
| 环境 | 本机后端 + Redis 7，4 worker 并行 |

**前置条件**：有在线会话，且列表请求期间有会话过期或被强制下线。

**复现步骤**
1. `pytest -n 4` 跑在线用户相关用例，同时有其他 worker 登录/退出。
2. 观察 `/monitor/online/list` 响应与 `sys-error.log`。

**期望结果**：已失效的会话被跳过，接口始终返回 200。

**实际结果**：接口返回 500；日志记录 `NullPointerException: Cannot invoke "LoginUser.getUser()" because "user" is null`。

**证据**
- `C:\home\ruoyi\logs\sys-error.log` 第 152462 行起，堆栈落在 `SysUserOnlineController.list(SysUserOnlineController.java:58)`。
- 用例 ON-02 在并行下偶发失败。

**影响范围**：页面加载时总会有人掉线，这是必然事件而不是偶发；大连锁下 500 会进一步放大（前端重试 → 更多扫描）。

**建议修复**：`list` 里对 `user == null` 直接 `continue`；`selectOnlineByIpaddr` / `selectOnlineByInfo` 同样要接受 null。更彻底的做法是逐 key 取值后统一判空再组装。

**回归方式**：ON-02 恢复在 `-n` 下执行，连续多轮无 500。

## 4. 全量缺陷索引

低风险条目未单独展开，证据与修复建议见 [TEST_DESIGN.md](TEST_DESIGN.md) 第 9 节。

| 编号 | 标题 | 级别 | 优先级 | 状态 | 关联用例 |
|---|---|---|---|---|---|
| F-01 | 默认普通角色持有 85 个菜单权限，含增删改 | 高 | P0 | 已验证修复（本机已执行，上游种子未改） | 无直接用例（SQL/接口复核） |
| F-02 | 登录锁定按用户名计数，可被用来锁死任意已知账号 | 中 | P1（公网 P0） | 待修复 | L-06 ~ L-08 |
| F-03 | 操作日志异步落库，失败静默、无归档策略 | 中 | P1 | 待修复 | G-01 ~ G-04 |
| F-04 | `/system/config/configKey/{key}` 把值放在 `msg` 而非 `data` | 低 | P2 | 待修复 | CF-04 |
| F-05 | 禁用账号提示与其他失败登录不同，可探测账号是否被禁用 | 低 | P2 | 待修复 | L-09、L-10 |
| F-06 | `POST /system/role` 静默忽略 `deptIds`，自定义数据范围实际为空 | 低 | P1 | 待修复 | D-01 |
| F-07 | 新增用户不传密码时抛底层异常 `rawPassword cannot be null` | 低 | P2 | 待修复 | V-08 |
| F-08 | 分页参数无上限，单请求可拉全表 | 中 | P1 | 待修复 | V-09 ~ V-11 |
| F-09 | 删除/停用用户不撤销已签发 token | 中 | P0 | 已验证修复（本地补丁，CI 仍 xfail） | W-05、W-07 |
| F-10 | 角色/用户逻辑删除但关联表物理删除，恢复后权限丢失 | 低 | P2 | 待修复 | R-05 |
| F-11 | 本人改密不撤销其他已登录会话 | 中 | P0 | 已验证修复（本地补丁，CI 仍 xfail） | PR-06 |
| F-12 | `/system/post/optionselect` 缺少权限注解 | 低 | P2 | 待修复 | PO-07 |
| F-13 | `GET /system/notice/{id}` 缺少权限注解 | 低 | P2 | 待修复 | NO-05 |
| F-14 | 定时任务控制器缺 `@Valid`，空任务名可入库 | 低 | P2 | 待修复 | JOB-02、JOB-04 |
| F-15 | 代码生成重复导入不去重，之后按表名下载 500 | 中 | P1 | 待修复 | GEN-09 |
| F-16 | 导入不存在的表静默返回成功 | 低 | P2 | 待修复 | GEN-10 |
| F-17 | `/tool/gen/column/{tableId}` 缺 `@PathVariable`，恒返回空 | 低 | P2 | 待修复 | GEN-03 |
| F-18 | 上传大小有 10MB/50MB 两套限制，超限回英文底层文案 | 低 | P2 | 待修复 | UP-05 |
| F-19 | 下载接口失败时仍返回 200 空体，调用方无法区分 | 低 | P2 | 待修复 | UP-10、UP-12 |
| F-20 | 重复提交防护是死代码，写接口会被执行两次 | 中 | P1 | 待修复 | RO-05 |
| F-21 | 畸形请求返回框架英文报错，暴露内部异常类型 | 低 | P2 | 待修复 | RO-01、RO-02 |
| F-22 | 并发新增同名账号全部成功，`user_name` 无唯一索引 | 中 | P0 | 已验证修复（本地补丁，CI 仍 xfail） | RO-07 |
| F-23 | 在线用户列表 TOCTOU 空指针，偶发 500 | 中 | P1 | 待修复 | ON-02 |
| F-24 | 代码生成并发导入撞 MySQL 死锁，响应回显 SQL | 中 | P1 | 待修复 | GEN-03（并行） |

## 5. 状态与回归约定

缺陷修复后用用例判定，不靠人工点一遍。`xfail(strict=False)` 与缺陷一一对应：修好后从 `xfailed` 变成 `XPASS`，不会把构建打红，但会在报告里显式列出。当前 P0 四条都已在本地闭环：F-22、F-09、F-11 打补丁后转 XPASS（见 [fixes/](fixes/)），上游原版仍让 CI 记录为 `xfailed`；F-01 是种子数据问题，用 `fixes/F-01-common-role-least-privilege.sql` 收窄为只读后靠 SQL 与接口复核，没有 xfail 用例可翻转。

```powershell
# 回归已确认缺陷
.\.venv\Scripts\python.exe -m pytest tests/test_user_lifecycle.py::test_deleted_user_token_is_rejected tests/test_user_lifecycle.py::test_disabled_user_token_is_rejected tests/test_profile.py::test_update_password_revokes_other_sessions tests/test_robustness.py::test_concurrent_duplicate_username -q

# 回归分页与重复提交
.\.venv\Scripts\python.exe -m pytest tests/test_input_validation.py tests/test_robustness.py -q
```

关闭标准：对应用例通过（或从 XPASS 转 PASS 并删掉 xfail 标记），且按「复现步骤」手工复核一次现象消失。F-22、F-09、F-11 已按这个流程走完：补丁应用后对应用例转 XPASS，`--runxfail` 下 PASSED，全量 179 passed / 4 xpassed。上游若依发布新版本时，先按本文件重跑一遍重点缺陷，再决定是否保留对应条目。
