# 缺陷修复验证（F-01 / F-22 / F-09 / F-11）

这个目录放的是对被测系统（RuoYi-Vue 3.9.3）的修复建议实现，不是测试代码，也不参与 CI 构建。用途只有一个：证明「缺陷被发现 → 修复 → 用例翻转」这条回归链路是通的。

两个补丁分别落在不同层：

| 补丁 | 缺陷 | 层次 | 应用方式 |
|---|---|---|---|
| `F-01-common-role-least-privilege.sql` | F-01 默认「普通角色」持有 85 个菜单、含写权限 | 数据库（种子数据） | 对 `ry-vue` 执行 SQL |
| `F-22-unique-user-name.sql` | F-22 同名账号可并发新增 | 数据库 | 对 `ry-vue` 执行 SQL |
| `F-09-F-11-token-revocation.patch` | F-09 删除/停用不清 token、F-11 改密不撤销其他会话 | 后端代码 | 对上游源码打补丁后重新打包 |

## 补丁一：F-22 唯一索引（SQL）

`F-22-unique-user-name.sql` 给 `sys_user` 加一个生成列和唯一索引：

- 生成列 `user_name_active`：`del_flag='0'` 时取 `user_name`，删除后变 `NULL`；
- 唯一索引 `uk_sys_user_name_active`：只约束未删除用户，逻辑删除不占用名字；
- 与 `SysUserMapper.checkUserNameUnique` 的 `where user_name = ? and del_flag = '0'` 语义一致。

没有直接写 `UNIQUE(user_name)`，是因为若依删除用户是逻辑删除：直接加唯一索引会让已删账号永久占名，之后无法重建同名账号。

### 应用与回滚

```powershell
Get-Content .\fixes\F-22-unique-user-name.sql -Raw | docker exec -i -e MYSQL_PWD=123456 ruoyi-mysql mysql -uroot ry-vue
```

```powershell
docker exec -e MYSQL_PWD=123456 ruoyi-mysql mysql -uroot ry-vue -e "ALTER TABLE sys_user DROP INDEX uk_sys_user_name_active, DROP COLUMN user_name_active;"
```

## 补丁三：F-01 普通角色最小权限（SQL）

`F-01-common-role-least-privilege.sql` 收窄种子「普通角色」（`role_id = 2`）：

- 先把现有授权快照到 `sys_role_menu_f01_bak`，回滚只需一条 `INSERT IGNORE ... SELECT`；
- 按 `sys_menu.perms` 结尾判定，删掉 47 条写操作授权（`add`/`edit`/`remove`/`import`/`export`/`resetPwd`/`forceLogout`/`batchLogout`/`changeStatus`/`unlock`/`code`），不依赖具体 `menu_id`；
- 保留 `list` / `query` 等只读权限，普通角色仍能查看，不能改。

这是兜底基线，不是业务设计：正式部署时业务角色应由部署方按职责新建，别把种子角色直接发给员工。业务连只读都不需要时，用脚本末尾的「更严方案」清空该角色全部授权。

**为什么不禁用这个角色**：种子角色被大量二开项目直接使用，删掉会让存量账号突然无菜单；保留角色、收回写权限是影响最小的做法。新部署也可以直接改种子 SQL（`ry_20261117.sql` 里 85 行 `insert into sys_role_menu values ('2', ...)`），存量库则必须走这个脚本。

### 应用与回滚

```powershell
Get-Content .\fixes\F-01-common-role-least-privilege.sql -Raw | docker exec -i -e MYSQL_PWD=123456 ruoyi-mysql mysql -uroot --default-character-set=utf8mb4 ry-vue
```

```powershell
docker exec -e MYSQL_PWD=123456 ruoyi-mysql mysql -uroot ry-vue -e "INSERT IGNORE INTO sys_role_menu (role_id, menu_id) SELECT role_id, menu_id FROM sys_role_menu_f01_bak; DROP TABLE IF EXISTS sys_role_menu_f01_bak;"
```

### 验证方式

脚本执行后核对两项：`remaining_write_perms` 为 0；用一个只挂「普通角色」的新账号登录，`POST /system/user` 应返回 403，`GET /system/user/list` 仍为 200。

### 验证结果（2026-12-16，本机）

脚本执行输出：

```text
remaining_write_perms
0
read_grants
38
```

85 条授权减去 47 条写权限，剩 38 条只读授权。用一个只挂「普通角色」（`roleIds=[2]`）的新账号登录，`getInfo` 返回 32 个权限，全部是 `*:list` / `*:query` / `tool:gen:preview` 一类只读项，没有任何 `:add`、`:edit`、`:remove`、`:resetPwd`、`:export`、`:code`：

```text
PERMS 32 ['monitor:cache:list', 'monitor:druid:list', ... 'system:user:list', 'system:user:query', 'tool:gen:preview']
CREATE_CODE 403 没有权限，请联系管理员授权
1 passed in 0.61s
```

