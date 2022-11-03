"""Test import."""
import json
import re
from datetime import datetime, timedelta

import fw_utils
import pytest
import yaml
from fw_utils import assert_like, attrify, hrsize, hrtime

ID_0 = "000000000000000000000000"
DT_RE = r"\d\d\d\d-\d\d-\d\d \d\d:\d\d:\d\d"

P_ID = "000000000000000000000001"
S_ID = "000000000000000000000002"
I_ID = "000000000000000000000003"
PRJ = {"_id": P_ID, "label": "Project"}
IMP = {"_id": I_ID, "label": "Import", "status": "running", "total_time": 10}
META = "{sub}/{ses}/{acq}/{file}={filepath}"
STATS = {
    "status": "running",
    "stage": "processing",
    "completed_bytes": 5,
    "total_bytes": 10,
    "total_time": 10,
    "bytes_per_sec": 10,
}


@pytest.fixture
def api(api):
    api.add_response(f"/api/projects/{P_ID}", PRJ)
    api.add_response("/xfer/imports", IMP, method="POST")
    api.add_response(f"/xfer/imports/{I_ID}", IMP)
    api.add_response(f"/xfer/imports/{I_ID}/stats", STATS)
    return api


def test_run_import_with_invalid_project(cli):
    result = cli.run(f"import run -p prj -s {S_ID} --pattern {META}")
    assert result.exit_code == 1
    assert "Error: Invalid project path/id" in result.stderr


def test_run_import_with_invalid_project_not_exists(cli):
    result = cli.run(f"import run -p {ID_0} -s {S_ID} --pattern {META}")
    assert result.exit_code == 1
    assert "Error: Could not find project" in result.stderr


def test_run_import_with_invalid_storage(cli):
    result = cli.run(f"import run -p {P_ID} -s foo --pattern {META}")
    assert result.exit_code == 1
    assert "Error: Invalid storage id" in result.stderr


def test_run_import_with_defaults(cli, api):
    result = cli.run(f"import run -p {P_ID} -s {S_ID} --pattern {META}")
    assert result.exit_code == 0
    assert result.stdout == f"{expected_output(STATS)}"
    assert_like(import_post(), api.request_map["POST /xfer/imports"].json)


def test_run_import_with_stage(cli, api):
    import_ = {"stage": "processing", **IMP}
    api.add_response(f"/xfer/imports/{I_ID}", import_)
    result = cli.run(f"import run -p {P_ID} -s {S_ID} --pattern {META}")
    assert result.exit_code == 0
    assert result.stdout == f"{expected_output(STATS)}"


def test_run_import_with_failure(cli, api):
    stats = {"status": "failed", "total_time": 20}
    api.add_response(f"/xfer/imports/{I_ID}/stats", stats)
    result = cli.run(f"import run -p {P_ID} -s {S_ID} --pattern {META}")
    assert result.exit_code == 1
    assert result.stdout.strip() == expected_output(stats)


def test_get_import_text(cli):
    result = cli.run(f"import get {I_ID}")
    assert result.exit_code == 0
    assert result.stdout == f"{expected_output(STATS)}"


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


def test_cancel_import(cli, api):
    imp, stats = IMP.copy(), STATS.copy()
    api.add_response(f"/xfer/imports/{I_ID}", imp)
    api.add_response(f"/xfer/imports/{I_ID}/stats", stats)

    def cancel_cb():
        imp["status"] = stats["status"] = "canceling"
        imp["stage"] = stats["stage"] = None
        return imp

    api.add_callback(f"/xfer/imports/{I_ID}/cancel", cancel_cb, methods=["POST"])
    result = cli.run(f"import cancel {I_ID}")
    assert result.exit_code == 0
    expected = STATS.copy()
    expected.update(status="canceling", stage=None)
    assert result.stdout == f"{expected_output(expected)}"


def test_list_imports(cli, api, mocker):
    now = datetime.now()
    mocker.patch("fw_utils.get_datetime", now)
    imp = IMP.copy()
    imp["project"] = {"label": "prj-label"}
    imp["storage"] = {"url": "s3://bucket"}
    imp_2 = imp.copy()
    imp_2["status"] = "success"
    imp_2["completed"] = fw_utils.format_datetime(now - timedelta(seconds=10))
    api.add_response("/xfer/imports", {"results": [imp, imp_2]})
    result = cli.run("imports list")
    assert result.exit_code == 0
    assert result.stdout == (
        "Status   Elapsed  Completed  Source       Destination  \n"
        "running      10s          -  s3://bucket  prj-label    \n"
        "success      10s    10s ago  s3://bucket  prj-label    \n"
    )


def test_list_imports_with_ids(cli, api):
    imp = IMP.copy()
    imp["project"] = {"label": "prj-label"}
    imp["storage"] = {"url": "s3://bucket"}
    api.add_response("/xfer/imports", {"results": [imp]})
    result = cli.run("imports list --ids")
    assert result.exit_code == 0
    assert result.stdout == (
        f"{'ID':<24}  Status   Elapsed  Completed  Source       Destination  \n"
        f"{I_ID}  running      10s          -  s3://bucket  prj-label    \n"
    )


def test_list_imports_empty(cli, api):
    api.add_response("/xfer/imports", {"results": []})
    result = cli.run("imports list")
    assert result.exit_code == 0
    assert result.stdout == "Nothing to show\n"


# HELPERS


def import_post(**kwargs):
    kwargs.setdefault("label", re.compile(f"Import - created via CLI at {DT_RE}"))
    refs = kwargs.setdefault("refs", {})
    refs.setdefault("project", P_ID)
    refs.setdefault("storage", S_ID)
    root_rule = kwargs.setdefault("rules", [{}])[0]
    root_rule.setdefault("level", "acquisition")
    root_rule.setdefault("patterns", [["{sub}/{ses}/{acq}/{file}", "{filepath}"]])
    return kwargs


def expected_output(stats):
    stats = attrify(stats)
    id_line_parts = [f"Import {I_ID}"]
    stage = stats.get("stage")
    if stage:
        id_line_parts.append(f"- {stage.replace('_', ' ')} ...")
    cb, tb = stats.get("completed_bytes"), stats.get("total_bytes")
    c_bar = int((40 / (tb or 1)) * (cb or 0))
    pbar_parts = [f"{stats.status:<10}", f"{'━'*c_bar:<40}"]
    if stats.total_time is not None:
        pbar_parts.append(f"{hrtime(stats.total_time):>8}")
    if cb is not None and tb is not None:
        cb_tb = f"{hrsize(cb)}/{hrsize(tb)}"
        pbar_parts.append(f"{cb_tb:>10}")
    if stats.get("bytes_per_sec") is not None:
        speed = f"{hrsize(stats.bytes_per_sec)}/s"
        pbar_parts.append(f"{speed:>8}")
    return f"{' '.join(id_line_parts)}\n{' '.join(pbar_parts)}"
