"""Storage admin commands tests."""
import json
import re

from fw_utils import assert_like

ID_0 = "000000000000000000000000"
DT_RE = r"\d\d\d\d-\d\d-\d\d \d\d:\d\d:\d\d"
STORAGE = {
    "_id": ID_0,
    "label": "Storage",
    "config": {"type": "fs"},
    "status_check": "success",
}


def test_get_storages_empty(cli, api):
    api.add_response("/xfer/storages", {"total": 0, "results": []})
    result = cli.run("admin get storages")
    assert result.exit_code == 0
    assert result.stdout == "Nothing to show\n"


def test_get_storages(cli, api):
    storage_1 = STORAGE
    storage_2 = STORAGE.copy()
    storage_2["label"] = "Storage 2"

    def callback(*_, **__):
        request = api.requests[-1]
        if request.params.get("after_id"):
            data = {"total": 2, "count": 0, "next_after_id": "0", "results": []}
        else:
            data = {
                "total": 2,
                "count": 2,
                "next_after_id": "0",
                "results": [storage_1, storage_2],
            }

        return data, 200, {}

    api.add_callback("/xfer/storages", callback, ["GET"])
    result = cli.run("admin get storages")
    assert result.exit_code == 0
    assert result.stdout == (
        "ID                        Type    Check    Label\n"
        "000000000000000000000000  fs      success  Storage\n"
        "000000000000000000000000  fs      success  Storage 2\n"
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
        "ID                        Type    Check    Label\n"
        "000000000000000000000000  fs      success  Storage\n"
    )


def test_create_with_defaults(cli, api):
    api.add_response("/xfer/storages", STORAGE, method="POST")
    result = cli.run("admin create storage s3://bucket/prefix")
    assert result.exit_code == 0
    assert result.stdout == (
        "ID                        Type    Check    Label\n"
        "000000000000000000000000  fs      success  Storage\n"
    )
    request = api.pop_first()
    expected = {
        "label": re.compile(f"Created via CLI at {DT_RE}"),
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


def test_create_gs_key_json(cli, api):
    api.add_response("/xfer/storages", STORAGE, method="POST")
    cmd = (
        "admin create storage gs://bucket/prefix?"
        'service_account_key={\'"key": "value"\'} --label label'
    )
    cmd = f"{cmd} --connector {ID_0} --group {ID_0} --project {ID_0}"
    result = cli.run(cmd)
    assert result.exit_code == 0
    request = api.pop_first()
    assert request.json == {
        "label": "label",
        "url": "gs://bucket/prefix",
        "refs": {"connector": ID_0, "group": ID_0, "project": ID_0},
        "env": {"GS_SERVICE_ACCOUNT_KEY": '{"key": "value"}'},
    }


def test_create_gs_key_file(cli, api, tmp_path):
    with open(tmp_path / "key.json", "w", encoding="utf-8") as fp:
        json.dump({"key": "value"}, fp)
    api.add_response("/xfer/storages", STORAGE, method="POST")
    cmd = (
        "admin create storage gs://bucket/prefix?"
        f"service_account_key={tmp_path / 'key.json'} --label label"
    )
    cmd = f"{cmd} --connector {ID_0} --group {ID_0} --project {ID_0}"
    result = cli.run(cmd)
    assert result.exit_code == 0
    request = api.pop_first()
    assert request.json == {
        "label": "label",
        "url": "gs://bucket/prefix",
        "refs": {"connector": ID_0, "group": ID_0, "project": ID_0},
        "env": {"GS_SERVICE_ACCOUNT_KEY": '{"key": "value"}'},
    }
