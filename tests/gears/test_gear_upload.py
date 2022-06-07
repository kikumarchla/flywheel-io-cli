import shutil
from unittest.mock import MagicMock

import docker
import pytest

from fw_cli.commands.gear.utils import render_docker_stream

from .conftest import assets, mock_push_response

DOCKER_AUTH = {"username": "test", "password": "test"}


@pytest.fixture
def setup_gear_upload(tmp_path, mocker):
    shutil.copy(assets / "dcm2niix.json", tmp_path / "manifest.json")
    d_mock = mocker.patch.object(docker, "from_env")
    image = MagicMock()
    image.id = "test"
    image.reload.return_value = image
    d_mock.return_value.images.get.return_value = image
    return tmp_path, d_mock, image


@pytest.mark.skip(reason="Not a test, meant to be run to check what render looks like")
def test_render_docker_push():
    render_docker_stream(mock_push_response())


@pytest.mark.parametrize("category,input_", [(None, "utility"), ("analysis", None)])
def test_gear_upload(
    cli, api, setup_gear_upload, category, input_, monkeypatch, mocker
):
    # For some reason debug is true if I don't monkeypatch the env
    monkeypatch.setenv("FW_CLI_DEBUG", "false")
    docker_auth = mocker.patch("fw_cli.commands.gear.upload.get_docker_auth")
    docker_auth.return_value = DOCKER_AUTH
    tmp_path, d_mock, image = setup_gear_upload
    d_mock.return_value.images.push.return_value = mock_push_response()
    api.add_response("/api/gears/prepare-add", {"ticket": "test"}, method="POST")
    api.add_response("/api/gears/save", {"_id": "test-gear"}, method="POST")
    runscript = "gear upload " + (f"-c {category} " if category else "") + str(tmp_path)
    if input_:
        res = cli.run(runscript, input=input_)
    else:
        res = cli.run(runscript)
    assert res.exit_code == 0
    assert "Uploaded gear with id test-gear" in res.stdout
    image.tag.assert_called_once_with(f"{api.addr}/dcm2niix", tag="1.2.0_1.0.20201102")
    image.reload.assert_called_once()
    d_mock.return_value.images.push.assert_called_once_with(
        f"{api.addr}/dcm2niix",
        tag="1.2.0_1.0.20201102",
        stream=True,
        decode=True,
        auth_config=DOCKER_AUTH,
    )
    assert "sha256:1e7b3b2918d55b0a7b" not in res.stderr


def test_gear_upload_debug(cli, api, setup_gear_upload, caplog):
    caplog.set_level(0)
    tmp_path, d_mock, _ = setup_gear_upload
    d_mock.return_value.images.push.return_value = mock_push_response()
    api.add_response("/api/gears/prepare-add", {"ticket": "test"}, method="POST")
    api.add_response("/api/gears/save", {"_id": "test-gear"}, method="POST")
    res = cli.run(f"--debug gear upload {tmp_path}")
    assert res.exit_code == 0
    # Debug logging goes to stderr
    assert "sha256:1e7b3b2918d55b0a7b" in res.stderr


def test_gear_upload_invalid_category(cli, tmp_path, mocker):
    m_patch = mocker.patch("fw_cli.commands.gear.upload.validate_manifest")
    m_patch.return_value.get_value.return_value = "test"
    res = cli.run(f"gear upload {tmp_path}", input="test")
    assert res.exit_code == 1
    assert "Gear category test not allowed." in res.stderr


def test_gear_upload_cant_find_image(cli, tmp_path, mocker):
    shutil.copy(assets / "dcm2niix.json", tmp_path / "manifest.json")
    m_patch = mocker.patch("fw_cli.commands.gear.upload.validate_manifest")
    m_patch.return_value.get_value.return_value = "utility"
    m_patch.return_value.get_docker_image_name_tag.return_value = None
    res = cli.run(f"gear upload {tmp_path}")
    assert res.exit_code == 1
    assert "Could not find docker image in manifest" in res.stderr


@pytest.mark.parametrize(
    "code,msg,ret", [(500, "Unhandled error", 1), (409, "Gear already exists", 0)]
)
def test_gear_upload_prepare_add_fails(cli, api, setup_gear_upload, code, msg, ret):
    tmp_path, *_ = setup_gear_upload
    api.add_response("/api/gears/prepare-add", status=code, method="POST")
    res = cli.run(f"gear upload {tmp_path}")
    assert res.exit_code == ret
    assert msg in res.stderr or msg in res.stdout


def test_gear_upload_docker_push_digest_not_present(
    cli, api, setup_gear_upload, mocker
):
    tmp_path, *_ = setup_gear_upload
    render = mocker.patch("fw_cli.commands.gear.upload.render_docker_stream")
    render.return_value = None
    api.add_response("/api/gears/prepare-add", {"ticket": "test"}, method="POST")
    res = cli.run(f"gear upload {tmp_path}")
    assert res.exit_code == 1
    assert "Could not get Digest" in res.stderr


def test_gear_upload_docker_push_err(cli, api, setup_gear_upload):
    tmp_path, d_mock, _ = setup_gear_upload
    d_mock.return_value.images.push.side_effect = docker.errors.APIError("")
    api.add_response("/api/gears/prepare-add", {"ticket": "test"}, method="POST")
    res = cli.run(f"gear upload {tmp_path}")
    assert res.exit_code == 1
    assert "Unhandled" in res.stderr


def test_gear_upload_gear_save_fails(cli, api, setup_gear_upload):
    tmp_path, d_mock, _ = setup_gear_upload
    d_mock.return_value.images.push.return_value = mock_push_response()
    api.add_response("/api/gears/prepare-add", {"ticket": "test"}, method="POST")
    api.add_response("/api/gears/save", status=405, method="POST")
    res = cli.run(f"gear upload {tmp_path}")
    assert res.exit_code == 1
    assert "Unhandled" in res.stderr


@pytest.mark.parametrize(
    "resp,id_",
    [({"_id": "test"}, "test"), ({"gear": "test"}, "test"), ({}, "Not Found")],
)
def test_gear_upload_save_multiple_resp(cli, api, setup_gear_upload, resp, id_):
    tmp_path, d_mock, _ = setup_gear_upload
    d_mock.return_value.images.push.return_value = mock_push_response()
    api.add_response("/api/gears/prepare-add", {"ticket": "test"}, method="POST")
    api.add_response("/api/gears/save", resp, method="POST")
    res = cli.run(f"gear upload {tmp_path}")
    assert f"Uploaded gear with id {id_}" in res.stdout
