# 若依系统管理模块测试设计

> 测试范围、准出标准、里程碑与风险应对见 [TEST_PLAN.md](TEST_PLAN.md)；本文件负责设计与用例细节。

## 1. 被测系统

| 项 | 值 |
|---|---|
| 系统 | RuoYi-Vue 3.9.3（`springboot3` 分支，Spring Boot 3.5.x + JDK 17） |
| 后端 | http://localhost:8080 |
| 前端 | RuoYi-Vue3（Vue 3 + Vite + Element Plus，http://localhost） |
| 数据库 | MySQL 8.0，库 `ry-vue`，31 张表（业务 20 + 定时任务 11） |
| 缓存 | Redis 7（验证码、token、登录失败计数） |
| 默认账号 | admin / admin123 |

## 2. 测试范围

本期覆盖「系统管理」模块的接口层，外加登录、用户管理、权限渲染三条主线的浏览器端到端：

| 子模块 | 接口前缀 | 说明 |
|---|---|---|
| 登录认证 | `/login`、`/getInfo`、`/captchaImage` | 换 token、权限信息、未授权拦截 |
| 登录安全 | `/login` + Redis `pwd_err_cnt:*` | 失败计数、账号锁定、验证码一次性、禁用/删除账号、token 生命周期 |
| 权限边界 | `/system/**` | 无权限 403、按钮级权限（能查不能改），且请求不产生数据 |
| 数据权限 | `/system/user/list`、`/system/dept/list` + 用户写接口 | 自定义部门、本部门及以下、仅本人三种范围；读列表与按 ID 改/删/重置密码/改状态 |
| 入参校验 | `/system/user` 新增 | 邮箱格式、长度上限、唯一约束、XSS 清洗与拦截、缺密码 |
| 分页边界 | `/system/user/list` | pageNum 为 0/负数/超界，pageSize 为 0/负数 |
| 用户管理 | `/system/user` | 列表、详情、新增、修改、删除；账号生命周期（登录、授权、启停用、重置密码） |
| 角色管理 | `/system/role` | 新增/修改（含菜单集）、删除保护、在线用户权限刷新 |
| 部门管理 | `/system/dept`、`/system/user/deptTree` | 子部门与层级树、改名、同上级重名、删除保护 |
| 菜单管理 | `/system/menu` | 新增层级、同上级重名、上级环路校验、删除保护、角色菜单树、排序 |
| 导入导出 | `/system/user/importTemplate`、`/system/user/importData`、`/system/user/export` | 模板列、导入新增/重复/覆盖、导出内容与导出权限 |
| 基础数据 | `/system/dict`、`/system/config` | 字典类型/字典数据/参数的增改删、Redis 缓存刷新、内置参数删除保护 |
| 角色授权用户 | `/system/user/authRole`、`/system/role/authUser/**`、`/system/role/deptTree/**` | 用户已分配/未分配角色回显、批量分配与取消、数据权限部门树、停用角色后的权限回收 |
| 在线用户 | `/monitor/online/list`、`/monitor/online/{tokenId}` | 会话列表、强制下线立即失效、监控权限 |
| 个人中心 | `/system/user/profile` | 本人资料查询/修改、改密与登录缓存同步 |
| 登录日志 | `/monitor/logininfor` | 失败登录落库、按条件查询、删除/清空、账号解锁 |
| 登录用户路由 | `/getRouters` | 按角色菜单裁剪的路由树 |
| 岗位管理 | `/system/post` | 岗位增改查、名称/编码唯一、删除保护与物理删除、下拉接口 |
| 通知公告 | `/system/notice` | 公告增改查删、标题校验、已读标记、已读用户列表、详情接口权限 |
| 定时任务 | `/monitor/job`、`/monitor/jobLog` | 任务增改查删、cron 与调用目标校验、启停、立即执行、调度日志 |
| 监控页 | `/monitor/cache`、`/monitor/server` | 缓存概览/键值/清理、服务器 CPU/内存/JVM/磁盘、监控权限 |
| 操作日志 | `/monitor/operlog` | 异步日志落库、按条件导出、按 ID 删除、清空 |
| 代码生成 | `/tool/gen` | 导入业务表、生成配置编辑、字段/详情查询、预览与 zip 下载、删除配置、导入重复与权限 |
| 文件上传/下载 | `/common/upload`、`/common/uploads`、`/common/download/**`、`/system/user/profile/avatar` | 单/多文件上传与落盘、扩展名/文件名/大小校验、头像更新、本地资源与通用下载 |
| 健壮性 | 各写接口 + `/system/user`、`/system/notice` | 畸形 JSON、错误 Content-Type、未知字段、重复提交、并发写同一用户/同一账号 |
| 接口契约 | `/login`、`/getInfo`、`/getRouters`、`/system/user/list`、`/system/user/{id}`、`/system/role/list`、`/system/dict/data/type/{type}`、`/monitor/server` | JSON Schema（Draft 2020-12）校验响应结构，与具体数据无关；另有 3 条自测证明契约会拦坏数据 |
| 性能基线 | `/login`、`/getInfo`、`/getRouters`、`/system/user/list`、`/system/dept/list`、`/system/role/list`、`/system/dict/data/type/{type}`、`/monitor/server` | Locust 按真实使用配比压读接口，输出吞吐、P95、失败率并按阈值判定；不压写接口 |
| UI 端到端 | 前端 `http://localhost`（RuoYi-Vue3 + Element Plus） | 登录页验证码链路、用户管理弹窗与列表、菜单/按钮/路由的权限裁剪 |

不在本期范围：代码生成落盘（`genCode` 自定义路径）、超大文件的流式上传，以及性能与安全渗透测试。

## 3. 风险与优先级

| 优先级 | 场景 | 理由 |
|---|---|---|
| P0 | 登录换 token、未授权拦截 | 认证是所有接口的前置，坏了全站不可用 |
| P0 | 无权限角色越权读写 | 权限失控等于任意账号可改系统配置 |
| P0 | 数据权限横向越权 | 有菜单权限但无权看其他部门数据，越权即跨部门数据泄露 |
| P0 | 登出后 token 失效、伪造 token 拦截 | token 无法撤销等于会话泄露后无法止损 |
| P0 | 用户新增/删除落库 | 数据一致性核心，逻辑删除最容易写错 |
| P1 | 连续密码错误锁定账号 | 防爆破是唯一防线，计数失效即安全缺口 |
| P1 | 禁用/删除账号登录拦截 | 账号状态与登录逻辑脱节会让封禁失效 |
| P1 | 用户修改、重复账号校验 | 涉及唯一约束与更新语义 |
| P1 | 用户生命周期与权限即时性 | 授权、停用、改密不生效会让管理员误以为已处置，旧权限或旧口令仍可用 |
| P1 | 角色/部门删除保护 | 误删仍在使用的角色或部门会直接破坏现有账号的权限与归属 |
| P1 | 菜单层级与删除保护 | 菜单是权限来源，父子环路会让树无法渲染；误删被角色引用的菜单会直接削掉线上权限 |
| P1 | 字典/参数缓存刷新 | 接口改成功但缓存没刷新时，页面仍显示旧值，排障时极难发现；字典停用/修改直接影响所有字典下拉 |
| P1 | 停用角色后的权限回收 | 权限在登录时按角色状态快照，停用角色不刷新在线会话；管理员以为封禁已生效，实际旧权限还能用到重登 |
| P1 | 强制下线与会话撤销 | 这是 F-09（删用户不清 token）目前唯一即时补救手段；若 Redis 键没删或旧 JWT 仍能鉴权，应急撤销形同虚设 |
| P1 | 本人改密不撤销其他会话 | 改密只更新当前 token 的缓存，其他已登录会话继续可用；账号泄露后改密无法把攻击者踢下线（F-11） |
| P1 | 账号锁定后的解锁通道 | 锁定 10 分钟内只能靠管理员解锁；解锁接口失效或权限配错会把用户锁在门外 |
| P2 | 路由树与权限不一致 | 权限已收回但路由未裁剪时，前端仍显示菜单入口，用户点进去才 403 |
| P1 | 岗位删除保护 | 岗位被用户引用时误删会破坏用户与岗位的归属关系，必须先解绑用户再删 |
| P2 | 岗位下拉接口权限 | `optionselect` 没有权限注解，任意登录用户可读取全部岗位；是有意开放还是遗漏需要确认 |
| P2 | 公告详情接口免权限读取 | `GET /system/notice/{id}` 没有 `@PreAuthorize`，任意登录用户可按 ID 读公告内容（F-13） |
| P2 | 公告已读记录一致性 | 公告删除后已读记录若不级联清理，`sys_notice_read` 会残留指向已删公告；已读计数也会对不上 |
| P1 | 定时任务调用目标 | 任务执行等于在服务端调用任意 bean 方法，白名单一旦失效就是代码执行入口；执行失败只落调度日志，没有告警 |
| P2 | 定时任务入参校验 | 控制器缺 `@Valid`，空任务名也能入库；名称超长直接落库报错并返回通用「数据处理失败」（F-14） |
| P2 | 一键清空缓存 | `clearCacheAll` 一次清空整个 Redis（含 `login_tokens`、验证码），接口没有二次确认，误操作会让全部在线用户掉线 |
| P2 | 缓存可读登录态 | 有 `monitor:cache:list` 权限即可读取 `login_tokens` 内容，权限分配过宽等于可查看在线用户资料 |
| P1 | 导入覆盖已有账号 | `updateSupport` 打开时按用户名覆盖资料，误开会改掉线上账号；新账号初始密码取自配置，泄露即批量弱口令 |
| P1 | 操作日志落库 | 异步写入，失败时接口仍然返回成功，最容易静默漏记 |
| P1 | 代码生成导入与下载 | 生成配置决定下载的源码内容；同一张表重复导入后按表名查询命中多条记录，预览/下载直接 500，管理员只能手工清理 |
| P2 | 代码生成配置编辑 | 编辑接口的 `@Validated` 在权限校验之前执行，无权限用户也能通过报错文案探测必填字段；字段的列表/查询配置直接影响生成的页面 |
| P2 | 代码生成接口权限 | `tool:gen:*` 权限可读取全库表结构与注释并导出源码，属于结构信息泄露面 |
| P1 | 上传文件与落盘 | 上传是外部内容进入服务端的入口：白名单、文件名长度、大小上限任何一项失效都可能写入危险文件或占满磁盘；上传目录不可写时接口直接失败 |
| P2 | 下载接口异常处理 | `/common/download` 与 `/common/download/resource` 捕获异常后只打日志、仍返回 200 空体，调用方无法区分「文件不存在/非法路径」和「空文件」 |
| P1 | 入参校验与分页边界 | 校验缺失会产生脏数据；pageSize 无上限可一次拉全表 |
| P2 | 重复提交与并发写 | `@RepeatSubmit` 注解在 3.9.3 里没有任何接口使用，重复提交无防护（F-20）；账号唯一性只在应用层查一次，并发新增同名账号能写进多条（F-22），后写覆盖没有版本控制 |
| P2 | 在线用户列表并发 | 会话在 `keys()` 与 `getCacheObject` 之间过期/被强退时，`/monitor/online/list` 对 null 取属性抛 NPE 返回 500（F-23） |
| P2 | 代码生成并发导入 | 两个并发导入同时写 `gen_table_column` 会撞 MySQL 死锁，接口回显底层异常（F-24） |
| P2 | 角色/部门/字典/参数只读查询 | 数据面广但风险低 |

