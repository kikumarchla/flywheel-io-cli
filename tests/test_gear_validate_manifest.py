import json

import pytest

pytest.importorskip("flywheel_gear_toolkit")
pytest_plugins = "flywheel_gear_toolkit.testing"


def test_gear_validate_manifest_success(cli, tmp_path, manifest):
    with open(tmp_path / "manifest.json", "w", encoding="utf-8") as fp:
        json.dump(manifest, fp)
    res = cli.run(f"gear validate-manifest {tmp_path}")
    assert res.exit_code == 0
    assert "Validating manifest" in res.stdout


def test_gear_validate_manifest_fail(cli, tmp_path, manifest):
    del manifest["license"]
    with open(tmp_path / "manifest.json", "w", encoding="utf-8") as fp:
        json.dump(manifest, fp)
    res = cli.run(f"gear validate-manifest {tmp_path}")
    assert res.exit_code == 1
    assert "'license' is a required property" in res.stderr


def test_gear_validate_manifest_no_manfiest(cli, tmp_path):
    res = cli.run(f"gear validate-manifest {tmp_path}")
    assert res.exit_code == 1
    assert "A manifest is required" in res.stderr
