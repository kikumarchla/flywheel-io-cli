"""Storage admin commands tests."""
import json
import re

import orjson
import yaml
from fw_utils import assert_like

ID_0 = "000000000000000000000000"
DT_RE = r"\d\d\d\d-\d\d-\d\d \d\d:\d\d:\d\d"
STORAGE = {
    "_id": ID_0,
    "config": {"type": "fs"},
    "label": "Storage",
    "status_check": "success",
    "url": "s3://bucket/prefix",
}


def test_get_storages_empty(cli, api):
    api.add_response("/xfer/storages", {"total": 0, "results": []})
    result = cli.run("admin storages get")
    assert result.exit_code == 0
    assert result.stdout == "Nothing to show\n"


def test_get_storages(cli, api):
    storage_2 = STORAGE.copy()
    storage_2["label"] = "Storage 2"
    api.add_response("/xfer/storages", {"results": [STORAGE, storage_2]})
    result = cli.run("admin storages get")
    assert result.exit_code == 0
    assert result.stdout == (
        "ID                       Type Check   Label     \n"
        "000000000000000000000000 fs   success Storage   \n"
        "000000000000000000000000 fs   success Storage 2 \n"
    )


def test_get_storages_pagination(cli, api):
    def callback():
        if api.request.args.get("after_id") == ID_0:
            return {"results": [STORAGE]}
        return {"results": []}, 200

    api.add_callback("/xfer/storages", callback)
    result = cli.run(f"admin storages get --after-id {ID_0}")
    assert result.exit_code == 0
    assert result.stdout == (
        "ID                       Type Check   Label   \n"
        "000000000000000000000000 fs   success Storage \n"
    )


def test_get_storages_filtering(cli, api):
    def callback():
        if api.request.args.get("filter") == "config.type==fs,status_check==success":
            return {"results": [STORAGE]}
        return {"results": []}, 200

    api.add_callback("/xfer/storages", callback)
    filters = "--filter config.type==fs --filter status_check==success"
    result = cli.run(f"admin storages get {filters}")
    assert result.exit_code == 0
    assert result.stdout == (
        "ID                       Type Check   Label   \n"
        "000000000000000000000000 fs   success Storage \n"
    )


def test_get_storages_sorting(cli, api):
    def callback():
        if api.request.args.get("sort") == "created:desc":
            return {"results": [STORAGE]}
        return {"results": []}, 200

    api.add_callback("/xfer/storages", callback)
    result = cli.run("admin storages get --sort created:desc")
    assert result.exit_code == 0
    assert result.stdout == (
        "ID                       Type Check   Label   \n"
        "000000000000000000000000 fs   success Storage \n"
    )


def test_get_storages_json_output(cli, api):
    page = {"count": 1, "total": 2, "after_id": ID_0, "results": [STORAGE]}
    api.add_response("/xfer/storages", page)
    result = cli.run("admin storages get --output json")
    assert result.exit_code == 0
    assert_like(page, orjson.loads(result.stdout))


def test_get_storages_yaml_output(cli, api):
    page = {"count": 1, "total": 2, "after_id": ID_0, "results": [STORAGE]}
    api.add_response("/xfer/storages", page)
    result = cli.run("admin storages get --output yaml")
    assert result.exit_code == 0
    assert_like(page, yaml.safe_load(result.stdout))


def test_get_not_found(cli):
    result = cli.run(f"admin storage get {ID_0}")
    assert result.exit_code == 1
    assert "Error: Storage not found" in result.stderr


def test_get(cli, api):
    api.add_response(f"/xfer/storages/{ID_0}", STORAGE)
    result = cli.run(f"admin storage get {ID_0}")
    assert result.exit_code == 0
    assert result.stdout == (
        "   ID 000000000000000000000000 \n"
        "  URL s3://bucket/prefix       \n"
        "Label Storage                  \n"
        "Check success                  \n"
    )


def test_get_sotrage_with_notes(cli, api):
    storage = STORAGE.copy()
    storage["notes"] = "some note"
    api.add_response(f"/xfer/storages/{ID_0}", storage)
    result = cli.run(f"admin storage get {ID_0}")
    assert result.exit_code == 0
    assert result.stdout == (
        "   ID 000000000000000000000000 \n"
        "  URL s3://bucket/prefix       \n"
        "Label Storage                  \n"
        "Check success                  \n"
        "Notes some note                \n"
    )


def test_get_sotrage_with_failed_status_check(cli, api):
    storage = STORAGE.copy()
    storage["status_check"] = "failed"
    storage["status_check_reason"] = "failure reason"
    api.add_response(f"/xfer/storages/{ID_0}", storage)
    result = cli.run(f"admin storage get {ID_0}")
    assert result.exit_code == 0
    assert result.stdout == (
        "    ID 000000000000000000000000 \n"
        "   URL s3://bucket/prefix       \n"
        " Label Storage                  \n"
        " Check failed                   \n"
        "Reason failure reason           \n"
    )


def test_get_json_output(cli, api):
    api.add_response(f"/xfer/storages/{ID_0}", STORAGE)
    result = cli.run(f"admin storage get {ID_0} -o json")
    assert result.exit_code == 0
    assert_like(STORAGE, orjson.loads(result.stdout))


def test_get_yaml_output(cli, api):
    api.add_response(f"/xfer/storages/{ID_0}", STORAGE)
    result = cli.run(f"admin storage get {ID_0} -o yaml")
    assert result.exit_code == 0
    assert_like(STORAGE, yaml.safe_load(result.stdout))


def test_create_with_defaults(cli, api):
    api.add_response("/xfer/storages", STORAGE, method="POST")
    result = cli.run(f"admin storage create {STORAGE['url']}")
    assert result.exit_code == 0
    assert result.stdout == (
        "   ID 000000000000000000000000 \n"
        "  URL s3://bucket/prefix       \n"
        "Label Storage                  \n"
        "Check success                  "
    )
    request = api.pop_first()
    expected = {
        "label": re.compile(f"Created via CLI at {DT_RE}"),
        "url": "s3://bucket/prefix",
    }
    assert_like(expected, request.json)


def test_create_with_options(cli, api):
    api.add_response("/xfer/storages", STORAGE, method="POST")
    cmd = "admin storage create s3://bucket/prefix --label label"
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
        "admin storage create gs://bucket/prefix?"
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
        "admin storage create gs://bucket/prefix?"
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


def test_delete_storage(cli, api):
    api.add_response(f"/xfer/storages/{ID_0}", STORAGE, method="DELETE")
    result = cli.run(f"admin storage delete {ID_0}")
    assert result.exit_code == 0
    assert result.stdout.strip() == "Storage deleted"


def test_delete_storage_not_found(cli):
    result = cli.run(f"admin storage delete {ID_0}")
    assert result.exit_code == 1
    assert "Error: Storage not found" in result.stderr
