from http import HTTPStatus
from unittest.mock import MagicMock

import pytest
from fw_gear.config import Config
from fw_gear.manifest import Manifest

from fw_cli.exceptions import Error
from fw_cli.job.utils import get_gear_id, lookup, populate_config


@pytest.fixture
def manifest():
    return Manifest(
        {
            "name": "gear_name",
            "version": "1.0.0",
            "config": {
                "debug": {
                    "default": False,
                    "description": "Log debug messages",
                    "type": "boolean",
                },
                "required_opt": {
                    "description": "Required option",
                    "optional": False,
                },
                "optional_opt": {
                    "description": "Optional option",
                    "optional": True,
                    "default": "default_value",
                },
            },
            "inputs": {},
        }
    )


@pytest.fixture
def mock_config():
    config = MagicMock(spec=Config)
    config.opts = {
        "debug": False,
        "optional_opt": "default_value",
        "required_opt": None,
    }
    return config


@pytest.fixture
def mock_default_config(mocker, mock_config):
    mock = mocker.patch("fw_cli.job.utils.Config.default_config_from_manifest")
    mock.return_value = mock_config
    return mock


@pytest.fixture
def mock_prompt(mocker):
    return mocker.patch("fw_cli.job.utils.Prompt.ask")


@pytest.fixture
def mock_confirm(mocker):
    return mocker.patch("fw_cli.job.utils.Confirm.ask")


@pytest.fixture
def mock_fw_client():
    return MagicMock()


@pytest.fixture
def mock_get_gears_by_name_or_label(mocker):
    return mocker.patch("fw_cli.job.utils.get_gears_by_name_or_label")


@pytest.fixture
def mock_split_path(mocker):
    return mocker.patch("fw_cli.job.utils.split_path")


def test_populate_config_default(
    mock_default_config, mock_prompt, manifest, mock_config
):
    mock_prompt.return_value = "user_value"

    result = populate_config(manifest, modify=False, yes=False)

    assert mock_prompt.call_count == 1
    mock_prompt.assert_called_with("Value for required option 'required_opt'")

    assert mock_config.opts["debug"] is False
    assert mock_config.opts["required_opt"] == "user_value"
    assert mock_config.opts["optional_opt"] == "default_value"

    assert result == mock_config


def test_populate_config_modify_confirmed(
    mock_default_config, mock_confirm, mock_prompt, manifest, mock_config
):
    mock_confirm.return_value = True
    mock_prompt.side_effect = ["debug_value", "req_value", "opt_value"]

    result = populate_config(manifest, modify=True, yes=False)

    mock_confirm.assert_called_once_with("Modify gear configuration?", default=True)

    assert mock_prompt.call_count == 3
    # Rich's Prompt.ask converts default values to strings, None becomes ""
    mock_prompt.assert_any_call("New value for 'debug'", default="False")
    mock_prompt.assert_any_call("New value for 'required_opt'", default="")
    mock_prompt.assert_any_call("New value for 'optional_opt'", default="default_value")

    assert mock_config.opts["debug"] == "debug_value"
    assert mock_config.opts["required_opt"] == "req_value"
    assert mock_config.opts["optional_opt"] == "opt_value"

    assert result == mock_config


def test_populate_config_modify_declined(
    mock_default_config, mock_confirm, mock_prompt, manifest, mock_config
):
    mock_config.opts["required_opt"] = "existing_value"

    mock_confirm.return_value = False

    result = populate_config(manifest, modify=True, yes=False)

    mock_confirm.assert_called_once_with("Modify gear configuration?", default=True)

    assert mock_prompt.call_count == 0

    assert mock_config.opts["debug"] is False
    assert mock_config.opts["required_opt"] == "existing_value"
    assert mock_config.opts["optional_opt"] == "default_value"

    assert result == mock_config


def test_populate_config_modify_with_yes(
    mock_default_config, mock_confirm, mock_prompt, manifest, mock_config
):
    mock_prompt.side_effect = ["debug_value", "req_value", "opt_value"]

    result = populate_config(manifest, modify=True, yes=True)

    mock_confirm.assert_not_called()

    assert mock_prompt.call_count == 3

    assert mock_config.opts["debug"] == "debug_value"
    assert mock_config.opts["required_opt"] == "req_value"
    assert mock_config.opts["optional_opt"] == "opt_value"

    assert result == mock_config


