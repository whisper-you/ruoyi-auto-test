"""若依后端接口客户端。

地址拼接、超时、token 请求头都收在这里，测试文件只表达业务语义。
验证码不靠人眼看图：若依把算术答案写进 Redis 的 captcha_codes:<uuid>，
通过注入的 captcha_reader 读出来即可自动登录。
"""
from __future__ import annotations

from typing import Any, Callable

import allure
import requests

TIMEOUT = 15


class RuoYiClient:
    def __init__(self, base_url: str, captcha_reader: Callable[[str], str]):
        self.base_url = base_url.rstrip("/")
        self.session = requests.Session()
        self.session.headers["Accept"] = "application/json"
        self._captcha_reader = captcha_reader

    def close(self) -> None:
        self.session.close()

    def auth_headers(self, token: str | None) -> dict[str, str]:
        return {"Authorization": f"Bearer {token}"} if token else {}

    def _url(self, path: str) -> str:
        return f"{self.base_url}{path}"

    # ---------- 认证 ----------

    @allure.step("请求验证码")
    def captcha(self) -> requests.Response:
        return self.session.get(self._url("/captchaImage"), timeout=TIMEOUT)

    def solve_captcha(self) -> tuple[str, str]:
        """返回 (uuid, 验证码答案)。答案从 Redis 读取，测试无需识图。"""
        data = self.captcha().json()
        uuid = data["uuid"]
        return uuid, self._captcha_reader(uuid)

    @allure.step("登录：{username}")
    def login(
        self,
        username: str,
        password: str,
        *,
        code: str | None = None,
        uuid: str | None = None,
    ) -> requests.Response:
        if uuid is None:
            uuid, code = self.solve_captcha()
        return self.session.post(
            self._url("/login"),
            json={"username": username, "password": password, "code": code, "uuid": uuid},
            timeout=TIMEOUT,
        )

    @allure.step("获取当前登录用户信息")
    def get_info(self, token: str | None = None) -> requests.Response:
        return self.session.get(
            self._url("/getInfo"), headers=self.auth_headers(token), timeout=TIMEOUT
        )

    @allure.step("退出登录")
    def logout(self, token: str | None = None) -> requests.Response:
        return self.session.post(
            self._url("/logout"), headers=self.auth_headers(token), timeout=TIMEOUT
        )

    # ---------- 用户管理 ----------

    @allure.step("查询用户列表")
    def list_users(self, token: str | None, **params: Any) -> requests.Response:
        return self.session.get(
            self._url("/system/user/list"),
            params=params or None,
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("查询用户详情：{user_id}")
    def get_user(self, token: str | None, user_id: int) -> requests.Response:
        return self.session.get(
            self._url(f"/system/user/{user_id}"),
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("新增用户")
    def create_user(self, token: str | None, payload: dict[str, Any]) -> requests.Response:
        return self.session.post(
            self._url("/system/user"),
            json=payload,
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("修改用户")
    def update_user(self, token: str | None, payload: dict[str, Any]) -> requests.Response:
        return self.session.put(
            self._url("/system/user"),
            json=payload,
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("删除用户：{user_ids}")
    def delete_user(self, token: str | None, user_ids: str) -> requests.Response:
        return self.session.delete(
            self._url(f"/system/user/{user_ids}"),
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("重置用户密码：{user_id}")
    def reset_user_password(
        self, token: str | None, user_id: int, password: str
    ) -> requests.Response:
        return self.session.put(
            self._url("/system/user/resetPwd"),
            json={"userId": user_id, "password": password},
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("修改用户状态：{user_id}")
    def change_user_status(
        self, token: str | None, user_id: int, status: str
    ) -> requests.Response:
        return self.session.put(
            self._url("/system/user/changeStatus"),
            json={"userId": user_id, "status": status},
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("分配用户角色：{user_id}")
    def auth_user_roles(
        self, token: str | None, user_id: int, role_ids: list[int]
    ) -> requests.Response:
        """PUT /system/user/authRole 收的是查询参数，roleIds 是数组。

        传空列表表示清空该用户的全部角色；requests 对空列表不会带 roleIds，
        后端按 null 处理，同样走「先删后不加」的分支。
        """
        params: list[tuple[str, Any]] = [("userId", user_id)]
        params.extend(("roleIds", role_id) for role_id in role_ids)
        return self.session.put(
            self._url("/system/user/authRole"),
            params=params,
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )


    # ---------- 其它系统管理 ----------

    @allure.step("查询角色列表")
    def list_roles(self, token: str | None, **params: Any) -> requests.Response:
        return self.session.get(
            self._url("/system/role/list"),
            params=params or None,
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("查询部门列表")
    def list_depts(self, token: str | None) -> requests.Response:
        return self.session.get(
            self._url("/system/dept/list"),
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("查询部门树")
    def dept_tree(self, token: str | None) -> requests.Response:
        """用户管理页的部门树接口，返回已组好层级的 TreeSelect 列表。"""
        return self.session.get(
            self._url("/system/user/deptTree"),
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("新增部门")
    def create_dept(self, token: str | None, payload: dict[str, Any]) -> requests.Response:
        return self.session.post(
            self._url("/system/dept"),
            json=payload,
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("修改部门")
    def update_dept(self, token: str | None, payload: dict[str, Any]) -> requests.Response:
        return self.session.put(
            self._url("/system/dept"),
            json=payload,
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("删除部门：{dept_id}")
    def delete_dept(self, token: str | None, dept_id: str) -> requests.Response:
        return self.session.delete(
            self._url(f"/system/dept/{dept_id}"),
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    # ---------- 菜单管理 ----------

    @allure.step("查询菜单列表")
    def list_menus(self, token: str | None, **params: Any) -> requests.Response:
        """返回平铺列表（后端不拼层级），过滤条件支持 menuName/status。"""
        return self.session.get(
            self._url("/system/menu/list"),
            params=params or None,
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("查询菜单详情：{menu_id}")
    def get_menu(self, token: str | None, menu_id: int) -> requests.Response:
        return self.session.get(
            self._url(f"/system/menu/{menu_id}"),
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("查询菜单下拉树")
    def menu_treeselect(self, token: str | None) -> requests.Response:
        return self.session.get(
            self._url("/system/menu/treeselect"),
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("查询角色菜单树：{role_id}")
    def role_menu_treeselect(self, token: str | None, role_id: int) -> requests.Response:
        """返回 {menus: 全量菜单树, checkedKeys: 该角色已勾选的菜单 ID}。"""
        return self.session.get(
            self._url(f"/system/menu/roleMenuTreeselect/{role_id}"),
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("新增菜单")
    def create_menu(self, token: str | None, payload: dict[str, Any]) -> requests.Response:
        return self.session.post(
            self._url("/system/menu"),
            json=payload,
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("修改菜单")
    def update_menu(self, token: str | None, payload: dict[str, Any]) -> requests.Response:
        return self.session.put(
            self._url("/system/menu"),
            json=payload,
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("删除菜单：{menu_id}")
    def delete_menu(self, token: str | None, menu_id: str) -> requests.Response:
        return self.session.delete(
            self._url(f"/system/menu/{menu_id}"),
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("保存菜单排序")
    def update_menu_sort(
        self, token: str | None, menu_ids: list[int], order_nums: list[int]
    ) -> requests.Response:
        """接口收的是逗号分隔的两串 ID，不是数组。"""
        return self.session.put(
            self._url("/system/menu/updateSort"),
            json={
                "menuIds": ",".join(str(i) for i in menu_ids),
                "orderNums": ",".join(str(n) for n in order_nums),
            },
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("查询字典数据：{dict_type}")
    def dict_data(self, token: str | None, dict_type: str) -> requests.Response:
        return self.session.get(
            self._url(f"/system/dict/data/type/{dict_type}"),
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("查询参数配置：{config_key}")
    def config_by_key(self, token: str | None, config_key: str) -> requests.Response:
        return self.session.get(
            self._url(f"/system/config/configKey/{config_key}"),
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    # ---------- 字典与参数 ----------

    @allure.step("查询字典类型列表")
    def list_dict_types(self, token: str | None, **params: Any) -> requests.Response:
        return self.session.get(
            self._url("/system/dict/type/list"),
            params=params or None,
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("新增字典类型")
    def create_dict_type(self, token: str | None, payload: dict[str, Any]) -> requests.Response:
        return self.session.post(
            self._url("/system/dict/type"),
            json=payload,
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("修改字典类型")
    def update_dict_type(self, token: str | None, payload: dict[str, Any]) -> requests.Response:
        return self.session.put(
            self._url("/system/dict/type"),
            json=payload,
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("删除字典类型：{dict_ids}")
    def delete_dict_types(self, token: str | None, dict_ids: str) -> requests.Response:
        return self.session.delete(
            self._url(f"/system/dict/type/{dict_ids}"),
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("刷新字典缓存")
    def refresh_dict_cache(self, token: str | None) -> requests.Response:
        return self.session.delete(
            self._url("/system/dict/type/refreshCache"),
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("新增字典数据")
    def create_dict_data(self, token: str | None, payload: dict[str, Any]) -> requests.Response:
        return self.session.post(
            self._url("/system/dict/data"),
            json=payload,
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("修改字典数据")
    def update_dict_data(self, token: str | None, payload: dict[str, Any]) -> requests.Response:
        return self.session.put(
            self._url("/system/dict/data"),
            json=payload,
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("删除字典数据：{dict_codes}")
    def delete_dict_data(self, token: str | None, dict_codes: str) -> requests.Response:
        return self.session.delete(
            self._url(f"/system/dict/data/{dict_codes}"),
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("新增参数")
    def create_config(self, token: str | None, payload: dict[str, Any]) -> requests.Response:
        return self.session.post(
            self._url("/system/config"),
            json=payload,
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("修改参数")
    def update_config(self, token: str | None, payload: dict[str, Any]) -> requests.Response:
        return self.session.put(
            self._url("/system/config"),
            json=payload,
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("删除参数：{config_ids}")
    def delete_configs(self, token: str | None, config_ids: str) -> requests.Response:
        return self.session.delete(
            self._url(f"/system/config/{config_ids}"),
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("刷新参数缓存")
    def refresh_config_cache(self, token: str | None) -> requests.Response:
        return self.session.delete(
            self._url("/system/config/refreshCache"),
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("查询操作日志")
    def list_oper_logs(self, token: str | None, **params: Any) -> requests.Response:
        return self.session.get(
            self._url("/monitor/operlog/list"),
            params=params or None,
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("导出操作日志")
    def export_oper_logs(self, token: str | None, **params: Any) -> requests.Response:
        return self.session.post(
            self._url("/monitor/operlog/export"),
            params=params or None,
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("删除操作日志：{oper_ids}")
    def delete_oper_logs(self, token: str | None, oper_ids: str) -> requests.Response:
        return self.session.delete(
            self._url(f"/monitor/operlog/{oper_ids}"),
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("清空操作日志")
    def clean_oper_logs(self, token: str | None) -> requests.Response:
        return self.session.delete(
            self._url("/monitor/operlog/clean"),
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    # ---------- 导入导出 ----------

    @allure.step("导出用户")
    def export_users(self, token: str | None, **params: Any) -> requests.Response:
        """成功时返回 xlsx 二进制；失败时返回 JSON，调用方按 content_type 区分。"""
        return self.session.post(
            self._url("/system/user/export"),
            params=params or None,
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("下载导入模板")
    def user_import_template(self, token: str | None) -> requests.Response:
        return self.session.post(
            self._url("/system/user/importTemplate"),
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("导入用户")
    def import_users(
        self, token: str | None, content: bytes, *, update_support: bool = False
    ) -> requests.Response:
        return self.session.post(
            self._url("/system/user/importData"),
            headers=self.auth_headers(token),
            files={
                "file": (
                    "users.xlsx",
                    content,
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            },
            data={"updateSupport": "true" if update_support else "false"},
            timeout=TIMEOUT,
        )

    # ---------- 角色管理 ----------

    @allure.step("新增角色")
    def create_role(self, token: str | None, payload: dict[str, Any]) -> requests.Response:
        return self.session.post(
            self._url("/system/role"),
            json=payload,
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("修改角色")
    def update_role(self, token: str | None, payload: dict[str, Any]) -> requests.Response:
        return self.session.put(
            self._url("/system/role"),
            json=payload,
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("修改角色数据权限")
    def update_role_data_scope(
        self, token: str | None, payload: dict[str, Any]
    ) -> requests.Response:
        return self.session.put(
            self._url("/system/role/dataScope"),
            json=payload,
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("删除角色：{role_ids}")
    def delete_role(self, token: str | None, role_ids: str) -> requests.Response:
        return self.session.delete(
            self._url(f"/system/role/{role_ids}"),
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    # ---------- 角色授权用户 ----------

    @allure.step("查询用户已授权角色：{user_id}")
    def get_user_auth_roles(self, token: str | None, user_id: int) -> requests.Response:
        """返回 {user: 用户信息, roles: 全部角色（flag=true 表示已分配）}。"""
        return self.session.get(
            self._url(f"/system/user/authRole/{user_id}"),
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("查询角色已分配用户")
    def role_allocated_users(self, token: str | None, **params: Any) -> requests.Response:
        return self.session.get(
            self._url("/system/role/authUser/allocatedList"),
            params=params or None,
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("查询角色未分配用户")
    def role_unallocated_users(self, token: str | None, **params: Any) -> requests.Response:
        return self.session.get(
            self._url("/system/role/authUser/unallocatedList"),
            params=params or None,
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("取消授权用户")
    def cancel_role_user(
        self, token: str | None, user_id: int, role_id: int
    ) -> requests.Response:
        return self.session.put(
            self._url("/system/role/authUser/cancel"),
            json={"userId": user_id, "roleId": role_id},
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("批量取消授权用户")
    def cancel_role_users(
        self, token: str | None, role_id: int, user_ids: list[int]
    ) -> requests.Response:
        params = [("roleId", role_id)] + [("userIds", uid) for uid in user_ids]
        return self.session.put(
            self._url("/system/role/authUser/cancelAll"),
            params=params,
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("批量授权用户")
    def assign_role_users(
        self, token: str | None, role_id: int, user_ids: list[int]
    ) -> requests.Response:
        params = [("roleId", role_id)] + [("userIds", uid) for uid in user_ids]
        return self.session.put(
            self._url("/system/role/authUser/selectAll"),
            params=params,
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("修改角色状态")
    def change_role_status(
        self, token: str | None, role_id: int, status: str
    ) -> requests.Response:
        return self.session.put(
            self._url("/system/role/changeStatus"),
            json={"roleId": role_id, "status": status},
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("查询角色部门树：{role_id}")
    def role_dept_tree(self, token: str | None, role_id: int) -> requests.Response:
        """返回 {checkedKeys: 角色数据权限部门, depts: 全量部门树}。"""
        return self.session.get(
            self._url(f"/system/role/deptTree/{role_id}"),
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    # ---------- 在线用户 ----------

    @allure.step("查询在线用户")
    def list_online_users(self, token: str | None, **params: Any) -> requests.Response:
        return self.session.get(
            self._url("/monitor/online/list"),
            params=params or None,
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("强制下线：{token_id}")
    def force_logout(self, token: str | None, token_id: str) -> requests.Response:
        """tokenId 是 Redis login_tokens 的键后缀（UUID），不是 JWT 本身。"""
        return self.session.delete(
            self._url(f"/monitor/online/{token_id}"),
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    # ---------- 个人中心 ----------

    @allure.step("查询个人信息")
    def get_profile(self, token: str | None) -> requests.Response:
        """返回 data=当前登录用户 + roleGroup/postGroup。"""
        return self.session.get(
            self._url("/system/user/profile"),
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("修改个人信息")
    def update_profile(self, token: str | None, payload: dict[str, Any]) -> requests.Response:
        return self.session.put(
            self._url("/system/user/profile"),
            json=payload,
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("修改本人密码")
    def update_my_password(
        self, token: str | None, old_password: str, new_password: str
    ) -> requests.Response:
        return self.session.put(
            self._url("/system/user/profile/updatePwd"),
            json={"oldPassword": old_password, "newPassword": new_password},
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    # ---------- 登录日志 ----------

    @allure.step("查询登录日志")
    def list_login_logs(self, token: str | None, **params: Any) -> requests.Response:
        return self.session.get(
            self._url("/monitor/logininfor/list"),
            params=params or None,
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("删除登录日志：{info_ids}")
    def delete_login_logs(self, token: str | None, info_ids: str) -> requests.Response:
        return self.session.delete(
            self._url(f"/monitor/logininfor/{info_ids}"),
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("清空登录日志")
    def clean_login_logs(self, token: str | None) -> requests.Response:
        return self.session.delete(
            self._url("/monitor/logininfor/clean"),
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("解锁账号：{user_name}")
    def unlock_login_user(self, token: str | None, user_name: str) -> requests.Response:
        """清掉 pwd_err_cnt:<userName>，让锁定中的账号可以立即重试登录。"""
        return self.session.get(
            self._url(f"/monitor/logininfor/unlock/{user_name}"),
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    # ---------- 登录用户路由 ----------

    @allure.step("查询登录用户路由")
    def get_routers(self, token: str | None) -> requests.Response:
        return self.session.get(
            self._url("/getRouters"),
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    # ---------- 岗位管理 ----------

    @allure.step("查询岗位列表")
    def list_posts(self, token: str | None, **params: Any) -> requests.Response:
        return self.session.get(
            self._url("/system/post/list"),
            params=params or None,
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("查询岗位详情：{post_id}")
    def get_post(self, token: str | None, post_id: int) -> requests.Response:
        return self.session.get(
            self._url(f"/system/post/{post_id}"),
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("新增岗位")
    def create_post(self, token: str | None, payload: dict[str, Any]) -> requests.Response:
        return self.session.post(
            self._url("/system/post"),
            json=payload,
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("修改岗位")
    def update_post(self, token: str | None, payload: dict[str, Any]) -> requests.Response:
        return self.session.put(
            self._url("/system/post"),
            json=payload,
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("删除岗位：{post_ids}")
    def delete_posts(self, token: str | None, post_ids: str) -> requests.Response:
        """sys_post 没有 del_flag，删除是物理删除。"""
        return self.session.delete(
            self._url(f"/system/post/{post_ids}"),
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("查询岗位下拉列表")
    def post_optionselect(self, token: str | None) -> requests.Response:
        """接口没有 @PreAuthorize，登录即可访问（用户表单需要它）。"""
        return self.session.get(
            self._url("/system/post/optionselect"),
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    # ---------- 通知公告 ----------

    @allure.step("查询通知公告列表")
    def list_notices(self, token: str | None, **params: Any) -> requests.Response:
        return self.session.get(
            self._url("/system/notice/list"),
            params=params or None,
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("查询通知公告详情：{notice_id}")
    def get_notice(self, token: str | None, notice_id: int) -> requests.Response:
        return self.session.get(
            self._url(f"/system/notice/{notice_id}"),
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("新增通知公告")
    def create_notice(
        self, token: str | None, payload: dict[str, Any]
    ) -> requests.Response:
        return self.session.post(
            self._url("/system/notice"),
            json=payload,
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("修改通知公告")
    def update_notice(
        self, token: str | None, payload: dict[str, Any]
    ) -> requests.Response:
        return self.session.put(
            self._url("/system/notice"),
            json=payload,
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("删除通知公告：{notice_ids}")
    def delete_notices(self, token: str | None, notice_ids: str) -> requests.Response:
        """物理删除，同时清掉 sys_notice_read 里的已读记录。"""
        return self.session.delete(
            self._url(f"/system/notice/{notice_ids}"),
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("首页顶部公告（带已读标记）")
    def notice_list_top(self, token: str | None) -> requests.Response:
        return self.session.get(
            self._url("/system/notice/listTop"),
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("标记公告已读：{notice_id}")
    def mark_notice_read(self, token: str | None, notice_id: int) -> requests.Response:
        return self.session.post(
            self._url("/system/notice/markRead"),
            params={"noticeId": notice_id},
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("批量标记公告已读：{ids}")
    def mark_notices_read_all(self, token: str | None, ids: str) -> requests.Response:
        return self.session.post(
            self._url("/system/notice/markReadAll"),
            params={"ids": ids},
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("查询公告已读用户")
    def notice_read_users(self, token: str | None, **params: Any) -> requests.Response:
        return self.session.get(
            self._url("/system/notice/readUsers/list"),
            params=params or None,
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )


    # ---------- 定时任务 ----------

    @allure.step("查询定时任务列表")
    def list_jobs(self, token: str | None, **params: Any) -> requests.Response:
        return self.session.get(
            self._url("/monitor/job/list"),
            params=params or None,
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("查询定时任务详情：{job_id}")
    def get_job(self, token: str | None, job_id: int) -> requests.Response:
        return self.session.get(
            self._url(f"/monitor/job/{job_id}"),
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("新增定时任务")
    def create_job(self, token: str | None, payload: dict[str, Any]) -> requests.Response:
        return self.session.post(
            self._url("/monitor/job"),
            json=payload,
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("修改定时任务")
    def update_job(self, token: str | None, payload: dict[str, Any]) -> requests.Response:
        return self.session.put(
            self._url("/monitor/job"),
            json=payload,
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("删除定时任务：{job_ids}")
    def delete_jobs(self, token: str | None, job_ids: str) -> requests.Response:
        """sys_job 物理删除，调度器里对应的 job/trigger 也会被移除。"""
        return self.session.delete(
            self._url(f"/monitor/job/{job_ids}"),
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("修改定时任务状态：{job_id} -> {status}")
    def change_job_status(
        self, token: str | None, job_id: int, status: str
    ) -> requests.Response:
        return self.session.put(
            self._url("/monitor/job/changeStatus"),
            json={"jobId": job_id, "status": status},
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("立即执行一次：{job_id}")
    def run_job(
        self, token: str | None, job_id: int, job_group: str = "DEFAULT"
    ) -> requests.Response:
        """暂停中的任务也能手动触发，执行结果异步写 sys_job_log。"""
        return self.session.put(
            self._url("/monitor/job/run"),
            json={"jobId": job_id, "jobGroup": job_group},
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("查询调度日志")
    def list_job_logs(self, token: str | None, **params: Any) -> requests.Response:
        return self.session.get(
            self._url("/monitor/jobLog/list"),
            params=params or None,
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("删除调度日志：{log_ids}")
    def delete_job_logs(self, token: str | None, log_ids: str) -> requests.Response:
        return self.session.delete(
            self._url(f"/monitor/jobLog/{log_ids}"),
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    # ---------- 监控：缓存与服务器 ----------

    @allure.step("查询 Redis 缓存概览")
    def get_cache_info(self, token: str | None) -> requests.Response:
        return self.session.get(
            self._url("/monitor/cache"),
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("查询缓存名称列表")
    def get_cache_names(self, token: str | None) -> requests.Response:
        return self.session.get(
            self._url("/monitor/cache/getNames"),
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("按前缀查询缓存键：{cache_name}")
    def get_cache_keys(
        self, token: str | None, cache_name: str
    ) -> requests.Response:
        return self.session.get(
            self._url(f"/monitor/cache/getKeys/{cache_name}"),
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("查询缓存值：{cache_key}")
    def get_cache_value(
        self, token: str | None, cache_name: str, cache_key: str
    ) -> requests.Response:
        return self.session.get(
            self._url(f"/monitor/cache/getValue/{cache_name}/{cache_key}"),
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("按前缀清理缓存：{cache_name}")
    def clear_cache_name(
        self, token: str | None, cache_name: str
    ) -> requests.Response:
        return self.session.delete(
            self._url(f"/monitor/cache/clearCacheName/{cache_name}"),
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("删除单个缓存键：{cache_key}")
    def clear_cache_key(
        self, token: str | None, cache_key: str
    ) -> requests.Response:
        return self.session.delete(
            self._url(f"/monitor/cache/clearCacheKey/{cache_key}"),
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("查询服务器信息")
    def get_server_info(self, token: str | None) -> requests.Response:
        return self.session.get(
            self._url("/monitor/server"),
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    # ---------- 代码生成 ----------

    @allure.step("查询代码生成列表")
    def list_gen_tables(
        self, token: str | None, **params: Any
    ) -> requests.Response:
        return self.session.get(
            self._url("/tool/gen/list"),
            params=params or None,
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("查询代码生成详情：{table_id}")
    def get_gen_table(
        self, token: str | None, table_id: int
    ) -> requests.Response:
        return self.session.get(
            self._url(f"/tool/gen/{table_id}"),
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("查询数据库表")
    def gen_db_tables(
        self, token: str | None, **params: Any
    ) -> requests.Response:
        return self.session.get(
            self._url("/tool/gen/db/list"),
            params=params or None,
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("查询代码生成字段：{table_id}")
    def gen_table_columns(
        self, token: str | None, table_id: int
    ) -> requests.Response:
        return self.session.get(
            self._url(f"/tool/gen/column/{table_id}"),
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("导入表：{tables}")
    def import_gen_tables(
        self, token: str | None, tables: str, tpl_web_type: str = "element-plus"
    ) -> requests.Response:
        return self.session.post(
            self._url("/tool/gen/importTable"),
            data={"tables": tables, "tplWebType": tpl_web_type},
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("修改代码生成配置")
    def update_gen_table(
        self, token: str | None, payload: dict[str, Any]
    ) -> requests.Response:
        return self.session.put(
            self._url("/tool/gen"),
            json=payload,
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("删除代码生成记录：{table_ids}")
    def delete_gen_tables(
        self, token: str | None, table_ids: str
    ) -> requests.Response:
        return self.session.delete(
            self._url(f"/tool/gen/{table_ids}"),
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("预览生成代码：{table_id}")
    def preview_gen_code(
        self, token: str | None, table_id: int
    ) -> requests.Response:
        return self.session.get(
            self._url(f"/tool/gen/preview/{table_id}"),
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("下载生成代码：{table_name}")
    def download_gen_code(
        self, token: str | None, table_name: str
    ) -> requests.Response:
        return self.session.get(
            self._url(f"/tool/gen/download/{table_name}"),
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("批量下载生成代码：{tables}")
    def batch_gen_code(
        self, token: str | None, tables: str
    ) -> requests.Response:
        return self.session.get(
            self._url("/tool/gen/batchGenCode"),
            params={"tables": tables},
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("发送原始请求体：{path}")
    def post_raw(
        self, token: str | None, path: str, body: str, content_type: str
    ) -> requests.Response:
        """故意用错误 Content-Type / 非法 JSON 时，requests 的 json= 帮不上忙。"""
        return self.session.post(
            self._url(path),
            data=body,
            headers={**self.auth_headers(token), "Content-Type": content_type},
            timeout=TIMEOUT,
        )

    # ---------- 文件上传与下载 ----------

    @allure.step("上传文件：{filename}")
    def upload_file(
        self,
        token: str | None,
        filename: str,
        content: bytes,
        content_type: str = "application/octet-stream",
    ) -> requests.Response:
        return self.session.post(
            self._url("/common/upload"),
            headers=self.auth_headers(token),
            files={"file": (filename, content, content_type)},
            timeout=TIMEOUT,
        )

    @allure.step("上传多个文件")
    def upload_files(
        self,
        token: str | None,
        files: list[tuple[str, bytes]],
        content_type: str = "application/octet-stream",
    ) -> requests.Response:
        return self.session.post(
            self._url("/common/uploads"),
            headers=self.auth_headers(token),
            files=[("files", (name, content, content_type)) for name, content in files],
            timeout=TIMEOUT,
        )

    @allure.step("上传头像：{filename}")
    def upload_avatar(
        self,
        token: str | None,
        filename: str,
        content: bytes,
        content_type: str = "image/png",
    ) -> requests.Response:
        return self.session.post(
            self._url("/system/user/profile/avatar"),
            headers=self.auth_headers(token),
            files={"avatarfile": (filename, content, content_type)},
            timeout=TIMEOUT,
        )

    @allure.step("下载本地资源：{resource}")
    def download_resource(
        self, token: str | None, resource: str
    ) -> requests.Response:
        return self.session.get(
            self._url("/common/download/resource"),
            params={"resource": resource},
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("通用下载：{file_name}")
    def common_download(
        self, token: str | None, file_name: str, *, delete: bool = False
    ) -> requests.Response:
        return self.session.get(
            self._url("/common/download"),
            params={"fileName": file_name, "delete": "true" if delete else "false"},
            headers=self.auth_headers(token),
            timeout=TIMEOUT,
        )

    @allure.step("访问上传后的资源")
    def get_resource(self, path: str) -> requests.Response:
        """`/profile/**` 是匿名可读的静态资源，path 可以是 url 或 /profile/..."""
        url = path if path.startswith("http") else f"{self.base_url}{path}"
        return self.session.get(url, timeout=TIMEOUT)
