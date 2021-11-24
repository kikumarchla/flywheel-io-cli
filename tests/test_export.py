"""Test export."""
import re

import pytest
from fw_utils import assert_like, attrify, hrsize, hrtime

ID_0 = "000000000000000000000000"
ID_1 = "000000000000000000000001"
DT_RE = r"\d\d\d\d-\d\d-\d\d \d\d:\d\d:\d\d"

PRJ = {"_id": ID_0, "label": "Project"}
EXP = {"_id": ID_0, "label": "Export", "status": "running"}
STATS = {
    "status": "running",
    "completed_bytes": 5,
    "total_bytes": 10,
    "total_time": 10,
    "bytes_per_sec": 10,
}


@pytest.fixture
def api(api):
    api.add_response(f"/api/projects/{ID_0}", PRJ)
    api.add_response("/xfer/exports", EXP, method="POST")
    api.add_response(f"/xfer/exports/{ID_0}/stats", STATS)
    return api


def test_export_with_invalid_project(cli):
    result = cli.run("export hosted prj storage")
    assert result.exit_code == 1
    assert "Error: Invalid project path/id" in result.stderr


def test_export_with_invalid_project_not_exists(cli):
    result = cli.run(f"export hosted {ID_1} storage")
    assert result.exit_code == 1
    assert "Error: Project not found" in result.stderr


def test_export_with_invalid_storage(cli):
    result = cli.run(f"export hosted {ID_0} storage")
    assert result.exit_code == 1
    assert "Error: Invalid storage id" in result.stderr


EXPORT_CMD = f"export hosted {ID_0} {ID_0}"


def test_export_with_defaults(cli, api):
    result = cli.run(EXPORT_CMD)
    assert result.exit_code == 0
    assert result.stdout == (
        f"{expected_output(STATS)}\n"
        "To watch the export progress run the following command:\n"
        "fw-beta export hosted --show 000000000000000000000000 --wait\n"
    )
    assert_like(export_post(), api.request_map["POST /xfer/exports"].json)


def test_export_with_include_exclude(cli, api):
    result = cli.run(f"{EXPORT_CMD} --include sub=~a --include ses=b --exclude acq!=c")
    assert result.exit_code == 0
    include = ["subject.label=~a", "session.label=b"]
    exclude = ["acquisition.label!=c"]
    expected = export_post(templates=[{"include": include, "exclude": exclude}])
    assert_like(expected, api.request_map["POST /xfer/exports"].json)


def test_export_with_extra_template(cli, api):
    result = cli.run(f"{EXPORT_CMD} --template 'level: subject'")
    assert result.exit_code == 0
    expected = export_post(templates=[{}, {"level": "subject"}])
    assert_like(expected, api.request_map["POST /xfer/exports"].json)


def test_export_with_project_path(cli, api):
    lookup_resp = {"_id": ID_0, "label": "prj", "node_type": "project"}
    api.add_response("/api/lookup", lookup_resp, method="POST")
    result = cli.run(f"export hosted grp/prj {ID_0}")
    assert result.exit_code == 0
    assert result.stdout == (
        f"{expected_output(STATS)}\n"
        "To watch the export progress run the following command:\n"
        "fw-beta export hosted --show 000000000000000000000000 --wait\n"
    )


def test_export_show(cli):
    result = cli.run(f"export hosted --show {ID_0}")
    assert result.exit_code == 0
    assert result.stdout.strip() == expected_output(STATS)


def test_export_show_with_stage(cli, api):
    stats_resp = STATS.copy()
    stats_resp["stage"] = "processing_items"
    api.add_response(f"/xfer/exports/{ID_0}/stats", stats_resp, method="GET")
    result = cli.run(f"export hosted --show {ID_0}")
    assert result.exit_code == 0
    assert result.stdout.strip() == expected_output(stats_resp)


def test_export_show_failed(cli, api):
    stats_resp = STATS.copy()
    stats_resp["status"] = "failed"
    api.add_response(f"/xfer/exports/{ID_0}/stats", stats_resp, method="GET")
    result = cli.run(f"export hosted --show {ID_0}")
    assert result.exit_code == 1
    assert result.stdout.strip() == expected_output(stats_resp)


