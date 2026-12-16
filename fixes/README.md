# 缺陷修复验证（F-22）

这个目录放的是对被测系统（RuoYi-Vue 3.9.3）的修复建议实现，不是测试代码，也不参与 CI 构建。用途只有一个：证明「缺陷被发现 → 修复 → 用例翻转」这条回归链路是通的。

## 补丁内容

`F-22-unique-user-name.sql` 给 `sys_user` 加一个生成列和唯一索引：

- 生成列 `user_name_active`：`del_flag='0'` 时取 `user_name`，删除后变 `NULL`；
- 唯一索引 `uk_sys_user_name_active`：只约束未删除用户，逻辑删除不占用名字；
- 与 `SysUserMapper.checkUserNameUnique` 的 `where user_name = ? and del_flag = '0'` 语义一致。

没有直接写 `UNIQUE(user_name)`，是因为若依删除用户是逻辑删除：直接加唯一索引会让已删账号永久占名，之后无法重建同名账号。

## 应用与回滚

```powershell
Get-Content .\fixes\F-22-unique-user-name.sql -Raw | docker exec -i -e MYSQL_PWD=123456 ruoyi-mysql mysql -uroot ry-vue
```

```powershell
docker exec -e MYSQL_PWD=123456 ruoyi-mysql mysql -uroot ry-vue -e "ALTER TABLE sys_user DROP INDEX uk_sys_user_name_active, DROP COLUMN user_name_active;"
```

## 验证结果（2026-12-16，本机）

补丁应用后索引生效：

```text
sys_user  0  PRIMARY                 1  user_id           A  2  NULL  NULL      BTREE      YES  NULL
sys_user  0  uk_sys_user_name_active  1  user_name_active  A  2  NULL  NULL  YES BTREE      YES  NULL
```

RO-07 从「预期失败」翻成「意外通过」，说明修复真的改变了行为：

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_robustness.py::test_concurrent_duplicate_username -q
```

```text
XPASS tests/test_robustness.py::test_concurrent_duplicate_username - 账号唯一性只在应用层检查...
1 xpassed in 0.49s
```

去掉 `xfail` 标记按普通用例执行，同样通过：

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_robustness.py::test_concurrent_duplicate_username -q --runxfail
```

```text
1 passed in 0.40s
```

全量接口层没有因为唯一索引出现回归：

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

```text
179 passed, 2 xfailed, 1 xpassed in 46.52s
```

## CI 边界

CI 用的是上游原版若依（SQL 里没有这个补丁），所以 RO-07 在 CI 里仍然是 `xfail`，套件保持绿色。要让这条修复进 CI，得把补丁应用到被测系统的构建流程，那属于二开部署的范畴，本仓库不做。`xfail(strict=False)` 让两种情况都能共存：未修复时记 `xfailed`，修复后记 `xpassed`，都不会把构建打红。
