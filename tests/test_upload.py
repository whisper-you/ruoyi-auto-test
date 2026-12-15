"""文件上传与下载：通用上传、头像、本地资源下载。

上传的文件真的写到 ruoyi.profile 下，用例会把文件登记到 `uploaded_files`，
结束后删掉。本机没有 D 盘时，先 `subst D: <目录>` 把 ruoyi.profile 指到可写位置。
"""
import base64
import uuid
from pathlib import Path

import allure
import pytest

from conftest import UPLOAD_PROFILE

pytestmark = [
    pytest.mark.api,
    pytest.mark.system,
    allure.epic("若依系统管理"),
    allure.feature("文件上传下载"),
]

PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)


def _name(prefix: str, ext: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:6]}.{ext}"


@allure.story("通用上传")
@allure.title("上传单个文件落盘，且可通过 /profile 匿名读取")
def test_upload_single_file(client, token, uploaded_files):
    name = _name("auto_upload", "png")
    body = client.upload_file(token, name, PNG, "image/png").json()
    assert body["code"] == 200

    assert body["originalFilename"] == name
    assert body["fileName"].startswith("/profile/upload/")
    assert body["fileName"].endswith(".png")
    assert body["newFileName"] == body["fileName"].rsplit("/", 1)[-1]
    assert body["url"].endswith(body["fileName"])

    path = uploaded_files(body["fileName"])
    assert path.is_file(), f"接口返回成功但文件没有落盘：{path}"
    assert path.read_bytes() == PNG

    resp = client.get_resource(body["fileName"])
    assert resp.status_code == 200
    assert resp.content == PNG


@allure.story("通用上传")
@allure.title("一次上传多个文件，返回逗号分隔的文件名列表")
def test_upload_multiple_files(client, token, uploaded_files):
    suffix = uuid.uuid4().hex[:6]
    files = [
        (f"auto_multi_{suffix}.png", PNG),
        (f"auto_multi_{suffix}.txt", b"pytest multi upload\n"),
    ]
    body = client.upload_files(token, files).json()
    assert body["code"] == 200

    names = body["fileNames"].split(",")
    assert len(names) == 2
    assert set(body["originalFilenames"].split(",")) == {name for name, _ in files}

    for file_name, (_, content) in zip(names, files):
        path = uploaded_files(file_name)
        assert path.read_bytes() == content
        assert client.get_resource(file_name).content == content


@allure.story("通用上传")
@allure.title("不在白名单的扩展名被拒绝")
def test_upload_rejects_disallowed_extension(client, token):
    body = client.upload_file(token, "auto_bad.exe", b"MZ pytest").json()
    assert body["code"] == 500
    assert "后缀[exe]不正确" in body["msg"]


@allure.story("通用上传")
@allure.title("原文件名超过 100 字符被拒绝")
def test_upload_rejects_long_filename(client, token):
    name = "a" * 97 + ".txt"
    body = client.upload_file(token, name, b"pytest").json()
    assert body["code"] == 500
    assert "上传的文件名最长100个字符" in body["msg"]


@allure.story("通用上传")
@allure.title("超过 multipart 限制的文件被拒绝")
def test_upload_exceeds_multipart_limit(client, token):
    content = b"0" * (11 * 1024 * 1024)
    body = client.upload_file(token, "auto_big.txt", content, "text/plain").json()
    # application.yml 配的 10MB 上限先于代码里的 50MB 生效，
    # 抛 MaxUploadSizeExceededException 后回显英文底层文案（F-18）
    assert body["code"] == 500
    assert "Maximum upload size exceeded" in body["msg"]


@allure.story("通用上传")
@allure.title("未登录不能上传文件")
def test_upload_requires_login(client):
    body = client.upload_file(None, "auto_anon.txt", b"pytest").json()
    assert body["code"] == 401


@allure.story("头像")
@allure.title("上传头像更新用户表与登录态，第二次上传删除旧文件")
def test_avatar_upload_updates_user(
    client, db, user_factory, login_as, uploaded_files
):
    user = user_factory()
    user_token = login_as(user)
    name = _name("auto_avatar", "png")

    body = client.upload_avatar(user_token, name, PNG).json()
    assert body["code"] == 200
    img_url = body["imgUrl"]
    assert img_url.startswith("/profile/avatar/")

    first_path = uploaded_files(img_url)
    assert first_path.is_file(), "头像文件没有落盘"
    row = db.query_one(
        "select avatar from sys_user where user_id = %s", (user["userId"],)
    )
    assert row["avatar"] == img_url
    assert client.get_info(user_token).json()["user"]["avatar"] == img_url
    assert client.get_resource(img_url).content == PNG

    body = client.upload_avatar(user_token, name, PNG).json()
    assert body["code"] == 200
    assert body["imgUrl"] != img_url
    uploaded_files(body["imgUrl"])
    assert not first_path.exists(), "第二次上传后旧头像文件应被删除"


@allure.story("头像")
@allure.title("头像只接受图片扩展名")
def test_avatar_rejects_non_image(client, db, user_factory, login_as):
    user = user_factory()
    user_token = login_as(user)
    body = client.upload_avatar(
        user_token, "auto_avatar.txt", b"pytest", "text/plain"
    ).json()
    assert body["code"] == 500
    assert "后缀[txt]不正确" in body["msg"]

    row = db.query_one(
        "select avatar from sys_user where user_id = %s", (user["userId"],)
    )
    assert row["avatar"] in ("", None)


@allure.story("资源下载")
@allure.title("按上传路径下载资源，内容与上传一致")
def test_download_resource(client, token, uploaded_files):
    name = _name("auto_dl", "txt")
    content = "资源下载内容".encode("utf-8")
    uploaded = client.upload_file(token, name, content, "text/plain").json()
    uploaded_files(uploaded["fileName"])

    resp = client.download_resource(token, uploaded["fileName"])
    assert resp.status_code == 200
    assert resp.content == content
    assert "attachment" in resp.headers["Content-Disposition"]
    assert resp.headers["Content-Type"].startswith("application/octet-stream")


@allure.story("资源下载")
@allure.title("非法资源路径或类型返回 200 空响应")
def test_download_resource_rejects_illegal(client, token):
    for resource in ("/profile/../application.yml", "/profile/upload/auto_x.jsp"):
        resp = client.download_resource(token, resource)
        # 控制器把异常吞掉只打日志，HTTP 仍是 200，调用方无法区分失败（F-19）
        assert resp.status_code == 200
        assert resp.content == b""


@allure.story("通用下载")
@allure.title("下载 download 目录下的文件，delete=true 时删掉源文件")
def test_common_download_and_delete(client, token):
    name = _name("auto_download", "txt")
    content = b"common download content"
    target = Path(UPLOAD_PROFILE) / "download" / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(content)

    try:
        resp = client.common_download(token, name, delete=True)
        assert resp.status_code == 200
        assert resp.content == content
        assert "attachment" in resp.headers["Content-Disposition"]

        # Windows 上文件刚写完时偶尔会被杀软短暂占用，delete 可能返回 false；
        # 再请求一次确认接口本身能删掉（两次都删不掉才算失败）
        if target.exists():
            client.common_download(token, name, delete=True)
        assert not target.exists(), "delete=true 后源文件应被删除"
    finally:
        if target.is_file():
            target.unlink()


@allure.story("通用下载")
@allure.title("路径穿越与不存在的文件都返回 200 空响应")
def test_common_download_keeps_empty_on_illegal_name(client, token):
    for name in ("../../application.yml", "auto_missing_file.txt"):
        resp = client.common_download(token, name)
        assert resp.status_code == 200
        assert resp.content == b""