## 4. 测试策略

三层验证，缺一不可：

1. **接口契约**：HTTP 状态码、业务 `code`、返回字段与类型。
2. **数据库断言**：直连 MySQL，证明数据真的落库。例如新增用户的密码必须是 BCrypt 哈希（`$2a$` 开头，不能是明文）；删除是 `del_flag='2'` 逻辑删除。
3. **缓存断言**：从 Redis 读取 `captcha_codes:<uuid>` 实现自动登录，测试无需识别图片；读取 `pwd_err_cnt:<user>` 验证失败计数与锁定 TTL。
4. **权限与安全语义**：区分认证（401，没带 token）与授权（403，登录了但没权限）；单独验证 token 生命周期（登出即失效、伪造 token 401）；再用 `dataScope` 验证横向数据边界（有查询权限但只能看授权部门，且不能按 ID 改/删/重置密码）；所有失败登录用例使用一次性账号，不拿 admin 冒险。
5. **健壮性与并发**：畸形请求应返回可预期的错误体而不是 5xx 白屏；重复提交和并发写要看库里的最终行数与内容，而不是只看接口 code——本项目 F-20 ~ F-24 都是这样发现的。
6. **UI 端到端**：接口通过不代表页面正确。菜单是 `getRouters` 的返回值渲染出来的，按钮是 `v-hasPermi` 加的前端约束，越权路由是动态注册决定的——这三处只有浏览器里能验：菜单只出现授权项、按钮从 DOM 消失、直接敲未授权路由落到 404。验证码同样不 mock，答案仍从 Redis 读，测的是同一条链路。
7. **结构契约（JSON Schema）**：前面五条策略断言的大多是「值对不对」，接口新增字段、把 `int` 悄悄改成 `string` 都不会红。`contracts/schemas/` 另外用 Draft 2020-12 描述 8 个核心接口的结构，严格程度分层：信封层（`code`/`msg`/`data`/`rows`/`total`）不允许出现未声明字段；实体层（user/role/dept/post/dictData）允许后端加业务字段，但类型改错、必需字段消失会红；路由树与监控数据键集固定，整棵树严格。契约文件之间用 `$ref` 复用实体定义，由 `referencing.Registry` 按 `$id` 解析。CT-10 ~ CT-12 故意改坏真实响应，证明这层真的有牙。
8. **性能基线**：Locust 按真实使用配比压读接口（不含写接口），记录吞吐、P50/P95 和失败率，并把阈值写成进程退出码。单接口「很快」说明不了问题——同一轮里固定 1 秒采样 CPU 的 `/monitor/server`、CPU 密集的登录，会把整体 P95 拉出完全不同的形状，见第 10 节。

## 5. 用例清单（191 条：接口 183 + UI 8）

