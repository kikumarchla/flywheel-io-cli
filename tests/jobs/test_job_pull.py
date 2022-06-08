import json
from pathlib import Path

import docker
import pytest


def test_user_not_admin(cli):
    res = cli.run("job pull test test")
    assert res.exit_code == 1
    assert "Job pull requires site-admin" in res.stderr


@pytest.mark.parametrize("version", [None, 2])
def test_success(cli_admin, api, tmp_path, mocker, version):
    d_client = mocker.patch("fw_cli.commands.job.pull.docker")
    job = {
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
                    "object": {},
                },
            },
        },
    }
    if version:
        job["config"]["inputs"]["test1"]["object"] = {"version": version}
    api.add_response("/api/jobs/test", job)
    api.add_response("/api/acquisitions/test/files/test-file", {})
    api.add_response(
        "/api/gears/test-gear/",
        {
            "gear": {
                "name": "test-gear",
                "environment": {"PATH": "/my/favorite/path"},
                "command": "python3 run.py",
            }
        },
    )
    res = cli_admin.run(f"job pull test {tmp_path}")
    base_dir = tmp_path / "test-gear-0.1.0-test"
    endpoint = "GET /api/acquisitions/test/files/test-file"
    assert api.request_map[endpoint]["params"] == ({"version": "2"} if version else {})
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
            "docker run --entrypoint='python3 run.py'\\\n\t"
            f"-e PATH=/my/favorite/path\\\n\t"
            f"-v {base_folder}/input:/flywheel/v0/input\\\n\t"
            f"-v {base_folder}/output:/flywheel/v0/output\\\n\t"
            f"-v {base_folder}/work:/flywheel/v0/work\\\n\t"
            f"-v {base_folder}/config.json:/flywheel/v0/config.json\\\n\t"
            f"-v {base_folder}/manifest.json:/flywheel/v0/manifest.json\\\n\t"
            "$IMAGE\n"
        )
        assert fp.read() == exp
    with open(base_dir / ".input_map.json", "r", encoding="utf-8") as fp:
        i_map = json.load(fp)
        assert len(i_map) == 1
        assert i_map["/flywheel/v0/input/test1/test-file"] == str(
            Path(base_dir / "input/test1/test-file")
        )
    d_client.return_value.images.get.assert_not_called()
    assert "No image tag found" in res.stdout
    req = api.request_map["GET /api/acquisitions/test/files/test-file"]
    if version:
        assert req["params"] == {"version": str(version)}
    else:
        assert req["params"] == {}


def test_no_input_skips_downloading(cli_admin, api, tmp_path, mocker):
    mocker.patch("fw_cli.commands.job.pull.docker")
    api.add_response(
        "/api/gears/test-gear/",
        {
            "gear": {
                "name": "test-gear",
                "environment": {"PATH": "/my/favorite/path"},
            }
        },
    )
    api.add_response(
        "/api/jobs/test",
        {
            "id": "test",
            "gear_id": "test-gear",
            "gear_info": {"name": "test-gear", "version": "0.1.0"},
            "config": {"inputs": {}},
        },
    )
    res = cli_admin.run(f"job pull test {tmp_path}")
    assert res.exit_code == 0
    assert "Pulling job inputs" not in res.stdout


def test_image_present(cli_admin, api, tmp_path, mocker):
    d_client = mocker.patch("fw_cli.commands.job.pull.docker")
    get_gear = mocker.patch("fw_cli.commands.job.pull.get_gear")
    api.add_response(
        "/api/jobs/test",
        {
            "id": "test",
            "gear_id": "test-gear",
            "gear_info": {"name": "test-gear", "version": "0.1.0"},
            "config": {"inputs": {}},
        },
    )
    api.add_response(
        "/api/gears/test-gear/",
        {
            "gear": {
                "name": "test-gear",
                "environment": {"PATH": "/my/favorite/path"},
                "custom": {"gear-builder": {"image": "test:0.1.0"}},
            }
        },
    )
    res = cli_admin.run(f"job pull test {tmp_path}")
    assert res.exit_code == 0
    d_client.from_env.return_value.images.get.assert_called_once_with("test:0.1.0")
    get_gear.assert_not_called()


def test_image_not_present(cli_admin, api, tmp_path, mocker):
    get_gear = mocker.patch("fw_cli.commands.job.pull.get_gear")
    d_client = mocker.patch("fw_cli.commands.job.pull.docker.from_env")
    d_client.return_value.images.get.side_effect = docker.errors.ImageNotFound("test")
    api.add_response(
        "/api/jobs/test",
        {
            "id": "test",
            "gear_id": "test-gear",
            "gear_info": {"name": "test-gear", "version": "0.1.0"},
            "config": {"inputs": {}},
        },
    )
    api.add_response(
        "/api/gears/test-gear/",
        {
            "gear": {
                "name": "test-gear",
                "environment": {"PATH": "/my/favorite/path"},
                "custom": {"gear-builder": {"image": "test:0.1.0"}},
            }
        },
    )
    res = cli_admin.run(f"job pull test {tmp_path}")
    assert res.exit_code == 0
    get_gear.assert_called_once()
    assert "Pulling image test:0.1.0" in res.stdout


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
    req = api.request_map["GET /api/acquisitions/test/files/test-file"]
    assert req["params"] == {}