全量接口层无回归：`179 passed, 4 xpassed in 47.36s`。

## 补丁二：F-09 / F-11 会话吊销（Java）

`F-09-F-11-token-revocation.patch` 针对上游源码 commit `72973e0`（v3.9.3），三处改动：

- `TokenService` 新增 `revokeUserTokens(userId, keepToken)`：遍历 `login_tokens:*`，删掉属于该用户的会话 key；`keepToken` 非空时跳过当前会话。
- `SysUserController`：删除用户、停用用户（`status != '0'`）、管理员重置密码成功后调用吊销；账号已不可用，会话不应继续存在。
- `SysProfileController.updatePwd`：本人改密后吊销其他会话，保留当前 token，避免本人被当场踢下线。

**为什么删 Redis key 就够**：`JwtAuthenticationTokenFilter` 每个请求都用 JWT 里的 uuid 去 Redis 取 `LoginUser`，取不到就按匿名处理，受保护接口直接 401。JWT 本身不用改，也不用等它过期。

**为什么放在控制器层**：`TokenService` 在 `ruoyi-framework`，`ruoyi-system` 不依赖它，调用点只能放在 `ruoyi-admin` 的控制器里；这也和上游 `resetPwd`、`updatePwd` 已有 `tokenService.setLoginUser` 的写法一致。

**取舍**：`revokeUserTokens` 用 `keys(login_tokens:*)` 全量扫描，复杂度和上游 `refreshPermissionByRoleId` 相同。在线会话数量级小（页面在线用户列表同源于这把扫描），够用；如果要支撑大规模会话，应改成 `SCAN` 分批，或额外维护 `login_token:user:<userId> -> set<uuid>` 索引，把吊销变成 O(k)。

`application-druid.yml` 的本地数据库密码改动只是本机环境配置，没有进补丁。

### 应用

在上游源码目录（`RuoYi-Vue`，v3.9.3）执行：

```powershell
git apply ..\..\ruoyi-auto-test\fixes\F-09-F-11-token-revocation.patch
mvn -DskipTests package
```

重新打包后重启后端 jar，即可生效（本机用 `scripts/start-env.ps1`）。回滚用 `git checkout -- ruoyi-admin/src/main/java/com/ruoyi/web/controller/system/SysUserController.java ruoyi-admin/src/main/java/com/ruoyi/web/controller/system/SysProfileController.java ruoyi-framework/src/main/java/com/ruoyi/framework/web/service/TokenService.java`。

## 验证结果（2026-12-16，本机）

### F-22

补丁应用后索引生效：

```text
sys_user  0  PRIMARY                 1  user_id           A  2  NULL  NULL      BTREE      YES  NULL
sys_user  0  uk_sys_user_name_active  1  user_name_active  A  2  NULL  NULL  YES BTREE      YES  NULL
```

### F-09 / F-11

四个受影响的操作里，三个有对应用例：

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_user_lifecycle.py::test_deleted_user_token_is_rejected tests/test_user_lifecycle.py::test_disabled_user_token_is_rejected tests/test_profile.py::test_update_password_revokes_other_sessions -q
```

```text
XPASS tests/test_user_lifecycle.py::test_deleted_user_token_is_rejected - 若依删除用户不清 token...
XPASS tests/test_user_lifecycle.py::test_disabled_user_token_is_rejected - 若依停用用户不清 token...
XPASS tests/test_profile.py::test_update_password_revokes_other_sessions - 改密不撤销其他会话...
3 xpassed in 1.5s
```

去掉 `xfail` 标记按普通用例执行，同样通过：

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_user_lifecycle.py::test_deleted_user_token_is_rejected tests/test_user_lifecycle.py::test_disabled_user_token_is_rejected tests/test_profile.py::test_update_password_revokes_other_sessions -q --runxfail
```

```text
3 passed in 1.47s
```

管理员重置密码这条路径没有独立用例（控制器里是同一处调用），用临时脚本确认被重置用户的旧 token 调 `/getInfo` 返回 401 后即删除。

### 全量回归

```powershell
.\.venv\Scripts\python.exe -m pytest -q        # 接口层 183 条
.\.venv\Scripts\python.exe -m pytest ui -q     # 浏览器端到端 8 条
```

```text
179 passed, 4 xpassed in 49.01s
8 passed in 32.11s
```

F-22 的 RO-07 也在其中一并转为 XPASS，两个补丁互不影响。

## CI 边界

CI 用的是上游原版若依（SQL 没有索引补丁，jar 由上游源码直接打包），所以 RO-07、W-05、W-07、PR-06 在 CI 里仍然是 `xfail`，套件保持绿色。要让这些修复进 CI，得把补丁接到被测系统的构建流程里，那属于二开部署的范畴，本仓库不做。`xfail(strict=False)` 让两种情况都能共存：未修复时记 `xfailed`，修复后记 `xpassed`，都不会把构建打红。