| 编号 | 用例 | 模块 | 优先级 | 断言要点 |
|---|---|---|---|---|
| L-01 | 正确账号密码登录成功 | 登录 | P0 | code=200，返回非空 token |
| L-02 | 错误密码被拒绝 | 登录 | P1 | code=500，msg 含「密码」；一次性账号 |
| L-03 | 验证码错误被拒绝 | 登录 | P1 | code=500，msg 含「验证码」 |
| L-04 | getInfo 返回 admin 资料 | 登录 | P0 | userName=admin，roles=[admin]，权限含 `*:*:*` |
| L-05 | 不带 token 被拦截 | 登录 | P0 | 业务 code=401 |
| L-06 | 连续 5 次密码错误后锁定 | 登录安全 | P0 | 前 5 次统一返回「用户不存在/密码错误」，第 6 次提示锁定，Redis 计数=5、TTL>0 |
| L-07 | 登录成功清零失败计数 | 登录安全 | P1 | 3 次错误后计数=3，登录成功计数键被删除 |
| L-08 | 验证码一次性 | 登录安全 | P2 | 同一 uuid+code 第二次提交返回「验证码」错误 |
| L-09 | 禁用账号登录被拒绝 | 登录安全 | P1 | code=500，msg 含「封禁」 |
| L-10 | 已删除账号登录被拒绝 | 登录安全 | P1 | 与不存在账号返回同一提示「用户不存在/密码错误」，防枚举 |
| L-11 | 登出后旧 token 立即失效 | 登录安全 | P0 | logout 成功后用旧 token 请求 getInfo，code=401 |
| L-12 | 伪造 token 被拒绝 | 登录安全 | P1 | code=401，msg 含「认证失败」 |
| U-01 | 用户列表包含 admin | 用户 | P0 | total≥1，rows 含 admin |
| U-02 | 按 ID 查询详情 | 用户 | P2 | 详情与创建数据一致 |
| U-03 | 新增用户落库 | 用户 | P0 | 库中存在该用户，del_flag=0，密码以 `$2a$` 开头 |
| U-04 | 重复账号被拒绝 | 用户 | P1 | code=500，msg 含「已存在」，库中仅一条 |
| U-05 | 缺少必填字段被拦截 | 用户 | P1 | code=500，msg 含「不能为空」 |
| U-06 | 修改昵称同步落库 | 用户 | P1 | 库中 nick_name 已更新 |
| U-07 | 删除是逻辑删除 | 用户 | P0 | 库中 del_flag='2' |
| W-01 | 新建账号用初始密码登录 | 生命周期 | P0 | 登录成功，getInfo 返回本人信息，permissions 为空 |
| W-02 | 授权后重新登录生效、撤销后收回 | 生命周期 | P0 | 重新登录后 permissions 恰为 `["system:user:list"]`；撤销后 403，`sys_user_role` 清空 |
| W-03 | 接口停用后拒绝登录、启用后恢复 | 生命周期 | P1 | status 落库为 1 时登录提示「封禁」；改回 0 后可再次登录 |
| W-04 | 重置密码后旧密码失效 | 生命周期 | P0 | 密码哈希变化，旧密码返回「用户不存在/密码错误」，新密码可登录 |
| W-05 | 删除用户后旧 token 是否失效 | 生命周期 | P1 | 登录被拒；旧 token 返回 401（见 F-09，本机补丁已通过） |
| W-06 | 修改昵称后重新登录可见 | 生命周期 | P2 | getInfo 返回新昵称（权限与资料按登录时快照） |
| W-07 | 停用用户后旧 token 是否失效 | 生命周期 | P1 | 停用后旧 token 返回 401（F-09 的另一个入口） |
| R-01 | 创建角色菜单关联落库 | 角色 | P1 | `sys_role_menu` 恰为提交的菜单集 |
| R-02 | 修改角色整体替换菜单集 | 角色 | P1 | 旧菜单解绑、新菜单落库，角色名同步更新 |
| R-03 | 角色权限标识重复 | 角色 | P1 | code=500，msg 含「角色权限已存在」，库中仅一条 |
| R-04 | 已分配用户的角色不能删除 | 角色 | P1 | code=500，msg 含「已分配,不能删除」，角色仍在 |
| R-05 | 删除空角色 | 角色 | P2 | 逻辑删除 `del_flag='2'`，`sys_role_menu` 清空，列表 total=0 |
| R-06 | 修改角色菜单刷新在线权限 | 角色 | P0 | 不重新登录，同一 token 的权限从 `system:user:list` 变为 `system:dept:list` |
| T-01 | 新增子部门进部门树 | 部门 | P1 | `deptTree` 父节点 children 含子部门；平铺列表也包含 |
| T-02 | 修改部门名称 | 部门 | P2 | 名称落库，parent_id 不变 |
| T-03 | 同一上级下部门重名 | 部门 | P1 | code=500，msg 含「部门名称已存在」，库中仅一条 |
| T-04 | 有下级部门不能删除 | 部门 | P1 | 警告码 601，msg 含「存在下级部门」，部门仍在 |
| T-05 | 部门下有用户不能删除 | 部门 | P1 | 警告码 601，msg 含「部门存在用户」，部门仍在 |
| T-06 | 空部门可以删除 | 部门 | P2 | code=200，库中查不到该部门 |
| M-01 | 新增目录与子菜单进下拉树 | 菜单 | P1 | 库中 parent_id 正确；`treeselect` 父节点 children 含子菜单 |
| M-02 | 同上级菜单重名 | 菜单 | P1 | code=500，msg 含「菜单名称已存在」，库中仅一条；换上级可同名 |
| M-03 | 上级菜单选自己或子菜单 | 菜单 | P1 | code=500，msg 含「不能选择自己或自己的子菜单」，库中父子关系不变 |
| M-04 | 有子菜单不能删除 | 菜单 | P1 | 警告码 601，msg 含「存在子菜单」，菜单仍在 |
| M-05 | 已分配角色的菜单不能删除 | 菜单 | P1 | 警告码 601，msg 含「菜单已分配」，关联未变 |
| M-06 | 无子菜单且未分配可删除 | 菜单 | P2 | code=200，库中查不到（物理删除） |
| M-07 | 角色菜单树返回已勾选 ID | 菜单 | P1 | `checkedKeys` 含该菜单，`menus` 树含对应 label |
| M-08 | 保存排序更新 order_num | 菜单 | P2 | 两条菜单 order_num 落库；详情接口返回值一致 |
| IE-01 | 导入模板列与后端定义一致 | 导入导出 | P2 | 表头恰为 部门编号/登录名称/用户名称/用户邮箱/手机号码/用户性别/账号状态 |
| IE-02 | 导入新用户并可用初始密码登录 | 导入导出 | P1 | code=200，msg 含「导入成功」；库中 del_flag=0、密码为 BCrypt；用配置的初始密码登录成功 |
| IE-03 | 重复账号且未选覆盖时导入失败 | 导入导出 | P1 | code=500，msg 含「已存在」，库中仍只有一条 |
| IE-04 | 勾选覆盖时更新已有用户 | 导入导出 | P1 | msg 含「更新成功」，库中 nick_name 已变为导入值 |
| IE-05 | 导出内容与库中数据一致 | 导入导出 | P1 | Content-Type 为 xlsx；按用户名过滤只有一行，昵称、所属部门匹配 |
| IE-06 | 只有查看权限不能导出 | 导入导出 | P1 | code=403，msg 含「没有权限」 |
| P-01 | 无权限角色查询用户列表 | 权限边界 | P0 | code=403，msg 含「没有权限」 |
| P-02 | 无权限角色 getInfo | 权限边界 | P1 | 能登录，roles 含自定义角色，permissions=[], |
| P-03 | 无写权限的角色新增用户（无权限 / 只读两种角色） | 权限边界 | P0 | 两种角色都 code=403，且库中不产生该用户；一条用例两个 step |
| P-04 | 只挂查看权限的角色可查列表 | 权限边界 | P1 | code=200，permissions 恰为 `["system:user:list"]` |
| D-01 | 自定义数据权限只看授权部门 | 数据权限 | P0 | 只返回授权部门的用户；授权外账号管理员能查到，但该用户看不到 |
| D-02 | 本部门及以下含子部门 | 数据权限 | P1 | 父部门账号能看到子部门用户，看不到兄弟部门用户 |
| D-03 | 仅本人 | 数据权限 | P1 | 同部门同事也不可见，结果只有自己 |
| D-04 | 部门列表受数据权限约束 | 数据权限 | P1 | `/system/dept/list` 只返回授权部门 |
| D-05 | 跨部门按 ID 的详情/修改/删除/重置密码/改状态 | 数据权限 | P0 | 五步全部 code=500 且 msg 含「没有权限访问用户数据」；用例前后 `nick_name/del_flag/password/status` 快照完全一致 |
| V-01 | 邮箱格式非法 | 入参校验 | P1 | code=500，msg 含「邮箱格式不正确」，不落库 |
| V-02 | 账号超过 30 字符 | 入参校验 | P2 | code=500，msg 含长度提示，不落库 |
| V-03 | 昵称超过 30 字符 | 入参校验 | P2 | code=500，msg 含长度提示，不落库 |
| V-04 | 手机号超过 11 位 | 入参校验 | P2 | code=500，msg 含长度提示，不落库 |
| V-05 | 手机号重复 | 入参校验 | P1 | code=500，msg 含「手机号码已存在」，库里仅一条 |
| V-06 | script 标签输入 | 入参校验 | P1 | 服务端清洗后入库，库中无 `<script>` 标签 |
| V-07 | img onerror 输入 | 入参校验 | P1 | code=500，msg 含「脚本字符」，不落库 |
| V-08 | 缺少密码 | 入参校验 | P1 | code=500 且不落库（返回底层异常文案，见 F-07） |
| V-09 | pageNum=0/-1 | 分页边界 | P2 | 按第一页返回，total 不变 |
| V-10 | pageNum 超出总页数 | 分页边界 | P2 | 合理化后按最后一页返回，total 不变 |
| V-11 | pageSize=0/-1 | 分页边界 | P2 | 不报错，rows 为空，total 仍返回 |
| DT-01 | 新增字典类型与数据写缓存 | 字典 | P1 | 库中有类型与数据；`/data/type` 可查；Redis `sys_dict:<type>` 含新数据 |
| DT-02 | 字典类型重复 | 字典 | P1 | code=500，msg 含「字典类型已存在」，库中仅一条 |
| DT-03 | 有数据的字典类型不能删 | 字典 | P1 | code=500，msg 含「已分配,不能删除」，类型仍在 |
| DD-01 | 同类型字典值唯一 | 字典 | P1 | 同类型重复值 500「字典值在该字典类型内已存在」；不同类型可复用 |
| DD-02 | 停用字典数据后不再返回 | 字典 | P1 | `/data/type` 不再返回；Redis 缓存同步不含该数据 |
| DD-03 | 删除字典数据同步缓存 | 字典 | P1 | 库中删除；接口与 Redis 缓存都不再含该数据 |
| CF-01 | 参数增改即时刷新缓存 | 参数 | P1 | 新增后 Redis 有值；改值后 `configKey` 接口与 Redis 都是新值 |
| CF-02 | 内置参数不能删除 | 参数 | P1 | code=500，msg 含「内置参数」「不能删除」，库中仍在 |
| CF-03 | 刷新参数缓存从库重载 | 参数 | P2 | 先污染缓存值，调 refreshCache 后恢复为库中值 |
| CF-04 | configKey 接口的值在 msg 里 | 参数 | P2 | 与 `sys_config` 一致，`data` 为空（F-04 的契约断言） |
| RA-01 | 用户授权角色回显 | 角色授权 | P1 | PUT authRole 后 GET 返回 user 资料；已分配角色 flag=true、未分配 flag=false；关联表 1 条 |
| RA-02 | 已分配/未分配列表联动 | 角色授权 | P1 | 分配前未分配 total=1；分配后已分配 1、未分配 0；取消后关联为 0 |
| RA-03 | 批量分配与批量取消 | 角色授权 | P1 | 两个用户 selectAll 后关联 2 条；cancelAll 后 0 条 |
| RA-04 | 角色数据权限部门树回显 | 角色授权 | P2 | checkedKeys 含授权部门，deptTree 节点 label 与部门名一致 |
| RA-05 | 停用角色后重登权限被收回 | 角色授权 | P0 | 停用后重新登录 permissions=[]；启用并重登恢复 `["system:user:list"]` |
| ON-01 | 在线列表按用户名查到会话 | 在线用户 | P1 | userName、deptName 匹配，tokenId 非空 |
| ON-02 | 强制下线后 token 立即失效 | 在线用户 | P0 | 强退后旧 token 请求 getInfo 返回 401，在线列表 total=0 |
| ON-03 | 无监控权限不能查看或强退 | 在线用户 | P1 | 列表与强退均 403「没有权限」 |
| PR-01 | 查询个人信息 | 个人中心 | P2 | data 中 userName/nickName/deptId 与账号一致；roleGroup/postGroup 在顶层且为空串 |
| PR-02 | 修改资料只改四个字段 | 个人中心 | P1 | 昵称/邮箱/手机号/性别接口与库都变；userName、deptId 不变 |
| PR-03 | 邮箱或手机号与他人重复 | 个人中心 | P1 | 500「邮箱账号已存在」/「手机号码已存在」，库中资料不变 |
| PR-04 | 旧密码错误或新旧密码相同 | 个人中心 | P1 | 500 对应文案，密码哈希不变 |
| PR-05 | 本人改密成功 | 个人中心 | P0 | 哈希变化、pwd_update_date 落库、isDefaultModifyPwd 转 false；旧密码登录失败、新密码成功 |
| PR-06 | 改密后其他会话应失效 | 个人中心 | P0 | 旧 token 返回 401，当前 token 仍可用（见 F-11，本机补丁已通过） |
| LL-01 | 清空登录日志 | 登录日志 | P2 | 接口 200，sys_logininfor 清空 |
| LL-02 | 失败登录落库并可按用户名查询 | 登录日志 | P1 | 异步落库 status=1、msg 含「密码」；接口 total=1 且字段一致 |
| LL-03 | 按 infoId 删除登录日志 | 登录日志 | P1 | 库中记录删除，按用户名查询 total=0 |
| LL-04 | 锁定后调解锁接口可立即登录 | 登录日志 | P0 | 5 次错误计数=5、正确密码报锁定；unlock 后 Redis 键删除、错误密码回到普通失败、正确密码可登录 |
| LL-05 | 无监控权限不能查/删/清/解锁 | 登录日志 | P1 | 四个接口均 403 |
| RT-01 | admin 路由树 | 登录用户路由 | P1 | 含 /system、/system/user、/system/role，节点都有 name/path/meta.title |
| RT-02 | 路由按角色菜单裁剪 | 登录用户路由 | P1 | 只授权目录+用户管理：含 /system/user，不含 /system/role、/system/menu |
| RT-03 | 无菜单权限路由为空 | 登录用户路由 | P2 | data=[] |
| PO-01 | 新增岗位落库并出现在列表/下拉 | 岗位 | P1 | 库中字段正确；list total=1；optionselect 含该 ID；详情一致 |
| PO-02 | 岗位名称/编码唯一 | 岗位 | P1 | 500「岗位名称已存在」/「岗位编码已存在」，各自只留一条 |
| PO-03 | 修改岗位 | 岗位 | P2 | 名称/编码/排序/状态落库，详情同步 |
| PO-04 | 已分配用户的岗位不能删 | 岗位 | P1 | 500「已分配,不能删除」，岗位仍在；删用户解绑后可删 |
| PO-05 | 空岗位物理删除 | 岗位 | P2 | 200，库中查不到（sys_post 无 del_flag） |
| PO-06 | 岗位必填字段 | 岗位 | P2 | 缺名称/编码/排序均 500 且不落库 |
| PO-07 | 岗位权限 | 岗位 | P1 | list/create 403；optionselect 登录即可 200（F-12） |
| NO-01 | 新增公告落库并可从列表/详情查到 | 通知公告 | P1 | 库中标题/类型/状态/create_by 正确；列表 total=1；详情内容一致 |
| NO-02 | 修改公告标题、类型、内容和状态 | 通知公告 | P2 | 四字段落库（`notice_content` 为 longblob） |
| NO-03 | 删除公告级联清理已读记录 | 通知公告 | P1 | 删除后库中无公告，`sys_notice_read` 中该公告记录为 0 |
| NO-04 | 公告标题为空、超长或含脚本字符 | 通知公告 | P1 | 500 且文案分别为「不能为空」「不能超过50个字符」「不能包含脚本字符」，不落库 |
| NO-05 | 公告接口权限 | 通知公告 | P1 | list/add/edit/remove 均 403；getInfo 200（F-13） |
| NO-06 | listTop 未读→markRead→已读 | 通知公告 | P1 | 标记前 isRead=false，标记后 true，unreadCount 减 1，`sys_notice_read` 1 条 |
| NO-07 | markReadAll 批量标记 | 通知公告 | P2 | 两条公告都转为已读，各落 1 条已读记录 |
| NO-08 | 已读用户列表 | 通知公告 | P2 | 按 searchValue 查到阅读人，userId/userName/nickName/deptName/readTime 正确 |
| JOB-01 | 新增任务落库并可从列表/详情查到 | 定时任务 | P1 | 库中字段正确；提交 status=0 但入库为 1（强制暂停）；详情 nextValidTime 非空 |
| JOB-02 | 缺少调用目标、缺少 cron、名称超长 | 定时任务 | P2 | 均 500 且不落库；缺目标报底层 `Cannot load from object array`，缺 cron 报 `cronExpression cannot be null`，超长报「数据处理失败」 |
| JOB-03 | 非法 cron 表达式 | 定时任务 | P1 | 500「Cron表达式不正确」，不落库 |
| JOB-04 | 任务名称为空也能新增 | 定时任务 | P2 | 200 且库中 job_name=''（@NotBlank 未生效，F-14），用例删除脏数据 |
| JOB-05 | 调用目标安全校验 | 定时任务 | P1 | rmi/ldap/http、`org.springframework` 违规包、白名单外 bean 五类均 500 且不落库 |
| JOB-06 | 修改任务 | 定时任务 | P2 | 名称/cron/调用目标/并发策略/备注落库，详情一致 |
| JOB-07 | 启停切换 | 定时任务 | P1 | changeStatus 0/1 与库中 status 同步 |
| JOB-08 | 立即执行一次 | 定时任务 | P1 | 暂停任务也可 run；10 秒内 `sys_job_log` 出现 job_id 水位后的记录，status=0、message 含耗时；任务状态不变 |
| JOB-09 | 删除任务 | 定时任务 | P1 | 库中删除；再 run 返回 500「任务不存在或已过期」 |
| JOB-10 | 调度日志查询与删除 | 定时任务 | P2 | 按 jobName 查到刚产生的日志；按 jobLogId 删除后库中为 0 |
| JOB-11 | 任务权限 | 定时任务 | P1 | list/get/add/edit/remove/changeStatus/run/日志 全部 403 |
| MON-01 | 缓存概览 | 监控页 | P2 | info 含 redis_version、dbSize 为整数、commandStats 非空且值为数字 |
| MON-02 | 缓存名称列表 | 监控页 | P2 | 恰为七个内置命名空间，remark 均非空 |
| MON-03 | 缓存键与值 | 监控页 | P1 | `getKeys` 含种子参数键；`getValue` 的 cacheValue 反序列化后与库中值一致 |
| MON-04 | 删除单个缓存键后重载 | 监控页 | P1 | 删除后 Redis 键消失；再调参数接口从库重载并写回缓存 |
| MON-05 | 按前缀清理缓存 | 监控页 | P2 | 自定义命名空间的两个键都能查到，清理后 Redis 中都不存在 |
| MON-06 | 服务器信息 | 监控页 | P2 | cpu/mem/jvm/sys/sysFiles 五块齐全，cpuNum≥1、mem.total>0、磁盘项有名称 |
| MON-07 | 监控权限 | 监控页 | P1 | 无权限角色访问缓存与服务器接口均 403 |
| G-01 | 操作日志落库，并能在列表接口查到同一条 | 日志 | P1 | sys_oper_log 中 business_type=1、status=0、oper_name=admin；列表接口返回同一 operId |
| G-02 | 导出操作日志 | 日志 | P1 | Content-Type 为 xlsx；按 title=用户管理 过滤后每行「操作模块」一致 |
| G-03 | 按 operId 删除日志 | 日志 | P1 | 接口 200，库中该记录为 0 |
| G-04 | 清空操作日志 | 日志 | P2 | 接口 200，水位以下的旧记录全部清除（清空动作自身的新日志除外） |
| GEN-01 | 数据库表列表随导入变化 | 代码生成 | P2 | 导入前按表名过滤 total=1 且表注释正确；导入后同一过滤 total=0 |
| GEN-02 | 导入落库与字段推导 | 代码生成 | P1 | `class_name`/`business_name`/`function_name` 推导正确；4 个字段的 Java 类型、主键与自增标记正确 |
| GEN-03 | 生成配置详情 | 代码生成 | P2 | data 含 info/rows/tables；字段顺序与建表一致 |
| GEN-04 | 修改生成配置 | 代码生成 | P1 | 功能名与字段 `is_list` 落库；缺表描述返回 500「表描述不能为空」 |
| GEN-05 | 预览生成代码 | 代码生成 | P2 | data 按模板返回；实体类模板含类名与包路径 |
| GEN-06 | 下载生成代码 | 代码生成 | P1 | 响应为 zip（Content-Disposition=ruoyi.zip），实体类源码含类名 |
| GEN-07 | 批量下载两张表 | 代码生成 | P2 | zip 内同时含两个表的实体类文件 |
| GEN-08 | 删除生成配置 | 代码生成 | P1 | gen_table/gen_table_column 记录清空，业务表保留并重新出现在数据库表列表 |
| GEN-09 | 重复导入同一张表 | 代码生成 | P1 | 重复导入仍返回 200 并产生第二条配置；按表名下载返回 500「数据处理失败」（F-15） |
| GEN-10 | 导入不存在的表 | 代码生成 | P2 | 返回 200 但库中无配置，属于静默成功（F-16） |
| GEN-11 | 生成配置权限 | 代码生成 | P1 | list/dbList/column/import/update/delete/preview/download/batch 均 403 |
| UP-01 | 上传单个文件 | 文件上传下载 | P1 | code=200；`/profile/upload/` 下文件存在且字节一致；匿名访问 `/profile/**` 返回同样内容 |
| UP-02 | 一次上传多个文件 | 文件上传下载 | P1 | `fileNames` 为两个逗号分隔值，两个文件都落盘且可访问 |
| UP-03 | 扩展名不在白名单 | 文件上传下载 | P1 | code=500，msg 含「后缀[exe]不正确」 |
| UP-04 | 原文件名超过 100 字符 | 文件上传下载 | P2 | code=500，msg 含「上传的文件名最长100个字符」 |
| UP-05 | 超过 multipart 上限 | 文件上传下载 | P1 | 11MB 文件 code=500，msg 为底层英文「Maximum upload size exceeded」（F-18） |
| UP-06 | 未登录上传 | 文件上传下载 | P1 | code=401 |
| UP-07 | 上传头像 | 文件上传下载 | P1 | `imgUrl` 以 `/profile/avatar/` 开头；`sys_user.avatar` 与 `getInfo` 同步；第二次上传后旧头像文件被删除 |
| UP-08 | 头像非图片扩展名 | 文件上传下载 | P1 | code=500，msg 含「后缀[txt]不正确」，库中头像不变 |
| UP-09 | 下载已上传资源 | 文件上传下载 | P2 | 内容一致；Content-Type 为 octet-stream，带 attachment |
| UP-10 | 非法资源下载 | 文件上传下载 | P2 | 路径穿越与白名单外后缀都返回 200 空体（F-19） |
| UP-11 | 通用下载并删除源文件 | 文件上传下载 | P2 | 内容一致；`delete=true` 后 download 目录下文件消失 |
| UP-12 | 非法/不存在的下载名 | 文件上传下载 | P2 | 路径穿越与不存在的文件都返回 200 空体（F-19） |
| RO-01 | 非法 JSON 请求体 | 健壮性 | P2 | code=500，msg 含「JSON parse error」，为框架英文原文（F-21） |
| RO-02 | 错误的 Content-Type | 健壮性 | P2 | code=500，msg 含「is not supported」（F-21） |
| RO-03 | 分页参数不是数字 | 健壮性 | P2 | 不报错，按默认分页返回，total 与基线一致、rows 非空 |
| RO-04 | 请求体带未知字段 | 健壮性 | P2 | 未知字段被忽略，公告正常落库且按标题只查到 1 条 |
| RO-05 | 相同请求连续提交两次 | 健壮性 | P2 | 两次都 200，库里 2 条，重复提交防护未生效（F-20） |
| RO-06 | 两个请求并发改同一用户 | 健壮性 | P2 | 都返回 200，最终昵称为其中之一，后写入者生效 |
| RO-07 | 并发新增同名账号 | 健壮性 | P2 | xfail：唯一性只在应用层检查，4 个并发请求全部成功、库里 4 条（F-22） |
| CT-01 | schema 自身合法且 `$ref` 可解析 | 契约 | P1 | 每个文件都是 Draft 2020-12 且 `$id` 唯一；所有 `$ref` 都能落到已注册的 `$id` 上 |
| CT-02 | 登录响应契约 | 契约 | P1 | 只有 `code`/`msg`/`token` 三个键；`code=200`、token 长度 ≥ 20 |
| CT-03 | getInfo 响应契约 | 契约 | P0 | 六个业务键齐全；`permissions`/`roles` 为字符串数组；`pwdChrtype` 是字符串（实测 `"0"`，不是 int） |
| CT-04 | getRouters 响应契约 | 契约 | P0 | 递归校验整棵树：`name`/`path`/`hidden`/`meta` 必填，`meta` 四键固定，节点不允许扩展键 |
| CT-05 | 用户列表契约 | 契约 | P1 | 分页信封只有 `code`/`msg`/`total`/`rows`；`total` 为非负整数；`rows` 逐行按用户实体校验 |
| CT-06 | 用户详情契约 | 契约 | P1 | `data` 之外另有 `roleIds`/`roles`/`postIds`/`posts` 四个平级键，缺一即红 |
| CT-07 | 角色列表契约 | 契约 | P1 | 信封同用户列表；`status` 只允许 `0/1`、`delFlag` 只允许 `0/2` |
| CT-08 | 字典数据契约 | 契约 | P1 | 数据在 `data` 而不是 `rows`、没有 `total`；`isDefault` 是 Y/N 字符串、`default` 是布尔 |
| CT-09 | 服务器监控契约 | 契约 | P2 | cpu/jvm/mem/sys/sysFiles 五块的键集完全固定，`sysFiles` 每项七个字段 |
| CT-10 | 契约拦住字段类型漂移 | 契约 | P1 | 把真实响应的 `userId` 改成字符串，报错定位到 `rows/0/userId` |
| CT-11 | 契约拦住多余字段 | 契约 | P1 | 给信封塞一个未声明的 `version`，报错点名该字段 |
| CT-12 | 契约拦住必需字段缺失 | 契约 | P1 | 删掉 `total`，报 `'total' is a required property` |
| UI-01 | 真实验证码登录并消费 | UI 登录 | P0 | 进得了后台；Redis 中 `captcha_codes:<uuid>` 登录后已被删除 |
| UI-02 | 验证码错误被拒绝 | UI 登录 | P1 | 页面提示含「验证码」，停在 `/login` |
| UI-03 | 新账号初始密码提示 | UI 登录 | P2 | 弹「您的密码还是初始密码」全屏遮罩，关掉后正常进入 |
| UI-04 | 退出登录后路由守卫拦截 | UI 登录 | P0 | 回到 `/login`；直接打开 `/system/user` 仍被重定向 |
| UI-05 | 页面新增到删除全链路 | UI 用户管理 | P0 | 列表出现、库中昵称与归属部门一致、删除后 `del_flag='2'` |
| UI-06 | 必填校验拦住请求 | UI 用户管理 | P1 | 就地报错、弹窗不关、没有发出 POST |
| UI-07 | 只授权菜单时三处收窄 | UI 权限 | P0 | 侧边栏只有授权项；新增/删除按钮不在 DOM；`/system/role` 落 404 |
| UI-08 | 无菜单角色只剩首页 | UI 权限 | P1 | 侧边栏只剩 `constantRoutes` 的首页；`/system/user` 落 404 |

