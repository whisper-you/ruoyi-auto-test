-- F-22 修复：sys_user.user_name 加唯一约束，只约束「未删除」用户
--
-- 为什么不是直接 UNIQUE(user_name)：
--   若依的用户删除是逻辑删除（del_flag='2'），直接加唯一索引会让已删账号
--   永久占用名字，之后无法再创建同名账号。生成列在 del_flag='0' 时取
--   user_name，删除后变 NULL；MySQL 的唯一索引允许多个 NULL，正好保留
--   「逻辑删除不占用名字」的语义，也和 SysUserMapper.checkUserNameUnique
--   的 where 条件（user_name = ? and del_flag = '0'）一致。
--
-- 适用：MySQL 8.0+（生成列 + 唯一索引）。
-- 应用：Get-Content .\fixes\F-22-unique-user-name.sql -Raw |
--         docker exec -i -e MYSQL_PWD=123456 ruoyi-mysql mysql -uroot ry-vue
-- 回滚：见文件末尾。

ALTER TABLE sys_user
  ADD COLUMN user_name_active VARCHAR(30)
    GENERATED ALWAYS AS (IF(del_flag = '0', user_name, NULL)) VIRTUAL
    COMMENT '未删除用户的登录账号，仅用于唯一约束',
  ADD UNIQUE KEY uk_sys_user_name_active (user_name_active);

-- 验证：并发新增同名账号时，数据库层只允许一条落库，
-- 其余请求由 sys_user 唯一键拒绝，不再依赖应用层「先查后插」。
--
-- 回滚：
-- ALTER TABLE sys_user
--   DROP INDEX uk_sys_user_name_active,
--   DROP COLUMN user_name_active;
