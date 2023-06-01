"""Test import."""
import copy
import json
import re
from datetime import datetime, timedelta

import fw_utils
import pytest
import yaml
from fw_utils import assert_like, format_datetime, get_datetime

ID_0 = "000000000000000000000000"
DT_RE = r"\d\d\d\d-\d\d-\d\d \d\d:\d\d:\d\d"

P_ID = "000000000000000000000001"
S_ID = "000000000000000000000002"
I_ID = "000000000000000000000003"
SC_ID = "000000000000000000000004"
PRJ = {"_id": P_ID, "label": "Project", "parents": {"group": "group"}}
STORAGE = {"config": {"type": "s3"}, "url": "s3://bucket"}
IMP = {
    "_id": I_ID,
    "label": "Import",
    "status": "running",
    "total_time": 10,
    "refs": {"project": P_ID, "storage": S_ID},
    "project": PRJ,
    "storage": STORAGE,
}
META = "{path}={sub}/{ses}/{acq}/*"
STATS = {
    "status": "running",
    "stage": "processing",
    "total_files": 4,
    "total_bytes": 20,
    "processed_files": 2,
    "processed_bytes": 10,
    "completed_files": 2,
    "completed_bytes": 10,
    "total_time": 10,
    "bytes_per_sec": 10,
}
SSE_HEADERS = {"content-type": "text/event-stream"}
SCHEDULE = {
    "_id": SC_ID,
    "active": True,
    "start": "2022-01-01",
    "end": "2022-01-01",
    "cron": "* * * * *",
    "operation": {
        "type": "import",
        "label": "abc",
        "refs": {"project": P_ID, "storage": S_ID},
    },
    "origin": "cli",
    "project": PRJ,
    "storage": STORAGE,
}
SCHEDULE_PAGE = {"results": [SCHEDULE]}


@pytest.fixture
def api(api):
    def schedule_patch():
        response = SCHEDULE.copy()
        response.update(api.request.json)
        return response

    api.add_response(f"/api/projects/{P_ID}", PRJ)
    api.add_response(f"/xfer/storages/{S_ID}", STORAGE)
    api.add_response("/xfer/imports", IMP, method="POST")
    api.add_response(f"/xfer/imports/{I_ID}", IMP)
    api.add_response(f"/xfer/imports/{I_ID}/stats", STATS)
    api.add_response(f"/xfer/imports/{I_ID}/events", "", headers=SSE_HEADERS)
    api.add_response("/xfer/schedules", SCHEDULE_PAGE, method="GET")
    api.add_response("/xfer/schedules", SCHEDULE, method="POST")
    api.add_response(f"/xfer/schedules/{SC_ID}", SCHEDULE)
    api.add_callback(f"/xfer/schedules/{SC_ID}", schedule_patch, methods=["PATCH"])
    return api


def test_run_import_with_invalid_project(cli):
    result = cli.run(f"import run -p prj -s {S_ID} -m {META}")
    assert result.exit_code == 1
    assert "Error: Invalid project path/id" in result.stderr


def test_run_import_with_invalid_project_not_exists(cli):
    result = cli.run(f"import run -p {ID_0} -s {S_ID} -m {META}")
    assert result.exit_code == 1
    assert "Error: Could not find project" in result.stderr


def test_run_import_with_invalid_storage(cli):
    result = cli.run(f"import run -p {P_ID} -s foo -m {META}")
    assert result.exit_code == 1
    assert "Error: Invalid storage id" in result.stderr


def test_run_import_with_defaults(cli, api):
    result = cli.run(f"import run -p {P_ID} -s {S_ID} -m {META} --no-wait")
    assert result.exit_code == 0
    assert result.stdout == (
        "Import 000000000000000000000003   running  10s - processing ...\n"
        "Storage s3://bucket\n"
        "Project fw://group/Project\n"
        "Total               4 files        20B\n"
        "Processed           2 files        10B\n"
        "Transferred         2 files        10B"
    )
    assert_like(import_post(), api.request_map["POST /xfer/imports"].json)