## 6. 测试数据设计

- 用户名、昵称、角色 key、部门名都带 6 位随机后缀，手机号也从随机数生成；若依会校验手机号唯一，写死号码会让同一用例里的第二个账号 500。
- 每条用例创建的用户、角色、部门在 teardown 中「接口删除 + SQL 物理删除」，并清理 `sys_user_role` / `sys_role_menu` / `sys_role_dept` 关联表；跑完可用 `select count(*) from sys_user where user_name like 'auto_%'`、`sys_role`（role_key）、`sys_dept`（dept_name）验证零残留。
- 数据权限用例现场建部门、角色和账号：自定义范围（`data_scope=2`）要额外调用 `PUT /system/role/dataScope` 才会写 `sys_role_dept`，`POST /system/role` 只落角色和菜单（见 F-06）。
- XSS 输入先被全局过滤器清洗、再走 `@Xss` 校验：`<script>alert(1)</script>` 会以清洗后的 `alert(1)` 入库，`<img onerror=...>` 则被校验拒绝；用例按这个顺序断言。
- 登录锁定：同一账号连续 5 次密码错误后锁 10 分钟。会话开始时清空 `pwd_err_cnt:admin` 只是兜底；所有负向登录用例都用一次性账号（`lockout_user`），teardown 删除其计数键，避免留下 10 分钟残留。
- 权限用例不用种子里的「普通角色」（它默认有 85 个菜单权限），而是现场创建 `menuIds=[]` 的角色，保证测的是真正的无权限边界。
- 角色和权限在登录时快照进 `LoginUser`（Redis 的 `login_tokens:*`），改权限、改状态、改资料后都要重新登录再断言，否则读到的是旧快照。`user_factory` 的 teardown 会顺带删除 `pwd_err_cnt:<userName>`，因为生命周期用例会故意用错密码登录。
- 例外是角色改菜单：`SysRoleServiceImpl` 改完角色会调 `tokenService.refreshPermissionByRoleId` 扫描该角色的在线用户并刷新权限缓存，所以 R-06 故意不重新登录。
- 角色删除和用户一样是逻辑删除（`del_flag='2'`），但 `sys_role_menu` 关联被物理删除——恢复角色不会带回菜单授权（F-10）。用例按「行还在、关联没了、列表查不到」三处断言。
- `/system/dept/list` 返回平铺列表，层级由前端拼；要验父子关系用 `/system/user/deptTree`（TreeSelect 结构，字段为 id/label/children）。
- 部门用例的子部门也通过 `dept_factory` 创建，teardown 按创建逆序删除，先子后父，避免父部门卡在「存在下级部门」的保护上。
- 菜单名称唯一约束是 `(menu_name, parent_id)`，但路由名称全局唯一、根目录 `path` 也唯一，所以菜单用例的名称、路径、路由名都带随机后缀；否则第二条数据会被「路由名称或地址已存在」挡掉。
- `sys_menu` 没有 `del_flag`，删除是物理删除；用例 teardown 先清 `sys_role_menu` 关联，再按创建逆序删（先子后父）。有子菜单或已分配角色时删除返回警告码 601，和部门一致。
- 菜单层级用 `/system/menu/treeselect`（TreeSelect：id/label/children）；角色勾选状态用 `/system/menu/roleMenuTreeselect/{roleId}`（checkedKeys + menus 全量树）。
- 字典与参数的缓存键是 `sys_dict:<dictType>`、`sys_config:<configKey>`（前缀来自 `CacheConstants`）。字典数据增删改会重写该类型的缓存列表，`/data/type` 只返回 `status='0'` 的数据；参数新增/修改会直接写缓存，删除会清缓存。
- 字典类型只有在「无任何字典数据（含停用）」时才允许删除，否则报「已分配,不能删除」；删除走物理删除。参数分内置（`config_type='Y'`）与自定义，内置参数接口删不掉，用例清理时只能直接 SQL 删除。
- `DELETE /system/dict/type/refreshCache`、`DELETE /system/config/refreshCache` 是「清空 + 从库重载」，用例先把缓存键改成脏值再刷新，验证真的从库里重建。
- 角色授权用户接口只写 `sys_user_role`，`PUT /system/user/authRole` 和 `PUT /system/role/changeStatus` 都不会像改角色菜单那样刷新在线权限；RA-05 在每次状态变化后重新登录，用 `getInfo` 的 permissions 断言回收与恢复。
- 在线用户列表按 `login_tokens:*` 扫描，行里的 tokenId 就是 Redis 键后缀；强制下线直接删键，所以同一 JWT 再请求会 401。列表支持 userName 精确过滤，用例按用户名查自己的会话，不受其他登录残留干扰。
- 登录态也要清：`user_factory` 的 teardown 除了删 `pwd_err_cnt`，还会扫 `login_tokens:*` 按 userName 精确删除；否则接口建的用户被删后 token 会挂到过期，并出现在在线用户列表里。导入产生的账号由 `imported_users` 清理，调用同一函数；`login_as` fixture 也会在用例结束时逐个登出。admin 自身的测试会话不主动删（无法与真实登录区分），交给 token TTL 自然过期。
- 个人中心改资料只接受昵称、邮箱、手机号、性别四个字段，`userName` 和 `deptId` 即使传了也不生效；手机号/邮箱唯一性校验复用用户管理那套逻辑，改资料失败时库里保持原值。
- `updatePwd` 只把新哈希写回当前 token 的登录缓存（`tokenService.setLoginUser`），上游原版不会清理该用户的其他 token；PR-06 用 xfail 记录「改密后其他会话仍有效」（F-11），本机补丁补了一次 `revokeUserTokens(userId, 当前token)` 后转 XPASS。改密会写 `pwd_update_date`，`getInfo` 的 `isDefaultModifyPwd` 从 true 变 false。
- 登录日志是 `AsyncManager` 异步落库，按 `info_id` 轮询等待；`clean` 会清空整张表，用例放在文件最前面执行，先留 0.5 秒让前序异步日志落完再清，避免删完又被追加。
- 解锁接口清的是 `pwd_err_cnt:<userName>`；锁定期间即使密码正确也报锁定，解锁后错误密码回到普通的「密码错误」提示，正确密码可立即登录。
- `getRouters` 只返回目录（M）和菜单（C），父目录没授权时子菜单不会挂到树上；RT-02 同时授权「系统管理」目录（1）和「用户管理」菜单（100）。
- 头像上传 `/system/user/profile/avatar` 本批未覆盖：本机 `ruoyi.profile` 配的是 `D:/ruoyi/uploadPath`，机器上没有 D 盘，上传必然返回「上传图片异常」；CI 的 Linux 又会把它当相对路径，两边行为不一致，留到文件上传专题（见 §7）。
- `sys_post` 没有 `del_flag`，删除是物理删除；岗位被 `sys_user_post` 引用时抛 `ServiceException`「XX已分配,不能删除」，删除用户会连带清掉岗位关联，所以 PO-04 先删用户再删岗位。
- 岗位名称和编码各自唯一，controller 里先查名称再查编码；用例只改其中一个字段来分别命中两条分支，并断言库里没有多出记录。
- `post_factory` 的 teardown 先尝试接口删除，再直接 SQL 清 `sys_user_post` 和 `sys_post`，避免用例失败时岗位残留卡住后续运行。
- `/system/post/optionselect` 没有 `@PreAuthorize`，登录即可返回全量岗位，用户表单依赖它；PO-07 把「列表/新增 403、下拉 200」的现状一起断言（F-12）。
- 公告已读状态放在 `sys_notice_read`（`(user_id, notice_id)` 唯一），`listTop` 只取最近 5 条正常公告并带 `isRead`，`unreadCount` 也只统计这 5 条；`markRead` 走 `insert ignore`，重复标记不报错也不重复。NO-06 同时断言接口的 isRead 变化与库中记录数。
- 公告删除是物理删除，服务端会顺带删掉 `sys_notice_read` 里的已读记录；NO-03 先建用户标记已读再删公告，确认记录一并清空。`notice_factory` 的 teardown 也按公告 ID 清已读记录，用户侧由 `user_factory` 清。
- `sys_notice.notice_content` 是 longblob，PyMySQL 读出来是 bytes，用例解码后再比较；接口 JSON 里仍是字符串。
- 公告标题有 `@Xss @NotBlank @Size(50)` 校验，但 `noticeType`/`status`/`noticeContent` 没有校验；NO-04 只断言标题三条文案，不假设其他字段会被拦。
- `GET /system/notice/{id}` 没有权限注解，任意登录用户都能按 ID 读公告（F-13）；NO-05 把「增删改 403、详情 200」一起断言。
- 定时任务的 cron 定在凌晨 3 点，跑测试期间不会被调度器自己触发，日志只来自手动 `run`；新增接口固定把 `status` 写成 1（暂停），提交的 0 不生效，但暂停中的任务仍能手动执行。
- `sys_job_log` 没有 `job_id`，只能按 `jobName` 匹配；执行是异步的，用例按 `job_log_id` 水位轮询 10 秒，避免把历史日志当成本次结果。
- 调用目标白名单只允许 `com.ruoyi.quartz.task` 下的 bean（`ryTask`）；用例用 `rmi:`/`ldap:`/`http:`、`org.springframework` 包和 `sysUserServiceImpl` 分别命中四个拒绝分支，并确认不落库。
- 定时任务控制器缺 `@Valid`，`SysJob` 上的 `@NotBlank`/`@Size` 都不生效：空任务名会以 `''` 入库（F-14），名称超长则触发数据库报错并返回通用文案；用例按现状断言并主动删掉空名任务。
- `job_factory` 的 teardown 先调删除接口（同时移除调度器里的 job），再 SQL 清 `sys_job` 与 `sys_job_log`，避免 quartz 里留下拿不到任务行的 jobKey。
- 缓存清理用例只删「可自愈」的键：`sys_config:sys.user.initPassword` 删掉后再调 `/system/config/configKey`，服务会从库重载并写回缓存，断言两边值一致；按前缀清理用自定义 `auto_cache_<随机>` 命名空间，不碰内置数据。
- `getValue` 的回显经过 `SysCache` 构造器处理：`cacheName` 去掉冒号（`sys_config:` → `sys_config`）、`cacheKey` 剥掉前缀（`sys.user.initPassword`），`cacheValue` 是 Redis 里的原始序列化文本，字符串带引号、对象带 `@type`，断言前要反序列化。
- `clearCacheAll` 会清空整个 Redis（含 `login_tokens`、`captcha_codes`），用例不主动调用；权限用例里也不执行它，避免权限注解失效时真的清库。
- 服务器监控只做结构断言（cpu/mem/jvm/sys/sysFiles 与关键字段），不比对具体数值；容器与 CI 环境下的内存、磁盘数值差异很大。
- 操作日志导出按 `title` 精确过滤后解析 xlsx，断言每行「操作模块」一致；删除按 `operId` 定位；`clean` 清空后按「旧 `oper_id` 区间为 0」断言，而不是断言全表为 0——清空动作自身也会异步写一条日志。
- 代码生成用例现场建临时表（`auto_gen_<随机>`，字段 id/name/amount/create_time，注释「自动化代码生成表」）再走 `/importTable` 导入；`gen_source` 的 teardown 先删 `gen_table_column`/`gen_table` 再 drop 表，跑完生成配置和临时表都不应残留。
- 导入时自动推导：类名按 `convertToCamelCase` 转换（`auto_gen_xxx` → `AutoGenXxx`），业务名取最后一个下划线段，功能名是表注释去掉结尾「表」；字段类型 bigint→Long、varchar→String、decimal→BigDecimal、datetime→Date，主键 id 的 `is_pk`/`is_increment` 都是 1。
- 下载是内存 zip（`ruoyi.zip`），断言条目名与实体类源码；不调用 `genCode` 自定义路径——`allowOverwrite` 默认 false，且它会往源码目录写文件。
- `/tool/gen/column/{tableId}` 的 `columnList(Long tableId)` 缺 `@PathVariable`，路径参数绑不上，恒返回空列表（F-17）；前端也没有调用它，字段列表以详情接口的 `rows` 为准。
- 同一张表重复导入会插入第二条 `gen_table`，按表名查询命中多条后下载/生成代码抛 `TooManyResultsException` 并回显「数据处理失败，请联系管理员」（F-15）；导入不存在的表时 `selectDbTableListByNames` 为空，接口静默返回成功（F-16）。
- 上传目录来自 `ruoyi.profile`（默认 `D:/ruoyi/uploadPath`），本机没有 D 盘时用 `subst D: <目录>` 临时映射；CI 的 Linux 把它当相对路径，文件落在 workspace 里。测试按 `RUOYI_PROFILE` 环境变量（默认同默认值）把 `/profile/...` 映射成磁盘路径，比对字节后删除。
- 通用上传的文件名是「日期目录/原名_序列.扩展名」（头像用 UUID），接口返回的 `fileName` 形如 `/profile/upload/2026/12/16/xxx.png`，`url` 为后端地址加 `fileName`；`/profile/**` 在 SecurityConfig 里匿名放行，可直接 GET。
- 扩展名白名单是 `MimeTypeUtils.DEFAULT_ALLOWED_EXTENSION`（图片/Office/压缩包/视频），头像只用 `IMAGE_EXTENSION`；原文件名最长 100 字符。代码里的 50MB 上限被 application.yml 的 10MB 抢先，超限时回显英文底层异常（F-18）。
- 头像上传会更新 `sys_user.avatar` 和当前登录快照，第二次上传时删掉旧头像文件；用例用一次性账号，避免动 admin 的头像。
- `/common/download` 只读 `profile/download/` 下的文件，`delete=true` 下载后删除；两个下载接口都把异常吞掉，非法路径/不存在的文件返回 200 空体（F-19）。
- 上传的文件登记在 `uploaded_files`，用例结束从磁盘删除；Windows 下杀软偶尔短暂占用会让 `delete` 首次失败，用例重复一次下载请求再断言，避免偶发红灯。
- 导入用例不手写 Excel：先调 `/importTemplate` 下载官方模板，再按表头名定位列追加一行上传，模板列变了用例会跟着变。导入产生的账号不经过 `user_factory`，由 `imported_users` 登记后物理删除。
- 导入新账号的初始密码不写死，从 `sys_config` 的 `sys.user.initPassword` 读出再登录，换配置不会误红。
- 导出用 `userName` 精确过滤后解析 xlsx，按表头名取列而不是按下标，避免列顺序调整后断言错位；若依导出的工作簿没有默认样式，openpyxl 会告警，已在模块级忽略。
- 零残留靠两道关：各工厂的 teardown 删自己的数据，`pytest_sessionfinish` 再在主进程按前缀扫一遍（`auto_%`、`自动化%`、`测试部门_%`、`gen_table`、`auto_` 临时表、上传目录里的 `auto_*` 文件），发现残留就打印 `RESIDUE ...` 并让整轮退出码为 1。放在 sessionfinish 而不是 session fixture，是因为 xdist 每个 worker 都会结束自己的会话，那时别的 worker 还在建数据。
- 并发用例每个线程单独建 `RuoYiClient`：`requests.Session` 不保证线程安全；线程用 `threading.Barrier` 对齐起跑，尽量把写操作压到同一瞬间。
- 并行执行（`pytest -n 4`）用 `--dist loadgroup`（pytest.ini 里已配）；会互相踩的三个集群各自钉在一个 worker：操作/登录日志（`logs`，有全局 `clean`）、公告（`notices`，`unreadCount` 是全站聚合值）、代码生成（`generator`，并发导入会死锁）。在线用户用例在 `-n` 下整体跳过（F-23），串行跑法（CI）覆盖。
- 分页边界用例按 `userName=<本次随机前缀>` 过滤后再断言 total，避免并行时别的 worker 增删用户把 total 从 3 变成 4。

