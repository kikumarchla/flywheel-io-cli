from unittest.mock import MagicMock

import pytest
from fw_gear.config import Config
from fw_gear.manifest import Manifest

from fw_cli.commands.job.utils import populate_config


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
    mock = mocker.patch("fw_cli.commands.job.utils.Config.default_config_from_manifest")
    mock.return_value = mock_config
    return mock


@pytest.fixture
def mock_prompt(mocker):
    return mocker.patch("fw_cli.commands.job.utils.prompt")


@pytest.fixture
def mock_confirm(mocker):
    return mocker.patch("fw_cli.commands.job.utils.confirm")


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
    mock_prompt.assert_any_call("New value for 'debug'", default=False)
    mock_prompt.assert_any_call("New value for 'required_opt'", default=None)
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