def test_populate_config_with_missing_required(
    mock_default_config, mock_confirm, mock_prompt, manifest, mock_config
):
    mock_prompt.return_value = "required_value"

    result = populate_config(manifest, modify=False, yes=False)

    assert mock_prompt.call_count == 1
    mock_prompt.assert_called_with("Value for required option 'required_opt'")

    assert mock_config.opts["debug"] is False
    assert mock_config.opts["required_opt"] == "required_value"
    assert mock_config.opts["optional_opt"] == "default_value"

    assert result == mock_config


def test_get_gear_id_success(mock_fw_client, mock_get_gears_by_name_or_label):
    gear_name = "test_gear"
    gear_version = "1.0.0"
    mock_gear = {"id": "gear123"}
    mock_get_gears_by_name_or_label.return_value = [mock_gear]

    result = get_gear_id(gear_name, gear_version, mock_fw_client)

    mock_get_gears_by_name_or_label.assert_called_once_with(
        gear_name, "gear.version=1.0.0", mock_fw_client
    )
    assert result == "gear123"


def test_get_gear_id_not_found(mock_fw_client, mock_get_gears_by_name_or_label):
    gear_name = "non_existent_gear"
    gear_version = "1.0.0"
    mock_get_gears_by_name_or_label.return_value = []

    with pytest.raises(Error, match=f"Gear {gear_name}:{gear_version} not found."):
        get_gear_id(gear_name, gear_version, mock_fw_client)

    mock_get_gears_by_name_or_label.assert_called_once_with(
        gear_name, "gear.version=1.0.0", mock_fw_client
    )


def test_get_gear_id_multiple_found(mock_fw_client, mock_get_gears_by_name_or_label):
    gear_name = "ambiguous_gear"
    gear_version = "1.0.0"
    mock_get_gears_by_name_or_label.return_value = [{"id": "gear1"}, {"id": "gear2"}]

    with pytest.raises(Error, match=f"Gear {gear_name}:{gear_version} not found."):
        get_gear_id(gear_name, gear_version, mock_fw_client)

    mock_get_gears_by_name_or_label.assert_called_once_with(
        gear_name, "gear.version=1.0.0", mock_fw_client
    )


def test_lookup_with_string_path(mock_fw_client, mock_split_path):
    path = "project/subject/session"
    split_result = ["project", "subject", "session"]
    mock_split_path.return_value = split_result
    mock_fw_client.post.return_value = {"_id": "container123"}

    result = lookup(path, mock_fw_client)

    mock_split_path.assert_called_once_with(path)
    mock_fw_client.post.assert_called_once_with(
        "/api/lookup", json={"path": split_result}
    )
    assert result == {"_id": "container123"}


def test_lookup_with_list_path(mock_fw_client, mock_split_path):
    path_list = ["project", "subject", "session"]
    mock_fw_client.post.return_value = {"_id": "container123"}

    result = lookup(path_list, mock_fw_client)

    mock_split_path.assert_not_called()
    mock_fw_client.post.assert_called_once_with("/api/lookup", json={"path": path_list})
    assert result == {"_id": "container123"}


def test_lookup_with_client_error(mock_fw_client, mock_split_path, mocker):
    path = "project/subject/session"
    split_result = ["project", "subject", "session"]
    mock_split_path.return_value = split_result

    class MockClientError(Exception):
        status_code = HTTPStatus.NOT_FOUND

    mock_exception = MockClientError()
    mock_fw_client.post.side_effect = mock_exception

    mocker.patch("fw_cli.job.utils.ClientError", MockClientError)

    result = lookup(path, mock_fw_client)

    assert result is None
    mock_split_path.assert_called_once_with(path)
    mock_fw_client.post.assert_called_once_with(
        "/api/lookup", json={"path": split_result}
    )


def test_lookup_with_other_client_error(mock_fw_client, mock_split_path, mocker):
    path = "project/subject/session"
    split_result = ["project", "subject", "session"]
    mock_split_path.return_value = split_result

    class MockClientError(Exception):
        status_code = HTTPStatus.INTERNAL_SERVER_ERROR

    mock_fw_client.post.side_effect = MockClientError()

    with pytest.raises(Exception):
        lookup(path, mock_fw_client)

    mock_split_path.assert_called_once_with(path)
    mock_fw_client.post.assert_called_once_with(
        "/api/lookup", json={"path": split_result}
    )