## 7. 已知限制

- 依赖本机若依环境（Docker 的 MySQL/Redis + 后端 jar）；CI 中通过 GitHub Actions services + 源码构建复现。
- CI 已跑通全量接口层（run 49829709147，commit `ab32b78`：183 条，179 passed + 4 xfailed，34.29 秒），含契约层 12 条；UI 8 条与性能层不在 CI 范围内。
- 操作日志是异步写入，用例按 `oper_id` 水位 + 本次 `userName` 轮询 10 秒，不再被历史日志假绿。
- `/system/config/configKey/{key}` 把配置值放在 `msg` 字段（Java 方法重载 `success(String)` 导致），断言按实际契约写，不按「想当然」的 `data` 写。
- 部分断言依赖默认种子数据（admin、若依科技、sys_normal_disable），换库或改种子后会红，属预期。
- 删除/停用用户不会撤销已签发的 token（F-09）、本人改密不撤销其他会话（F-11）。W-05、W-07、PR-06 用 `xfail(strict=False)` 记录现状：上游原版下记 `xfailed`，打上 [fixes/F-09-F-11-token-revocation.patch](fixes/F-09-F-11-token-revocation.patch) 后转 XPASS，两种情况都不会误红。
- 导入导出只覆盖 xlsx 模板与单行数据，不测超大文件、多 sheet、公式单元格或 `.xls` 旧格式。
- 头像上传需要写入目录：本机用 `subst D: <目录>` 临时映射出 `D:/ruoyi/uploadPath`（重启后失效），或在启动后端时用 `--ruoyi.profile` 指向可写目录；CI 的 Linux 下同一配置落到工作区相对路径，不需要额外处理。映射不在时 UP-07/UP-08 会失败，其余用例不受影响。
- 登录日志的 `clean` 用例会清空 `sys_logininfor`，这是接口本身的语义；本机跑完全量后只保留本次运行产生的登录记录，历史登录日志会被清掉。
- 操作日志的 `clean` 同理，会清空 `sys_oper_log`；本机跑完全量后审计日志只保留本次运行后续产生的记录。
- `/system/post/optionselect` 没有权限校验（F-12），用例按现状断言；若后续补上权限，PO-07 会变红，需要同步调整。
- `/system/notice/listTop` 的 `unreadCount` 只统计它返回的最近 5 条正常公告，不是全库未读数；用例按这个口径断言，避免把它当成全局未读计数。
- 定时任务只验证手动 `run` 后异步落库的调度日志，不等 cron 自然触发；用例创建的任务 cron 都在凌晨，跑测试期间不会自己执行。
- `clearCacheAll` 未纳入用例：它会清空整个 Redis（含在线会话与验证码），在共享环境里调用等同于让所有人掉线；只验证了其余清理接口。
- 代码生成只验证接口契约、配置落库和 zip 内容，不验证生成的 Java/Vue 代码能否编译运行；`genCode` 自定义路径落盘与 `allowOverwrite` 开关未覆盖，预览/下载都不写本地文件。
- 代码生成用例要现场建表，依赖 MySQL 账号有建表权限（本地与 CI 都是 root）；临时表名统一以 `auto_gen_` 开头，便于残留排查。
- 重复导入产生的第二份配置只靠用例 teardown 清理，不假设接口会拒绝（F-15）；若依日后补上唯一性校验，GEN-09 会变红，需要同步调整。
- 上传用例依赖后端 `ruoyi.profile` 可写：本机没有 D 盘时用 `subst D: <目录>` 临时映射（重启后失效），也可以启动后端时传 `--ruoyi.profile`；CI 的 Linux 会把它当相对路径，不需要额外配置。
- 文件大小只验证 11MB 被拒（multipart 上限 10MB），不测接近上限的成功上传、分级上传或流式处理。
- `/common/download` 的正常路径由测试直接把文件放进 `profile/download/`，不依赖导出接口；导出内容在 IE-05、G-03 单独覆盖。
- 上传/头像用例只清理自己登记的文件；上传目录里历史遗留的文件不在用例清理范围内。
- 并行执行是本地加速手段，不作为通过标准：`pytest -n 4` 约 20 秒（串行约 49 秒），结果 173 passed + 3 skipped + 3 xfail；CI 仍用串行，避免多 worker 抢同一个 Redis/MySQL 带来的偶发红。
- 在线用户 3 条在 `-n` 下整体跳过：该接口依赖全局会话快照，任何 worker 同时登录或强退都可能触发 F-23 的 NPE，跳过比偶发红灯更诚实。
- 残留兜底校验只有在整轮结束、主进程里跑才准确；单独跑某个文件时也同样生效（干净时无输出，脏数据会打印 `RESIDUE` 并返回非零退出码）。
- UI 用例本机需要前端跑在 80 端口（`.\scripts\start-env.ps1 -WithFrontend`）。CI 里由独立的 `ui-test.yml` 跑：起 Vite 并覆盖到 8081 端口（runner 非 root 绑不了 80），只装 Chromium，手动触发 + 每晚定时，不随 push 跑——首次已通过（run 49797675430，8 条 36.77 秒）。
- 新建账号（`pwd_update_date` 为空且 `sys.account.initPasswordModify=1`）每次登录都会弹「您的密码还是初始密码」的全屏遮罩，不关掉后面所有点击都会被挡住；`wait_logged_in` 默认替用例关掉它，只有 UI-03 专门断言它。
- UI 用例建的账号同样以 `auto_ui_` 开头，走 `ui_user` 的 teardown「接口删除 + SQL 物理删除」，纳入残留兜底校验；页面登录留下的 `login_tokens` 由 `user_factory` 按 userName 扫掉。
- UI 只覆盖登录、用户管理、权限渲染三条主线，角色/菜单/字典等页面仍只有接口层；不做视觉回归（截图比对）和浏览器兼容性矩阵，固定 Chromium 无头。
- 契约只覆盖 8 个核心接口，其余接口仍靠字段值断言。实体层是有意宽松的：后端给 user/role 加字段不会被发现（这正是为了不误报），改类型或删必需字段才会红。schema 按 3.9.3 的实际响应写，升级若依后需要人工同步。
- 性能只在本地单机跑：Locust 与被测后端抢同一台机器的 CPU，数字用于横向对比自己的改动，不能当成服务器容量结论；CI 不跑性能（共享 runner 的抖动会让阈值失去意义）。
- 压测只覆盖读接口。写接口压测要先解决数据清理与 F-22（并发新增同名账号）两个问题，否则错误率里混着脏数据，说明不了服务端容量。

