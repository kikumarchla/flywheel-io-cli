"""Storage admin commands tests."""
import re

from fw_utils import assert_like

ID_0 = "000000000000000000000000"
DT_RE = r"\d\d\d\d-\d\d-\d\d \d\d:\d\d:\d\d"
STORAGE = {"_id": ID_0, "label": "Storage", "url": "fs:///temp"}


def test_list_empty(cli, api):
    api.add_response("/xfer/storages", {"results": []})
    result = cli.run("admin list storages")
    assert result.exit_code == 0
    assert result.stdout == "Nothing to show\n"


def test_list(cli, api):
    storage_1 = STORAGE
    storage_2 = STORAGE.copy()
    storage_2["label"] = "Storage 2"
    storage_2["url"] = STORAGE["url"].ljust(50, "a")
    api.add_response("/xfer/storages", {"results": [storage_1, storage_2]})
    result = cli.run("admin list storages")
    assert result.exit_code == 0
    assert result.stdout == (
        "ID                        Url                                  Label\n"
        "000000000000000000000000  fs:///temp                           Storage\n"
        "000000000000000000000000  fs:///tempaaaaaaaaaaaaaaaaaaaaaa...  Storage 2\n"
    )


def test_get_not_found(cli):
    result = cli.run(f"admin get storage {ID_0}")
    assert result.exit_code == 1
    assert "Error: Storage not found" in result.stderr


def test_get_invalid_id(cli):
    result = cli.run("admin get storage invalid")
    assert result.exit_code == 1
    assert "Error: Invalid storage id" in result.stderr


def test_get(cli, api):
    api.add_response(f"/xfer/storages/{ID_0}", STORAGE)
    result = cli.run(f"admin get storage {ID_0}")
    assert result.exit_code == 0
    assert result.stdout == (
        "ID                        Url         Label\n"
        "000000000000000000000000  fs:///temp  Storage\n"
    )


def test_create_with_defaults(cli, api):
    api.add_response("/xfer/storages", STORAGE, method="POST")
    result = cli.run("admin create storage s3://bucket/prefix")
    assert result.exit_code == 0
    assert result.stdout == (
        "ID                        Url         Label\n"
        "000000000000000000000000  fs:///temp  Storage\n"
    )
    request = api.pop_first()
    expected = {
        "label": re.compile(f"Storage by CLI {DT_RE}"),
        "url": "s3://bucket/prefix",
    }
    assert_like(expected, request.json)


def test_create_with_options(cli, api):
    api.add_response("/xfer/storages", STORAGE, method="POST")
    cmd = "admin create storage s3://bucket/prefix --label label"
    cmd = f"{cmd} --connector {ID_0} --group {ID_0} --project {ID_0}"
    result = cli.run(cmd)
    assert result.exit_code == 0
    request = api.pop_first()
    assert request.json == {
        "label": "label",
        "url": "s3://bucket/prefix",
        "refs": {"connector": ID_0, "group": ID_0, "project": ID_0},
    }
