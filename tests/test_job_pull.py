import json
from pathlib import Path

import pytest


@pytest.fixture
def cli_admin(cli):
    existing = cli.get_config()
    existing["profiles"][0]["is_admin"] = True
    cli.set_config(existing)
    return cli


def test_user_not_admin(cli):
    res = cli.run("job pull test test")
    assert res.exit_code == 1
    assert "Job pull requires site-admin" in res.stderr


def test_success(cli_admin, api, tmp_path):
    api.add_response(
        "/api/jobs/test",
        {
            "id": "test",
            "gear_id": "test-gear",
            "gear_info": {"name": "test-gear", "version": "0.1.0"},
            "config": {
                "inputs": {
                    "api-key": {"base": "api-key"},
                    "test1": {
                        "base": "file",
                        "location": {
                            "name": "test-file",
                            "path": "/flywheel/v0/input/test1/test-file",
                        },
                        "hierarchy": {"id": "test", "type": "acquisition"},
                    },
                }
            },
        },
    )
    api.add_response("/api/acquisitions/test/files/test-file", {})
    api.add_response("/api/gears/test-gear/", {"gear": {"name": "test-gear"}})
    res = cli_admin.run(f"job pull test {tmp_path}")
    base_dir = tmp_path / "test-gear-0.1.0-test"
    assert (base_dir / "input").is_dir()
    assert (base_dir / "output").is_dir()
    assert (base_dir / "work").is_dir()
    assert (base_dir / "input/test1/test-file").is_file()
    assert (base_dir / "manifest.json").is_file()
    assert (base_dir / "config.json").is_file()
    assert res.exit_code == 0
    assert "Pulling manifest" in res.stdout
    assert "Pulling job inputs" in res.stdout
    assert "Writing run.sh" in res.stdout
    with open(base_dir / "run.sh", "r", encoding="utf-8") as fp:
        base_folder = str(base_dir)
        exp = (
            "#!/usr/bin/env bash \n\nIMAGE=None\n\n# Command:\n"
            "docker run \\\n\t"
            f"-v {base_folder}/input:/flywheel/v0/input \\\n\t"
            f"-v {base_folder}/output:/flywheel/v0/output \\\n\t"
            f"-v {base_folder}/work:/flywheel/v0/work \\\n\t"
            f"-v {base_folder}/config.json:/flywheel/v0/config.json \\\n\t"
            f"-v {base_folder}/manifest.json:/flywheel/v0/manifest.json \\\n\t"
            "$IMAGE\n"
        )
        assert fp.read() == exp
    with open(base_dir / ".input_map.json", "r", encoding="utf-8") as fp:
        i_map = json.load(fp)
        assert len(i_map) == 1
        assert i_map["/flywheel/v0/input/test1/test-file"] == str(
            Path(base_dir / "input/test1/test-file")
        )


@pytest.mark.parametrize(
    "code,exp",
    [
        (404, "Input file doesn't exist"),
        (405, "Unhandled error downloading input"),
    ],
)
def test_fails_downloading_input(cli_admin, api, tmp_path, code, exp):
    api.add_response("/api/users/self", {"root": True})
    api.add_response(
        "/api/jobs/test",
        {
            "id": "test",
            "gear_id": "test-gear",
            "gear_info": {"name": "test-gear", "version": "0.1.0"},
            "config": {
                "inputs": {
                    "api-key": {"base": "api-key"},
                    "test1": {
                        "base": "file",
                        "location": {
                            "name": "test-file",
                            "path": "/flywheel/v0/input/test1/test-file",
                        },
                        "hierarchy": {"id": "test", "type": "acquisition"},
                    },
                }
            },
        },
    )
    api.add_response("/api/acquisitions/test/files/test-file", status=code)
    api.add_response("/api/gears/test-gear/", {"gear": {"name": "test-gear"}})
    res = cli_admin.run(f"job pull test {tmp_path}")
    assert res.exit_code == 1
    assert exp in res.stderr