def test_export_cancel(cli, api):
    stats_resp = {"status": "canceled"}
    stats_resp.setdefault("completed_bytes", None)
    stats_resp.setdefault("total_bytes", None)
    stats_resp.setdefault("total_time", 20)
    stats_resp.setdefault("bytes_per_sec", None)
    api.add_response(f"/xfer/exports/{ID_0}/stats", stats_resp, method="GET")
    api.add_response(f"/xfer/exports/{ID_0}/cancel", EXP, method="POST")
    result = cli.run(f"export hosted --cancel {ID_0}")
    assert result.exit_code == 0
    assert result.stdout.strip() == expected_output(stats_resp)


def test_export_template_path_escape_curly(cli, api):
    result = cli.run(f"{EXPORT_CMD} --template-path " + r"'{acq}\{\}'")
    assert result.exit_code == 0
    expected = export_post(templates=[{"path": r"{acquisition.label}\{\}"}])
    assert_like(expected, api.request_map["POST /xfer/exports"].json)


def test_export_raises_with_invalid_template_field(cli):
    result = cli.run(f"{EXPORT_CMD} --level subject --template-path '{{acq}}'")
    assert result.exit_code == 1
    result = cli.run(f"{EXPORT_CMD} --template-path '{{invalid}}'")
    assert result.exit_code == 1
    # TODO improve and validate error message


def test_export_raises_with_invalid_filter_filed(cli):
    result = cli.run(f"{EXPORT_CMD} --level subject --include acq=b")
    assert result.exit_code == 1
    # TODO improve and validate error message


def export_post(**kwargs):
    kwargs.setdefault("label", re.compile(f"Created via CLI at {DT_RE}"))
    refs = kwargs.setdefault("refs", {})
    refs.setdefault("project", ID_0)
    refs.setdefault("storage", ID_0)
    root_tmpl = kwargs.setdefault("templates", [{}])[0]
    root_tmpl.setdefault("level", "acquisition")
    root_tmpl.setdefault("include", [])
    root_tmpl.setdefault("exclude", [])
    path = (
        "{project.label}/{subject.label}/{session.label}/"
        "{acquisition.label}/{file.name}"
    )
    root_tmpl.setdefault("path", path)
    root_tmpl.setdefault("unzip", False)
    root_tmpl.setdefault("unzip_paths", "original")
    kwargs.setdefault("overwrite_existing", "auto")
    kwargs.setdefault("delete_extra", False)
    return kwargs


def test_logs(cli, api):
    def logs_redirect_cb():
        return "src_path,dst_path,status,status_reason\r\nsrc,dst,success,\r\n", 200

    api.add_callback("/signed-url", logs_redirect_cb)
    api.add_response(f"/xfer/exports/{ID_0}/logs", {"url": f"{api.url}/signed-url"})
    result = cli.run(f"export hosted --logs {ID_0}")
    assert result.exit_code == 0
    expected = "src_path,dst_path,status,status_reason\nsrc,dst,success,"
    assert result.stdout.strip() == expected


def test_logs_not_raises_when_no_logs_available(cli, api):
    api.add_response(f"/xfer/exports/{ID_0}/logs", status=404)
    result = cli.run(f"export hosted --logs {ID_0}")
    assert result.exit_code == 0
    assert result.stdout.strip() == "Nothing to show"


def expected_output(stats):
    stats = attrify(stats)
    id_line_parts = [f"Export {ID_0}"]
    stage = stats.get("stage")
    if stage:
        id_line_parts.append(f"- {stage.replace('_', ' ')} ...")
    cb, tb = stats.completed_bytes, stats.total_bytes
    c_bar = int((50 / (tb or 1)) * (cb or 0))
    pbar_parts = [f"{stats.status:<10}", f"{'━'*c_bar:<50}"]
    if stats.total_time is not None:
        pbar_parts.append(f"{hrtime(stats.total_time):>8}")
    if cb is not None and tb is not None:
        cb_tb = f"{hrsize(cb)}/{hrsize(tb)}"
        pbar_parts.append(f"{cb_tb:>10}")
    if stats.bytes_per_sec is not None:
        speed = f"{hrsize(stats.bytes_per_sec)}/s"
        pbar_parts.append(f"{speed:>8}")
    return f"{' '.join(id_line_parts)}\n{' '.join(pbar_parts)}"
