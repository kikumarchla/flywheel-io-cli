import shutil
from unittest.mock import MagicMock

import docker
import pytest

from fw_cli.commands.gear.utils import render_docker_stream

from .conftest import assets


def mock_push_response():
    example_out = [
        {"status": "The push refers to repository [test/test]"},
        {"status": "Preparing", "progressDetail": {}, "id": "df11e617ad52"},
        {"status": "Preparing", "progressDetail": {}, "id": "696dc38bf982"},
        {"status": "Preparing", "progressDetail": {}, "id": "00bcea93703b"},
        {"status": "Preparing", "progressDetail": {}, "id": "688e187d6c79"},
        {"status": "Waiting", "progressDetail": {}, "id": "00bcea93703b"},
        {"status": "Waiting", "progressDetail": {}, "id": "688e187d6c79"},
        {
            "status": "Pushing",
            "progressDetail": {"current": 1024, "total": 82601},
            "id": "696dc38bf982",
        },
        {
            "status": "Pushing",
            "progressDetail": {"current": 100864, "total": 82601},
            "id": "696dc38bf982",
        },
        {
            "status": "Pushing",
            "progressDetail": {"current": 496128, "total": 47366212},
            "id": "df11e617ad52",
        },
        {
            "status": "Pushing",
            "progressDetail": {"current": 2462208, "total": 47366212},
            "id": "df11e617ad52",
        },
        {
            "status": "Pushing",
            "progressDetail": {"current": 5411328, "total": 47366212},
            "id": "df11e617ad52",
        },
        {
            "status": "Pushing",
            "progressDetail": {"current": 9842688, "total": 47366212},
            "id": "df11e617ad52",
        },
        {
            "status": "Pushing",
            "progressDetail": {"current": 14248960, "total": 47366212},
            "id": "df11e617ad52",
        },
        {
            "status": "Pushing",
            "progressDetail": {"current": 17680896, "total": 47366212},
            "id": "df11e617ad52",
        },
        {
            "status": "Pushing",
            "progressDetail": {"current": 20641280, "total": 47366212},
            "id": "df11e617ad52",
        },
        {
            "status": "Pushing",
            "progressDetail": {"current": 23577600, "total": 47366212},
            "id": "df11e617ad52",
        },
        {
            "status": "Pushing",
            "progressDetail": {"current": 26502144, "total": 47366212},
            "id": "df11e617ad52",
        },
        {
            "status": "Pushing",
            "progressDetail": {"current": 29438976, "total": 47366212},
            "id": "df11e617ad52",
        },
        {
            "status": "Pushing",
            "progressDetail": {"current": 32390656, "total": 47366212},
            "id": "df11e617ad52",
        },
        {"status": "Pushed", "progressDetail": {}, "id": "696dc38bf982"},
        {
            "status": "Pushing",
            "progressDetail": {"current": 34848256, "total": 47366212},
            "id": "df11e617ad52",
        },
        {
            "status": "Pushing",
            "progressDetail": {"current": 37799936, "total": 47366212},
            "id": "df11e617ad52",
        },
        {
            "status": "Pushing",
            "progressDetail": {"current": 40751616, "total": 47366212},
            "id": "df11e617ad52",
        },
        {
            "status": "Pushing",
            "progressDetail": {"current": 43670528, "total": 47366212},
            "id": "df11e617ad52",
        },
        {
            "status": "Pushing",
            "progressDetail": {"current": 45652992, "total": 47366212},
            "id": "df11e617ad52",
        },
        {
            "status": "Pushing",
            "progressDetail": {"current": 47407616, "total": 47366212},
            "id": "df11e617ad52",
        },
        {"status": "Layer already exists", "progressDetail": {}, "id": "00bcea93703b"},
        {"status": "Layer already exists", "progressDetail": {}, "id": "688e187d6c79"},
        {"status": "Pushed", "progressDetail": {}, "id": "df11e617ad52"},
        {
            "progressDetail": {},
            "aux": {
                "Tag": "1.1.1-release-1",
                "Digest": "sha256:1e7b3b2918d55b0a7b",
                "Size": 3689,
            },
        },
    ]
    for line in example_out:
        yield line


def empty_push():
    yield {}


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
def test_gear_upload(cli, api, setup_gear_upload, category, input_, monkeypatch):
    # For some reason debug is true if I don't monkeypatch the env
    monkeypatch.setenv("FW_CLI_DEBUG", "false")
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
    d_mock.return_value.login.assert_called_once_with(
        registry=f"http://{api.addr}/v2",
        username=cli.get_config()["profiles"][0]["id"],
        password=cli.get_config()["profiles"][0]["api_key"],
    )
    d_mock.return_value.images.push.assert_called_once_with(
        f"{api.addr}/dcm2niix", tag="1.2.0_1.0.20201102", stream=True, decode=True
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
    "code,msg", [(500, "Unhandled error"), (409, "Gear already exists")]
)
def test_gear_upload_prepare_add_fails(cli, api, setup_gear_upload, code, msg):
    tmp_path, *_ = setup_gear_upload
    api.add_response("/api/gears/prepare-add", status=code, method="POST")
    res = cli.run(f"gear upload {tmp_path}")
    assert res.exit_code == 1
    assert msg in res.stderr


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
    assert "Unhandled error pushing image" in res.stderr


def test_gear_upload_gear_save_fails(cli, api, setup_gear_upload):
    tmp_path, d_mock, _ = setup_gear_upload
    d_mock.return_value.images.push.return_value = mock_push_response()
    api.add_response("/api/gears/prepare-add", {"ticket": "test"}, method="POST")
    api.add_response("/api/gears/save", status=500, method="POST")
    res = cli.run(f"gear upload {tmp_path}")
    assert res.exit_code == 1
    assert "Unhandled error" in res.stderr