## 8. 覆盖矩阵

| 子模块 | 正常路径 | 异常输入 | 认证/权限 | 数据一致性 | 异步/缓存 |
|---|---|---|---|---|---|
| 登录认证 | ✅ L-01、L-04 | ✅ L-02、L-03 | ✅ L-05、L-11、L-12（401） | — | ✅ 验证码读 Redis |
| 登录安全 | — | ✅ L-06 ~ L-10 | — | — | ✅ 计数与锁定 TTL |
| 权限边界 | — | — | ✅ P-01 ~ P-04（403 + 按钮级） | ✅ P-03 不落库 | — |
| 数据权限 | ✅ D-01 ~ D-03（范围可见性） | ✅ D-05（五种写入口） | ✅ 横向越权：读 D-01 ~ D-04，写 D-05 | ✅ D-05 前后快照一致 | — |
| 入参校验 | — | ✅ V-01 ~ V-08（格式/长度/唯一/XSS/必填） | 部分：仅 admin 正向 | ✅ 拒绝时不落库、唯一约束只留一条 | — |
| 分页边界 | ✅ V-09 ~ V-11 | ✅ 0/负数/超界 | — | ✅ total 稳定 | — |
| 用户管理 | ✅ U-01 ~ U-03、U-06、U-07 | ✅ U-04、U-05 | 部分：仅 admin 正向 | ✅ 落库、逻辑删除 | — |
| 用户生命周期 | ✅ W-01 ~ W-07 | ✅ W-03 停用 | ✅ W-02 授权与撤权生效 | ✅ 关联表、密码哈希、库中状态 | ✅ 登录快照，重登后生效 |
| 角色管理 | ✅ R-01、R-02、R-05 | ✅ R-03 | ✅ R-04 删除保护、R-06 在线刷新 | ✅ 角色行 + 菜单关联 | ✅ 改菜单即刷新 `login_tokens` |
| 部门管理 | ✅ T-01、T-02、T-06 | ✅ T-03 | ✅ T-04、T-05 删除保护（601） | ✅ 层级与 parent_id | ✅ deptTree 组装 |
| 菜单管理 | ✅ M-01、M-06、M-08 | ✅ M-02、M-03 | ✅ M-04、M-05 删除保护（601） | ✅ 层级、路由唯一、物理删除 | ✅ treeselect / roleMenuTreeselect |
| 导入导出 | ✅ IE-01、IE-02、IE-04、IE-05 | ✅ IE-03 重复账号 | ✅ IE-06 导出权限（403） | ✅ 导入落库、覆盖生效、导出值对库 | — |
| 字典与参数 | ✅ DT-01、DD-01 ~ DD-03、CF-01、CF-04 | ✅ DT-02、DT-03、CF-02 | 部分：仅 admin 正向 | ✅ 类型/数据/参数落库与删除；CF-04 接口值与库一致 | ✅ 缓存写入、停用、刷新与重载 |
| 角色授权用户 | ✅ RA-01 ~ RA-04 | — | ✅ RA-05 停用角色权限回收 | ✅ `sys_user_role`、`sys_role_dept` | ✅ 登录快照，重登后生效 |
| 在线用户 | ✅ ON-01、ON-02 | — | ✅ ON-03（403）、ON-02（强退即 401） | ✅ 删除 Redis `login_tokens` | ✅ 会话扫描与过滤 |
| 个人中心 | ✅ PR-01、PR-02、PR-05 | ✅ PR-03、PR-04 | ✅ PR-05 改密后旧密码失效；PR-06 其他会话（xfail） | ✅ 四个字段、密码哈希、pwd_update_date | ✅ 当前 token 缓存同步 |
| 登录日志 | ✅ LL-01 ~ LL-04 | ✅ LL-04 锁定与解锁 | ✅ LL-05（403） | ✅ 日志落库、删除、清空 | ✅ 异步轮询、Redis 计数 |
| 登录用户路由 | ✅ RT-01 ~ RT-03 | — | ✅ 按角色菜单裁剪 | — | — |
| 岗位管理 | ✅ PO-01 ~ PO-05 | ✅ PO-02、PO-06 | ✅ PO-07（403，下拉例外） | ✅ 落库、唯一约束、物理删除 | — |
| 通知公告 | ✅ NO-01、NO-02、NO-06 ~ NO-08 | ✅ NO-04 | ✅ NO-05（增删改 403，详情 200） | ✅ 落库、物理删除、已读记录级联 | ✅ 已读标记与未读计数 |
| 定时任务 | ✅ JOB-01、JOB-06 ~ JOB-10 | ✅ JOB-02 ~ JOB-05 | ✅ JOB-11（403） | ✅ 落库、强制暂停、物理删除、调度器同步 | ✅ 执行异步落调度日志 |
| 监控页 | ✅ MON-01 ~ MON-06 | ✅ MON-04 删除后重载 | ✅ MON-07（403） | ✅ 缓存值与库一致、重载写回 | ✅ 直接读 Redis 并清理 |
| 操作日志 | ✅ G-01 ~ G-04 | — | — | ✅ 落库、导出内容、删除与清空 | ✅ 10 秒轮询 |
| 代码生成 | ✅ GEN-01 ~ GEN-08 | ✅ GEN-04 必填校验、GEN-09 重复导入、GEN-10 不存在的表 | ✅ GEN-11（403） | ✅ 配置落库与删除、业务表保留 | ✅ 预览与 zip 下载内容 |
| 文件上传下载 | ✅ UP-01、UP-02、UP-07、UP-09、UP-11 | ✅ UP-03 ~ UP-05、UP-08、UP-10、UP-12 | ✅ UP-06（401） | ✅ 落盘字节、`sys_user.avatar`、旧头像删除 | ✅ 静态资源匿名读取、下载后删除 |
| 健壮性 | ✅ RO-04 未知字段 | ✅ RO-01 ~ RO-03、RO-05 | — | ✅ RO-06、RO-07 并发写落库结果 | ✅ 线程 + barrier 同时发起 |
| 接口契约 | ✅ CT-02 ~ CT-09（8 个核心接口） | ✅ CT-10 ~ CT-12（类型/多余字段/缺字段） | — | — | — |
| UI 端到端 | ✅ UI-01、UI-03 ~ UI-05 | ✅ UI-02、UI-06 | ✅ UI-07、UI-08（菜单/按钮/路由三处） | ✅ UI-05 页面与库双向核对 | ✅ 验证码一次性、登录态复用 |

