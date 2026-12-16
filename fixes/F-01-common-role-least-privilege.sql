-- F-01 最小权限修复：把种子「普通角色」(role_id = 2, role_key = 'common') 收窄为只读
--
-- 问题：ry_20261117.sql 第 294 行起给 role_id = 2 插入了 85 条 sys_role_menu，
--       其中 47 条是增删改、导入导出、重置密码、强制下线一类的写操作按钮。
--       凡是分配了「普通角色」的账号，等于拿到除授权外的准管理员权限。
--
-- 本脚本做三件事：
--   1. 把 role_id = 2 的现有授权快照到 sys_role_menu_f01_bak（幂等，便于回滚）；
--   2. 回收写操作按钮授权，保留 list / query 等只读权限；
--   3. 输出核对结果，remaining_write_perms 应为 0。
--
-- 只读是兜底基线，不是业务设计：上线时业务角色应由部署方按实际职责新建，
-- 不要直接把种子里的「普通角色」发给员工。若业务连只读都不需要，
-- 用文件末尾的「更严方案」清空该角色的全部授权。
--
-- 应用方式见 fixes/README.md。

-- 1. 备份当前授权（表已存在则跳过，不会覆盖第一次的快照）
CREATE TABLE IF NOT EXISTS sys_role_menu_f01_bak AS
SELECT role_id, menu_id FROM sys_role_menu WHERE role_id = 2;

-- 2. 回收写操作授权
--    判定只看 sys_menu.perms 的结尾，不依赖具体的 menu_id，换版本后依然适用
DELETE rm
FROM sys_role_menu rm
JOIN sys_menu m ON m.menu_id = rm.menu_id
WHERE rm.role_id = 2
  AND m.perms REGEXP ':(add|edit|remove|import|export|resetPwd|forceLogout|batchLogout|changeStatus|unlock|code)$';

-- 3. 核对：remaining_write_perms 应为 0；read_grants 为剩下的只读授权数
SELECT COUNT(*) AS remaining_write_perms
FROM sys_role_menu rm
JOIN sys_menu m ON m.menu_id = rm.menu_id
WHERE rm.role_id = 2
  AND m.perms REGEXP ':(add|edit|remove|import|export|resetPwd|forceLogout|batchLogout|changeStatus|unlock|code)$';

SELECT COUNT(*) AS read_grants FROM sys_role_menu WHERE role_id = 2;

-- 回滚（把快照写回再删快照）：
-- INSERT IGNORE INTO sys_role_menu (role_id, menu_id)
-- SELECT role_id, menu_id FROM sys_role_menu_f01_bak;
-- DROP TABLE IF EXISTS sys_role_menu_f01_bak;

-- 更严方案（普通角色不保留任何业务菜单，只留登录与首页）：
-- DELETE FROM sys_role_menu WHERE role_id = 2;

-- 新部署直接改种子（可选）：删除 ry_20261117.sql 中 85 行
-- `insert into sys_role_menu values ('2', ...)`，或改为只保留 list / query 的菜单。