def test_run_import_with_full_stats(cli, api):
    stats = STATS.copy()
    stats.update(
        total_files=4,
        total_bytes=20,
        processed_files=4,
        processed_bytes=20,
        completed_files=2,
        completed_bytes=10,
        skipped_files=1,
        skipped_bytes=5,
        failed_files=1,
        failed_bytes=5,
    )
    api.add_response(f"/xfer/imports/{I_ID}/stats", stats)
    result = cli.run(f"import run -p {P_ID} -s {S_ID} -m {META} --no-wait")
    assert result.exit_code == 0
    assert result.stdout == (
        "Import 000000000000000000000003   running  10s - processing ...\n"
        "Storage s3://bucket\n"
        "Project fw://group/Project\n"
        "Total               4 files        20B\n"
        "Processed           4 files        20B\n"
        "Transferred         2 files        10B\n"
        "Skipped              1 file         5B\n"
        "Failed               1 file         5B"
    )
    assert_like(import_post(), api.request_map["POST /xfer/imports"].json)


def test_run_import_with_stage(cli, api):
    import_ = {"stage": "processing", **IMP}
    api.add_response(f"/xfer/imports/{I_ID}", import_)
    result = cli.run(f"import run -p {P_ID} -s {S_ID} -m {META} --no-wait")
    assert result.exit_code == 0
    assert result.stdout == (
        "Import 000000000000000000000003   running  10s - processing ...\n"
        "Storage s3://bucket\n"
        "Project fw://group/Project\n"
        "Total               4 files        20B\n"
        "Processed           2 files        10B\n"
        "Transferred         2 files        10B"
    )


def test_run_import_with_failure(cli, api):
    stats = {
        "status": "failed",
        "total_time": 20,
        "total_files": 4,
        "total_bytes": 20,
        "processed_files": 4,
        "processed_bytes": 20,
        "completed_files": 2,
        "completed_bytes": 10,
        "skipped_files": 1,
        "skipped_bytes": 5,
        "failed_files": 1,
        "failed_bytes": 5,
    }
    api.add_response(f"/xfer/imports/{I_ID}/stats", stats)
    result = cli.run(f"import run -p {P_ID} -s {S_ID} -m {META}")
    assert result.exit_code == 1
    assert result.stdout == (
        "Import 000000000000000000000003   failed  20s\n"
        "Storage s3://bucket\n"
        "Project fw://group/Project\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━╸━━━━━━━━━━━━╸━━━━━━━━━━━━ 100%\n"
        "Total               4 files        20B\n"
        "Processed           4 files        20B\n"
        "Transferred         2 files        10B\n"
        "Skipped              1 file         5B\n"
        "Failed               1 file         5B"
    )


def test_run_import_with_invalid_yaml(cli, api):
    rule = 'include:["path=~a"],mappings:["{path}={sub}"],type:x,zip:true'
    result = cli.run(f"import run -p {P_ID} -s {S_ID} --rule '{rule}' --no-wait")
    assert result.exit_code == 0
    expected = import_post()
    expected["rules"].append(
        {
            "include": ["path=~a"],
            "mappings": [["{path}", "{subject.label}"]],
            "type": "x",
            "zip": True,
        }
    )

    assert_like(expected, api.request_map["POST /xfer/imports"].json)


def test_get_import_text(cli):
    result = cli.run(f"import get {I_ID}")
    assert result.exit_code == 0
    assert result.stdout == (
        "Import 000000000000000000000003   running  10s - processing ...\n"
        "Storage s3://bucket\n"
        "Project fw://group/Project\n"
        "Total               4 files        20B\n"
        "Processed           2 files        10B\n"
        "Transferred         2 files        10B"
    )


def test_get_import_json(cli):
    result = cli.run(f"import get {I_ID} -o json")
    assert result.exit_code == 0
    assert result.stdout[0] == "{"
    assert_like(IMP, json.loads(result.stdout))