明确未覆盖：高并发写（只做了 2~4 线程的定向并发）、多客户端顺序一致性、大数据量下的分页性能、大文件导入导出、写接口压测与容量规划（读接口的性能基线见第 10 节）；UI 只覆盖登录、用户管理、权限渲染三条主线，其余页面仍只有接口层。

## 9. 测试发现（风险清单）

本节给全量清单与证据摘要；可流转的缺陷单（模板、6 份完整填写、状态约定）见 [DEFECTS.md](DEFECTS.md)，汇总统计与放行建议见 [TEST_REPORT.md](TEST_REPORT.md) 第 1、5 节。

| 编号 | 级别 | 发现 | 证据 |
|---|---|---|---|
| F-01 | 高 | 默认种子「普通角色」权限过大：85 个菜单，含用户/角色/菜单的增、删、改 | `select count(*) from sys_role_menu where role_id=2` = 85；菜单含 `system:user:add`、`system:role:remove` 等 |
| F-02 | 中 | 登录锁定可被用于拒绝服务：按用户名计数，5 次错误即锁 10 分钟，攻击者可锁定任意已知账号（含 admin） | 实测一次性账号：第 5 次后 `pwd_err_cnt`=5、TTL=600；第 6 次即使密码正确也返回「帐户锁定10分钟」 |
| F-03 | 中 | 操作日志异步落库，失败不影响接口成功，存在静默漏记；`sys_oper_log` 无自动清理策略 | 用例需 10 秒轮询兜底；表无 TTL/归档脚本 |
| F-04 | 低 | `/system/config/configKey/{key}` 把值放在 `msg` 而非 `data`，与其他接口契约不一致 | CF-04 实测：`body["msg"] == "true"`，`body` 中无 `data` |
| F-05 | 低 | 禁用账号返回「用户已封禁」，与不存在/已删除账号的统一提示不同，可用于探测账号是否被禁用 | L-09 实测「用户已封禁」，L-10 中删除与不存在均为「用户不存在/密码错误」 |
| F-06 | 低 | `POST /system/role` 静默忽略 `deptIds`：带 `dataScope=2` 创建角色返回 200，但 `sys_role_dept` 不落库，自定义范围实际为空（查不到任何数据）；必须再调 `PUT /system/role/dataScope` | D-01 首轮实测用户列表为空，查库 `sys_role_dept` 无记录；补调 `/dataScope` 后用例通过 |
| F-07 | 低 | 新增用户不传 `password` 时没有字段校验，直接抛底层异常 `rawPassword cannot be null`，返回给调用方的是实现细节而非业务文案 | V-08 实测 code=500、msg=`rawPassword cannot be null`；`SysUser.password` 无 `@NotBlank` |
| F-08 | 中 | 分页参数无上下限：`pageSize` 可传 100000 一次拉全表；`pageSize<=0` 时 PageHelper 返回空 rows 而非默认值；`pageNum` 超界被静默改到最后一页 | V-09 ~ V-11 实测；`PageDomain.reasonable` 默认 true，代码未限制 `pageSize` 上限 |
| F-09 | 中 | 删除/停用用户不会撤销已签发的 token：账号删除后，旧 token 在过期前（默认 30 分钟）仍能通过鉴权访问接口，只有重新登录才会被拦 | W-05、W-07：删除/停用后登录返回「用户不存在/密码错误」或「封禁」，但旧 token 调 `/getInfo` 仍为 200；`SysUserServiceImpl.deleteUserById` 只做逻辑删除，未清理 `login_tokens:*`，`TokenService` 也只有按 token 删除的 `delLoginUser`。本机补丁（`revokeUserTokens`）验证后 W-05、W-07 转 XPASS，补丁见 `fixes/` |
| F-10 | 低 | 角色/用户删除是逻辑删除，但关联表（`sys_role_menu`、`sys_user_role`）被物理删除；日后若恢复 `del_flag`，菜单授权和角色分配不会跟着回来 | R-05：删除后 `sys_role.del_flag='2'`、`sys_role_menu` 为空、列表 total=0；`SysRoleServiceImpl.deleteRoleByIds` 先删关联再逻辑删除 |
| F-11 | 中 | 本人改密不撤销其他已登录会话：改密后旧 token 仍能通过鉴权，账号泄露后改密无法把攻击者踢下线；与 F-09（删用户不清 token）同源 | PR-06：两个 token 登录后，A 改密成功，B 调 `/getInfo` 仍为 200；`SysProfileController.updatePwd` 只对当前 `LoginUser` 调 `setLoginUser`，没有清理该用户的其他 token。本机补丁验证后 PR-06 转 XPASS |
| F-12 | 低 | `/system/post/optionselect` 没有 `@PreAuthorize`，任意登录用户都能读取全部岗位名称/编码，对只有用户查看权限的角色也开放 | PO-07：无岗位权限的 `restricted_token` 调 list/create 均 403，optionselect 返回 200 且带全量岗位 |
| F-13 | 低 | `GET /system/notice/{id}` 没有 `@PreAuthorize`，任意登录用户都能按 ID 读取公告标题和正文，与列表/增删改的权限控制不一致 | NO-05：无公告权限的 `restricted_token` 调 list/create/update/remove 均 403，getInfo 返回 200 且带公告内容 |
| F-14 | 低 | 定时任务控制器的 `add`/`edit` 缺 `@Valid`，`SysJob` 上的 `@NotBlank`/`@Size` 全部不生效：空任务名能以 `''` 入库，名称超长时才在数据库层报错并返回通用「数据处理失败」；缺 cron/调用目标时抛的是底层异常文案 | JOB-02、JOB-04：空名新增返回 200 且 `job_name=''`；缺 cron 返回 `cronExpression cannot be null`；缺目标返回 `Cannot load from object array ...`；65 字名称返回「数据处理失败，请联系管理员」 |
| F-15 | 中 | 代码生成导入不做去重：同一张表可以重复导入，`gen_table` 出现两条同名记录、字段表翻倍；此后按表名下载或 `genCode` 走 `selectOne` 命中多条，抛 `TooManyResultsException`，接口只回显通用「数据处理失败，请联系管理员」，管理员无法在页面上恢复 | GEN-09：第二次 `/importTable` 返回 200，`gen_table` 2 条、`gen_table_column` 8 条；`GET /tool/gen/download/{tableName}` 返回 500；`selectGenTableByName` 返回 `List` 但方法签名是 `GenTable`，仅取第一条，多行时 MyBatis 抛异常 |
| F-16 | 低 | 导入不存在的表静默成功：`selectDbTableListByNames` 返回空列表时 `importTable` 仍返回 200，不提示表名错误，调用方会以为导入成功 | GEN-10：导入随机表名返回 200，`gen_table` 中无该表记录 |
| F-17 | 低 | `/tool/gen/column/{tableId}` 的 `columnList(Long tableId)` 缺 `@PathVariable`，路径里的 tableId 绑定不上，恒按 null 查询返回空列表；该接口手写的 `TableDataInfo` 也没有 `code` 字段。前端未调用它，属于死接口 | GEN-03：详情接口 rows 返回 4 个字段，而 `/column/{tableId}` 的 total=0、rows=[]；RuoYi-Vue3 源码里没有该接口的调用 |
| F-18 | 低 | 上传大小有两套限制：`application.yml` 的 `max-file-size: 10MB` 先于 `FileUploadUtils.DEFAULT_MAX_SIZE`（50MB）生效，代码里的 50MB 永远走不到；超限时抛 `MaxUploadSizeExceededException`，接口返回英文底层文案「Maximum upload size exceeded」，与业务错误文案不一致 | UP-05：11MB 文件返回 `code=500`、`msg=Maximum upload size exceeded`；10MB 以内正常落盘 |
| F-19 | 低 | `/common/download` 与 `/common/download/resource` 捕获异常后只打日志，接口仍返回 HTTP 200 空体：非法文件名、路径穿越、文件不存在都无法与「空文件」区分，调用方拿不到失败信号 | UP-10、UP-12：`resource=/profile/../application.yml`、`.jsp`、`fileName=../../application.yml`、不存在的文件均返回 200 且 content 为空 |
| F-20 | 中 | 重复提交防护是死代码：`@RepeatSubmit` 与 `SameUrlDataInterceptor` 都在，但 3.9.3 里没有任何控制器使用该注解，`repeat_submit:*` 永远不会写入；网络重试或双击会把业务写两遍 | 全仓 grep `@RepeatSubmit` 无使用；RO-05：同一公告新增连发两次都返回 200，库中 2 条，Redis 无 `repeat_submit:*` 键 |
| F-21 | 低 | 畸形请求的报错是框架英文原文：非法 JSON 返回 `JSON parse error: ...`，错误 Content-Type 返回 `Content-Type 'text/plain;charset=UTF-8' is not supported`，与业务中文文案不一致，也把内部异常类型暴露给调用方 | RO-01、RO-02 实测 `code=500`，msg 为上述英文（异常来自 `HttpMessageNotReadableException` / `HttpMediaTypeNotSupportedException`） |
| F-22 | 中 | 账号唯一性只在应用层检查，`sys_user.user_name` 没有唯一索引：并发新增同名账号全部成功，库里出现多条同名记录；`selectUserByUserName` 按名字取单条，多条时语义不清，登录与列表都可能受影响 | RO-07（xfail）：4 个线程 barrier 同时提交同一 `userName`，4 个请求全部 200，`sys_user` 4 条；`SysUserServiceImpl.checkUserNameUnique` 先查后插，无事务隔离与索引兜底。本地补丁（生成列 + 唯一索引）验证后 RO-07 转 XPASS，补丁见 `fixes/` |
| F-23 | 中 | `/monitor/online/list` 存在 TOCTOU 空指针：先 `keys('login_tokens:*')` 再逐个 `getCacheObject`，会话在这之间过期或被强退时 `LoginUser` 为 null，`user.getUser()` 直接 NPE，接口返回 500；并行跑测试时复现过 | 后端 `sys-error.log`：`NullPointerException: Cannot invoke "LoginUser.getUser()" because "user" is null`，位置 `SysUserOnlineController.list` 第 58 行；`-n 4` 下 ON-02 偶发 500 |
| F-24 | 中 | 代码生成导入不能并发：两个请求同时 `importTable` 时，`gen_table_column` 的批量插入撞 MySQL 死锁，`importTable` 回滚并 500，响应里回显完整 SQL 与堆栈 | `-n 4` 并行时 GEN-03 失败，响应 `msg` 含 `MySQLTransactionRollbackException: Deadlock found` 与 `insert into gen_table_column` 语句 |

