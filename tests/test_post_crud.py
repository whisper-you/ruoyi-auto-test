"""岗位管理：增改查、名称/编码唯一、删除保护与物理删除。

sys_post 没有 del_flag，删除是物理删除；岗位被用户引用时接口拒绝删除
（ServiceException「XX已分配,不能删除」），需要先解绑用户。
"""
import allure
import pytest

from conftest import post_payload

pytestmark = [
    pytest.mark.api,
    pytest.mark.system,
    allure.epic("若依系统管理"),
    allure.feature("岗位管理"),
]


def _post_row(db, post_id: int):
    return db.query_one(
        "select post_id, post_code, post_name, post_sort, status from sys_post "
        "where post_id = %s",
        (post_id,),
    )


@allure.story("岗位查询")
@allure.title("新增岗位落库并出现在列表和下拉中")
def test_create_post_visible_in_list_and_options(client, token, db, post_factory):
    post = post_factory()

    row = _post_row(db, post["postId"])
    assert row["post_code"] == post["postCode"]
    assert row["post_name"] == post["postName"]
    assert row["post_sort"] == post["postSort"]
    assert row["status"] == "0"

    listing = client.list_posts(token, postCode=post["postCode"]).json()
    assert listing["code"] == 200
    assert listing["total"] == 1
    assert listing["rows"][0]["postId"] == post["postId"]

    options = client.post_optionselect(token).json()
    assert options["code"] == 200
    assert any(item["postId"] == post["postId"] for item in options["data"])

    detail = client.get_post(token, post["postId"]).json()
    assert detail["code"] == 200
    assert detail["data"]["postName"] == post["postName"]


@allure.story("唯一约束")
@allure.title("岗位名称和编码都不能重复")
def test_post_name_and_code_unique(client, token, db, post_factory):
    existing = post_factory()

    same_name = client.create_post(
        token, post_payload(postName=existing["postName"])
    ).json()
    assert same_name["code"] == 500
    assert "岗位名称已存在" in same_name["msg"]

    same_code = client.create_post(
        token, post_payload(postCode=existing["postCode"])
    ).json()
    assert same_code["code"] == 500
    assert "岗位编码已存在" in same_code["msg"]

    assert (
        db.query_one(
            "select count(*) as c from sys_post where post_name = %s",
            (existing["postName"],),
        )["c"]
        == 1
    )
    assert (
        db.query_one(
            "select count(*) as c from sys_post where post_code = %s",
            (existing["postCode"],),
        )["c"]
        == 1
    )


@allure.story("岗位修改")
@allure.title("修改岗位名称、编码、排序和状态")
def test_update_post(client, token, db, post_factory):
    post = post_factory()
    changed = {
        **post,
        "postName": f"{post['postName']}_改",
        "postCode": f"{post['postCode']}_new",
        "postSort": 7,
        "status": "1",
    }

    body = client.update_post(token, changed).json()
    assert body["code"] == 200

    row = _post_row(db, post["postId"])
    assert row["post_name"] == changed["postName"]
    assert row["post_code"] == changed["postCode"]
    assert row["post_sort"] == 7
    assert row["status"] == "1"

    detail = client.get_post(token, post["postId"]).json()["data"]
    assert detail["postName"] == changed["postName"]
    assert detail["status"] == "1"


@allure.story("删除保护")
@allure.title("岗位已分配用户时不能删除，解绑后可删")
def test_delete_assigned_post_is_rejected(client, token, db, post_factory, user_factory):
    post = post_factory()
    user = user_factory(postIds=[post["postId"]])

    body = client.delete_posts(token, str(post["postId"])).json()
    assert body["code"] == 500
    assert "已分配,不能删除" in body["msg"]
    assert _post_row(db, post["postId"]) is not None

    # 删除用户会一并清掉 sys_user_post，岗位随之可删
    client.delete_user(token, str(user["userId"]))
    assert (
        db.query_one(
            "select count(*) as c from sys_user_post where post_id = %s",
            (post["postId"],),
        )["c"]
        == 0
    )

    body = client.delete_posts(token, str(post["postId"])).json()
    assert body["code"] == 200
    assert _post_row(db, post["postId"]) is None


@allure.story("删除")
@allure.title("未分配的空岗位物理删除")
def test_delete_empty_post(client, token, db, post_factory):
    post = post_factory()

    body = client.delete_posts(token, str(post["postId"])).json()
    assert body["code"] == 200
    assert _post_row(db, post["postId"]) is None


@allure.story("入参校验")
@allure.title("岗位名称、编码、排序缺一不可")
def test_create_post_requires_fields(client, token, db):
    cases = [
        ("postName", "岗位名称不能为空"),
        ("postCode", "岗位编码不能为空"),
        ("postSort", "显示顺序不能为空"),
    ]
    for field, message in cases:
        payload = post_payload()
        payload.pop(field)
        body = client.create_post(token, payload).json()
        assert body["code"] == 500
        assert message in body["msg"]
        if "postCode" in payload:
            assert (
                db.query_one(
                    "select count(*) as c from sys_post where post_code = %s",
                    (payload["postCode"],),
                )["c"]
                == 0
            )


@allure.story("权限")
@allure.title("无岗位权限不能查询或新增，但下拉接口登录即可用")
def test_post_endpoints_require_permission(client, restricted_token):
    listing = client.list_posts(restricted_token).json()
    assert listing["code"] == 403
    assert "没有权限" in listing["msg"]

    creating = client.create_post(
        restricted_token, post_payload()
    ).json()
    assert creating["code"] == 403

    # optionselect 没有 @PreAuthorize，供用户表单下拉使用
    options = client.post_optionselect(restricted_token).json()
    assert options["code"] == 200
    assert options["data"]