def test_get_import_yaml(cli):
    result = cli.run(f"import get {I_ID} -o yaml")
    assert result.exit_code == 0
    assert result.stdout[0] != "{"
    assert_like(IMP, yaml.safe_load(result.stdout))


def test_get_import_not_found(cli, api):
    resp = {"message": "No such import"}
    api.add_response(f"/xfer/imports/{ID_0}", resp, status=404)
    result = cli.run(f"import get {ID_0}")
    assert result.exit_code == 1
    assert "Error: No such import" in result.stderr


def test_cancel_import(cli, api):
    imp, stats = IMP.copy(), STATS.copy()
    api.add_response(f"/xfer/imports/{I_ID}", imp)
    api.add_response(f"/xfer/imports/{I_ID}/stats", stats)

    def cancel_cb():
        imp["status"] = stats["status"] = "canceling"
        imp["stage"] = stats["stage"] = None
        return imp

    api.add_callback(f"/xfer/imports/{I_ID}/cancel", cancel_cb, methods=["POST"])
    result = cli.run(f"import cancel {I_ID} --no-wait")
    assert result.exit_code == 0
    expected = STATS.copy()
    expected.update(status="canceling", stage=None)
    assert result.stdout == (
        "Import 000000000000000000000003   canceling  10s\n"
        "Storage s3://bucket\n"
        "Project fw://group/Project\n"
        "Total               4 files        20B\n"
        "Processed           2 files        10B\n"
        "Transferred         2 files        10B"
    )


def test_list_imports(cli, api, mocker):
    now = datetime.now()
    mocker.patch("fw_utils.get_datetime", now)
    id_0 = f"{'ID':<24}"  # header
    imp_1 = IMP.copy()
    imp_1["_id"] = id_1 = f"{0:024d}"
    imp_1["project"] = {"parents": {"group": "grp"}, "label": "prj"}
    imp_1["storage"] = {"url": "s3://bucket"}
    imp_2 = imp_1.copy()
    imp_2["_id"] = id_2 = f"{1:024d}"
    imp_2["status"] = "success"
    imp_2["completed"] = fw_utils.format_datetime(now - timedelta(seconds=10))
    api.add_response("/xfer/imports", {"results": [imp_1, imp_2]})
    result = cli.run("imports list")
    assert result.exit_code == 0
    assert result.stdout == (
        f"{id_0}  Status   Elapsed  Completed  Source       Destination   \n"
        f"{id_1}  running  10s      -          s3://bucket  fw://grp/prj  \n"
        f"{id_2}  success  10s      10s ago    s3://bucket  fw://grp/prj  \n"
    )


def test_list_imports_empty(cli, api):
    api.add_response("/xfer/imports", {"results": []})
    result = cli.run("imports list")
    assert result.exit_code == 0
    assert result.stdout == "Nothing to show\n"


def test_import_schedule_create(cli, api):
    cmd = f"import schedule create -p {P_ID} -s {S_ID} "
    cmd += "--start 2022-01-01 --end 2022-01-02 --cron '* * * * *'"
    result = cli.run(cmd)

    assert result.exit_code == 0
    assert result.stdout.strip() == f"Created schedule with ID {SC_ID}"
    assert_like(
        {
            "start": format_datetime(get_datetime("2022-01-01")),
            "end": format_datetime(get_datetime("2022-01-02")),
            "cron": "* * * * *",
            "operation": {
                "type": "import",
                "label": "Scheduled import - created via CLI",
            },
        },
        api.request_map["POST /xfer/schedules"].json,
    )


def test_import_schedule_list(cli, api):
    cmd = "import schedule list"
    result = cli.run(cmd)

    assert result.exit_code == 0
    assert result.stdout == (
        "ID                        Source       Destination         \n"
        "000000000000000000000004  s3://bucket  fw://group/Project  \n"
    )


def test_import_schedule_list_all(cli, api):
    cmd = "import schedule list --all"
    result = cli.run(cmd)

    assert result.exit_code == 0
    assert result.stdout == (
        "ID                        Source       Destination         \n"
        "000000000000000000000004  s3://bucket  fw://group/Project  \n"
    )