处理建议：

- F-01：生产部署时按最小权限重建普通角色；本次测试已改用现场创建的空权限角色验证边界，不再依赖种子角色。本机已用 `fixes/F-01-common-role-least-privilege.sql` 把种子角色收窄为只读（85 → 38 条只读授权，写权限 0），验证记录见 `fixes/README.md`。
- F-02：在网关/WAF 增加按 IP 的登录限流；账号锁定计数可改为「账号 + IP」组合；对 `pwd_err_cnt:*` 的增长做监控；保留登录日志页的解锁入口。
- F-03：增加日志抽样对账（按时间窗或 `oper_id` 水位）；为 `sys_oper_log` 增加归档/清理任务。
- F-04：统一接口返回结构，或在接口文档显式标注该例外。
- F-05：若要求严格防枚举，禁用状态也应返回统一提示；否则接受该差异并在安全基线中登记。
- F-06：调用方按「创建后单独保存数据权限」的两步流程实现；文档中标注 `POST /system/role` 不处理 `deptIds`，或让接口在收到 `dataScope=2` 时校验部门列表。
- F-07：给 `password` 加 `@NotBlank`，或对空密码返回「密码不能为空」；全局异常处理避免把底层异常文本直接回显。
- F-08：对 `pageSize` 设上限（如 500）并给默认值，`pageSize<=0` 时回退默认分页；如需「超界返回空页」，关闭 `reasonable`。
- F-09：删除、停用、重置密码时同步清理该用户的登录缓存（需按 userId 找到 token 后调用 `delLoginUser`，或维护 userId→token 索引）；也可在鉴权过滤器中校验账号状态与 `del_flag`。前端「强制退出」按钮只是弥补手段，不能替代服务端撤销。本机已实现「扫描 `login_tokens:*` + 按 userId 删除」，见 `fixes/F-09-F-11-token-revocation.patch`。
- F-10：若需要「可恢复删除」，关联表也应保留或做级联软删；否则在运维手册里明确「恢复角色后需重新授权菜单」。当前逻辑删除的判断以 `del_flag='0'` 为准，手工恢复时别漏掉关联表。
- F-11：改密时同步清理该用户的其他登录 token（同 F-09，需要 userId→token 索引），或提供「退出所有设备」；当前只能由管理员到在线用户页逐个强制下线。本机补丁保留当前会话、吊销其余会话，见 `fixes/`。
- F-12：确认 `optionselect` 是否是刻意开放给用户表单；若不需要，补 `system:post:list` 或单独权限，并给只有用户管理权限的角色显式授权岗位下拉。
- F-13：确认公告详情是否应当对无 `system:notice:list` 权限的用户开放（前台公告展示可能需要读权限）；若不需要，补 `@PreAuthorize("@ss.hasPermi('system:notice:query')")`，或单独提供一个只读接口给前台使用。
- F-14：给 `add`/`edit` 的 `@RequestBody` 加 `@Valid`，让 `@NotBlank`/`@Size` 生效；`misfirePolicy`/`concurrent`/`status` 也可补 `@Pattern` 约束；全局异常处理避免把 `StringUtils.split(null)` 这类底层异常原文回显。
- F-15：导入前按 `table_name` 查重，已存在时返回明确提示（或覆盖更新）；`selectGenTableByName` 改为按主键/名称 `limit 1` 并在多行时给出业务文案；页面加「重新导入/清理」入口，避免脏配置只能改库。
- F-16：`importTable` 在 `tableList` 为空时返回「未找到可导入的表」，并列出不存在的表名；前端导入前先调 `/db/list` 校验。
- F-17：给 `columnList` 补 `@PathVariable`，并改用 `getDataTable` 统一返回结构；若确认前端不用，直接删除该接口，减少攻击面。
- F-18：把 multipart 上限与 `FileUploadUtils` 的常量对齐（或删掉代码里永远走不到的 50MB 分支），并在全局异常处理里把 `MaxUploadSizeExceededException` 转成中文业务文案（如「上传文件不能超过 10MB」）。
- F-19：两个下载接口失败时返回明确的 `AjaxResult`（文件不存在 404、非法路径 403），只有成功时才写二进制流；前端据此提示而不是静默当成空文件。
- F-20：给需要防重的写接口（新增/修改/导入）补 `@RepeatSubmit`，或由前端按钮防抖 + 服务端幂等键兜底；同时把 `repeat_submit:*` 的写入量纳入监控，确认拦截真的生效。
- F-21：在全局异常处理里把 `HttpMessageNotReadableException`、`HttpMediaTypeNotSupportedException` 转成中文业务文案（如「请求体不是合法的 JSON」「不支持的 Content-Type」），不要回显框架原文。
- F-22：给 `sys_user.user_name` 加唯一索引（若保留逻辑删除，可用 `(user_name, del_flag)` 组合索引并在删除时改写 `user_name` 加后缀）；`checkUserNameUnique` 只作为友好提示，唯一性必须由数据库兜底。
- F-23：`list` 里对 `user == null` 直接 `continue`，`selectOnlineByIpaddr`/`selectOnlineByInfo` 也要能接受 null；页面加载时总会有人掉线，这个空指针是必然事件而不是偶发。
- F-24：导入按表名加分布式锁（或 `gen_table` 唯一索引 + 失败重试），并把 SQL 异常转成通用文案——回显的建表语句和字段注释属于结构信息泄露。

## 10. 性能基线（Locust）

`perf/locustfile.py` 按「一个管理员在后台干一分钟活」建模：每个虚拟用户先走真实验证码登录（答案从 Redis 读），再在六个场景里按权重轮转，请求之间留 0.5~1.5 秒思考时间。

| 场景 | 权重 | 请求 | 建模理由 |
|---|---|---|---|
| 用户管理页 | 5 | `user/list` + `dept/list` + `role/list` | 打开一个页面连发三个请求，按一个任务计 |
| 字典下拉 | 3 | `dict/data/type/{type}` | 几乎每个表单都要，命中 Redis 缓存 |
| 用户搜索 | 2 | `user/list?userName=` | `like` 查询，比翻页更吃数据库 |
| 首页刷新 | 1 | `getInfo` + `getRouters` | 每次刷新都重新拼菜单树 |
| 角色管理页 | 1 | `role/list` | 与用户列表同级的读路径 |
| 监控页 | 1 | `monitor/server` | 打了 `monitor` 标签，可单独排除 |

本机实测（Windows 11，后端 jar 与 Locust 同机，MySQL/Redis 在 Docker）：

| 场景 | 并发 | 时长 | 请求 | 失败 | 吞吐 | 业务读 P95 | 判定 |
|---|---|---|---|---|---|---|---|
| 默认（含监控页） | 20 | 60s | 1982 | 0 | 33.3 req/s | 11 ms | 通过 |
| `--exclude-tags monitor` | 20 | 60s | 2196 | 0 | 37.7 req/s | 10 ms | 通过 |
| `--exclude-tags monitor`（容量探测） | 60 | 45s | 4906 | 0 | 111.3 req/s | 13 ms | 通过 |

读到的三件事：

- **`/monitor/server` 是唯一的长请求，固定 1055~1100 ms**。`Server.java` 里 `OSHI_WAIT_SECOND = 1000`，`setCpuInfo` 先 `Util.sleep(1000)` 再采样。这是 OSHI 采样 CPU 使用率的固定成本，不是 bug；但它意味着监控页每刷新一次就占住一个 Tomcat 线程 1 秒，所以压测把它单列成 tag，看业务指标时排除。
- **瓶颈在 CPU（登录），不在数据库**。20 并发时 `/login` P95 180 ms，60 并发时 310 ms，而同期所有读接口 P95 仍是 13 ms。登录要算 BCrypt（强度 10）再画验证码图片，都是 CPU 活；读接口 7~13 ms 说明 MySQL 与 Redis 远没到压力。
- **吞吐随并发线性增长**：20 → 60 用户，37.7 → 111.3 req/s，没有出现错误或延迟拐点。本机没压到后端上限，继续加并发会先撞上 Locust 与后端抢同一颗 CPU 的问题，所以这里只给「线性区间」的结论。

判定逻辑写在 `locustfile.py` 的 `quitting` 事件里：失败率 ≤ 1%、整体 P95 ≤ 1500 ms、`/system/user/list` P95 ≤ 300 ms，任一不达标退出码为 1，可直接接 CI；阈值用 `PERF_MAX_*` 环境变量覆盖。
