"""Test import."""
import re

import pytest
from fw_utils import assert_like, attrify, hrsize

ID_0 = "000000000000000000000000"
DT_RE = r"\d\d\d\d-\d\d-\d\d \d\d:\d\d:\d\d"

P_ID = "000000000000000000000001"
S_ID = "000000000000000000000002"
I_ID = "000000000000000000000002"
PRJ = {"_id": P_ID, "label": "Project"}
PRG = {"completed_bytes": 5, "total_bytes": 10}
IMP = {"_id": I_ID, "label": "Import", "status": "running", "progress": PRG}
META = "{sub}/{ses}/{acq}/{file}={filepath}"


@pytest.fixture
def api(api):
    api.add_response(f"/api/projects/{P_ID}", PRJ)
    api.add_response("/xfer/imports", IMP, method="POST")
    api.add_response(f"/xfer/imports/{I_ID}", IMP)
    return api


def test_import_with_invalid_project(cli):
    result = cli.run(f"import run -p prj -s {S_ID} --meta {META}")
    assert result.exit_code == 1
    assert "Error: Invalid project path/id" in result.stderr


def test_import_with_invalid_project_not_exists(cli):
    result = cli.run(f"import run -p {ID_0} -s {S_ID} --meta {META}")
    assert result.exit_code == 1
    assert "Error: Could not find project" in result.stderr


def test_import_with_invalid_storage(cli):
    result = cli.run(f"import run -p {P_ID} -s foo --meta {META}")
    assert result.exit_code == 1
    assert "Error: Invalid storage id" in result.stderr


def test_import_with_defaults(cli, api):
    result = cli.run(f"import run -p {P_ID} -s {S_ID} --meta {META}")
    assert result.exit_code == 0
    assert result.stdout == f"{expected_output(IMP)}"
    assert_like(import_post(), api.request_map["POST /xfer/imports"].json)


def test_import_with_stage(cli, api):
    import_ = {"stage": "processing", **IMP}
    api.add_response(f"/xfer/imports/{I_ID}", import_)
    result = cli.run(f"import run -p {P_ID} -s {S_ID} --meta {META}")
    assert result.exit_code == 0
    assert result.stdout == f"{expected_output(import_)}"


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
    id_line_parts = [f"Import {stats['_id']}"]
    stage = stats.get("stage")
    if stage:
        id_line_parts.append(f"- {stage.replace('_', ' ')} ...")
    progress = stats.get("progress", {})
    cb, tb = progress.get("completed_bytes"), progress.get("total_bytes")
    c_bar = int((40 / (tb or 1)) * (cb or 0))
    pbar_parts = [f"{stats.status:<10}", f"{'━'*c_bar:<40}"]
    if cb is not None and tb is not None:
        cb_tb = f"{hrsize(cb)}/{hrsize(tb)}"
        pbar_parts.append(f"{cb_tb:>10}")
    return f"{' '.join(id_line_parts)}\n{' '.join(pbar_parts)}"
