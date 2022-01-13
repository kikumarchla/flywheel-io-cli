import json

import docker
import pytest


def test_download(cli, api, tmp_path, gear_response, mocker):
    mocker.patch.object(docker, "from_env")
    api.add_response("/api/gears", gear_response([("test", False)]))
    api.add_response("/api/gears/test", gear_response([("test", False)])[0])
    res = cli.run(f"gear download test -d {tmp_path}", input="0\n")
    assert (tmp_path / "test-gear_0.1.0").is_dir()
    assert (tmp_path / "test-gear_0.1.0/manifest.json").is_file()
    assert res.exit_code == 0


def test_download_cant_get_gears(cli, api, tmp_path):
    api.add_response("/api/gears", status=403)
    res = cli.run(f"gear download test -d {tmp_path}")
    assert res.exit_code == 1
    assert "Could not get list of gears" in res.stderr


def test_download_no_gears_found(api, cli, tmp_path):
    api.add_response("/api/gears", [])
    res = cli.run(f"gear download test -d {tmp_path}")
    assert res.exit_code == 0
    assert "No gears found" in res.stdout


def test_download_no_input(api, cli, tmp_path, gear_response):
    gears = gear_response([("test", False), ("test", False)])
    gears[1]["gear"]["version"] = "0.2.0"
    api.add_response("/api/gears", gears)
    res = cli.run(f"gear download test -d {tmp_path}", input="\n")
    assert res.exit_code == 0
    assert "Nothing to do" in res.stdout


@pytest.mark.parametrize("to_handle", ["a,b", "1,2"])
def test_download_parse_error(cli, api, to_handle, gear_response):
    gears = gear_response([("test", False), ("test", False)])
    gears[1]["gear"]["version"] = "0.2.0"
    api.add_response("/api/gears", gears)
    res = cli.run("gear download test-gear", input=to_handle)
    assert res.exit_code == 1
    assert "Could not parse" in res.stderr


def test_gear_download_cant_get_gear_by_id(cli, api, gear_response):
    api.add_response("/api/gears", gear_response([("test", True)]))
    api.add_response("/api/gears/test", status=404)
    res = cli.run("gear download test-gear", input="0\n")
    assert res.exit_code == 1


def test_gear_download_cant_download_image(cli, api, gear_response, mocker):
    d_patch = mocker.patch.object(docker, "from_env")
    d_patch.return_value.api.pull.side_effect = docker.errors.APIError("test")
    api.add_response("/api/gears", gear_response([("test", True)]))
    api.add_response("/api/gears/test", gear_response([("test", True)]))
    res = cli.run("gear download test-gear", input="0\n")
    assert res.exit_code == 1


def test_gear_download_full(
    cli, api, gear_response, mocker, tmp_path, mock_push_response, monkeypatch
):
    monkeypatch.setenv("FW_CLI_DEBUG", "false")
    d_patch = mocker.patch.object(docker, "from_env")
    d_patch.return_value.api.pull.return_value = mock_push_response()
    api.add_response("/api/gears", gear_response([("test", False)]))
    gear = gear_response([("test", False)])[0]
    # Add invalid capabilities in response
    gear["gear"]["capabilities"] = None
    api.add_response("/api/gears/test", gear)
    res = cli.run(f"gear download test-gear -d {tmp_path}")
    assert res.exit_code == 0
    manifest = tmp_path / "test-gear_0.1.0/manifest.json"
    assert manifest.is_file()
    gear_image = f"{api.url.split('http://')[1]}/test-gear:0.1.0"
    with open(manifest, "r", encoding="utf-8") as fp:
        manifest_raw = json.load(fp)
        assert manifest_raw["custom"]["gear-builder"]["image"] == gear_image
        # Verify it is fixed locally
        assert manifest_raw["capabilities"] == []


def test_gear_download_full_debug(
    cli,
    api,
    gear_response,
    mocker,
    tmp_path,
    mock_push_response,
):
    d_patch = mocker.patch.object(docker, "from_env")
    d_patch.return_value.api.pull.return_value = mock_push_response()
    api.add_response("/api/gears", gear_response([("test", False)]))
    gear = gear_response([("test", False)])[0]
    # Add invalid capabilities in response
    gear["gear"]["capabilities"] = None
    api.add_response("/api/gears/test", gear)
    res = cli.run(f"--debug gear download test-gear -d {tmp_path}")
    assert res.exit_code == 0
    assert "sha256:1e7b3b2918d55b0a7b" in res.stderr