def test_import_schedule_list_empty(cli, api):
    api.add_response("/xfer/schedules", {"results": []}, method="GET")
    cmd = "import schedule list"
    result = cli.run(cmd)

    assert result.exit_code == 0
    assert result.stdout == "Nothing to show\n"


def test_import_schedule_get(cli, api):
    cmd = f"import schedule get {SC_ID}"
    result = cli.run(cmd)

    assert result.exit_code == 0
    assert result.stdout == (
        "ID 000000000000000000000004\n"
        "Start 2022-01-01 00:00:00\n"
        "End 2022-01-01 00:00:00\n"
        "Cron * * * * *\n"
        "Project fw://group/Project\n"
        "Storage s3://bucket\n"
    )


def test_import_schedule_get_invalid(cli, api):
    sch = copy.deepcopy(SCHEDULE)
    sch["operation"]["type"] = "invalid"
    api.add_response(f"/xfer/schedules/{SC_ID}", sch, method="GET")

    cmd = f"import schedule get {SC_ID}"
    result = cli.run(cmd)

    assert result.exit_code == 1


def test_import_schedule_get_inactive(cli, api):
    sch = copy.deepcopy(SCHEDULE)
    sch["active"] = False
    api.add_response(f"/xfer/schedules/{SC_ID}", sch, method="GET")

    cmd = f"import schedule get {SC_ID}"
    result = cli.run(cmd)

    assert result.exit_code == 0
    assert result.stdout == (
        "ID 000000000000000000000004\n"
        "Active False\n"
        "Start 2022-01-01 00:00:00\n"
        "End 2022-01-01 00:00:00\n"
        "Cron * * * * *\n"
        "Project fw://group/Project\n"
        "Storage s3://bucket\n"
    )


def test_import_update_schedule(cli, api):
    cmd = f"import schedule update {SC_ID} --cron '*/5 * * * *' --start null"
    result = cli.run(cmd)
    assert result.exit_code == 0
    assert_like(
        {"cron": "*/5 * * * *", "start": None},
        api.request_map[f"PATCH /xfer/schedules/{SC_ID}"].json,
    )


def test_import_update_schedule_raises_w_invalid_op_type(cli, api):
    schedule = {"_id": SC_ID, "operation": {"type": "export"}}
    api.add_response(f"/xfer/schedules/{SC_ID}", schedule)
    cmd = f"import schedule update {SC_ID} --cron '*/5 * * * *'"
    result = cli.run(cmd)
    assert result.exit_code == 1
    assert "Unexpected schedule operation type" in result.stderr


def test_import_cancel_schedule(cli, api):
    cmd = f"import schedule cancel {SC_ID}"
    result = cli.run(cmd)
    assert result.exit_code == 0
    assert_like(
        {"active": False},
        api.request_map[f"PATCH /xfer/schedules/{SC_ID}"].json,
    )


def test_import_cancel_schedule_raises_w_invalid_op_type(cli, api):
    schedule = {"_id": SC_ID, "operation": {"type": "export"}}
    api.add_response(f"/xfer/schedules/{SC_ID}", schedule)
    cmd = f"import schedule cancel {SC_ID}"
    result = cli.run(cmd)
    assert result.exit_code == 1
    assert "Unexpected schedule operation type" in result.stderr


# HELPERS

TMPLT = "{subject.label}/{session.label}/{acquisition.label}/*"


def import_post(**kwargs):
    kwargs.setdefault("label", re.compile(f"Import - created via CLI at {DT_RE}"))
    refs = kwargs.setdefault("refs", {})
    refs.setdefault("project", P_ID)
    refs.setdefault("storage", S_ID)
    root_rule = kwargs.setdefault("rules", [{}])[0]
    root_rule.setdefault("level", "acquisition")
    root_rule.setdefault("mappings", [["{path}", TMPLT]])
    return kwargs
