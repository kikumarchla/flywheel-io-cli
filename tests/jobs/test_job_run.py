import pytest
from fw_client import FWClient
from fw_utils import AttrDict

from fw_cli.commands.job.run import (
    build_destination,
    get_input_file,
    is_uid,
    resolve_destination,
    to_uid,
)
from fw_cli.exceptions import Error

EXAMPLE_GEAR = {
    "gear": {
        "name": "test_gear",
        "version": "1.0.0",
        "config": {
            "debug": {
                "default": False,
                "description": "Log debug messages",
                "type": "boolean",
            }
        },
        "inputs": {
            "file": {
                "base": "file",
                "description": "Input file",
                "type": "file",
                "optional": False,
            },
            "api-key": {
                "base": "api-key",
                "description": "API key",
                "type": "string",
            },
            "optional_file": {
                "base": "file",
                "description": "Optional input file",
                "type": "file",
                "optional": True,
            },
        },
        "custom": {"gear-builder": {"category": "analysis"}},
    }
}


@pytest.fixture
def fw_client(mocker):
    return mocker.MagicMock(spec=FWClient)


@pytest.fixture
def mock_state(mocker):
    state = mocker.MagicMock()
    state.fw = mocker.MagicMock(spec=FWClient)
    mocker.patch("fw_cli.commands.job.run.get_state", return_value=state)
    return state


@pytest.fixture
def mock_prompt(mocker):
    mock = mocker.patch("fw_cli.commands.job.run.prompt")
    mock.return_value = "input_file_123"
    return mock


@pytest.fixture
def mock_confirm(mocker):
    return mocker.patch("typer.confirm", return_value=True)


@pytest.fixture
def get_gear_id(mocker):
    m = mocker.patch("fw_cli.commands.job.run.get_gear_id")
    m.return_value = "gear_id"
    return m


@pytest.fixture
def get_gear_doc_by_id(mocker):
    m = mocker.patch("fw_cli.commands.job.run.get_gear_doc_by_id")
    m.return_value = EXAMPLE_GEAR
    return m


@pytest.fixture
def mock_manifest(mocker):
    mock = mocker.patch("fw_cli.commands.job.run.Manifest")
    manifest_instance = mock.return_value
    manifest_instance.inputs = EXAMPLE_GEAR["gear"]["inputs"]

    # Configure get_value mock to handle different keys
    manifest_instance.get_value.side_effect = lambda key: {
        "custom.gear-builder.category": "analysis",
        "name": "test_gear",
    }.get(key, None)

    manifest_instance.get.return_value = "test_gear"
    return manifest_instance


@pytest.fixture
def populate_config(mocker):
    from fw_gear.config import Config

    config = Config.default_config_from_manifest(EXAMPLE_GEAR["gear"])
    config.opts["debug"] = True
    m = mocker.patch("fw_cli.commands.job.run.populate_config", return_value=config)
    return m


@pytest.fixture
def mock_to_uid(mocker):
    m = mocker.patch("fw_cli.commands.job.run.to_uid")
    m.return_value = "file_id_123"
    return m


@pytest.fixture
def mock_get_input_file(mocker):
    m = mocker.patch("fw_cli.commands.job.run.get_input_file")
    m.return_value = {"_id": "file_id_123", "parent_ref": "parent_123"}
    return m


@pytest.fixture
def mock_get_container_by_id(mocker):
    m = mocker.patch("fw_cli.commands.job.run.get_container_by_id")
    m.side_effect = (
        lambda container_id, fw: {"_id": container_id, "container_type": "session"}
        if container_id
        else None
    )
    return m


@pytest.fixture
def mock_datetime(mocker):
    mock_dt = mocker.patch("fw_cli.commands.job.run.datetime")
    mock_dt.now.return_value.strftime.return_value = "01/01/2023 12:00:00"
    return mock_dt


def test_job_run_analysis_gear(
    mock_state,
    mock_prompt,
    get_gear_id,
    get_gear_doc_by_id,
    mock_manifest,
    populate_config,
    mock_to_uid,
    mock_get_input_file,
    mock_datetime,
    mock_get_container_by_id,
    cli,
):
    mock_state.fw.post.return_value = {"_id": "job_id_123"}

    mock_get_input_file.return_value = {
        "_id": "file_id_123",
        "parents": {"session": "session_id_123"},
    }

    result = cli.run("job run test_gear 1.0.0")

    assert result.exit_code == 0
    assert "Job run started with ID: job_id_123" in result.stdout

    mock_state.fw.post.assert_called_once()
    assert "/api/containers/" in mock_state.fw.post.call_args[0][0]
    assert "analyses" in mock_state.fw.post.call_args[0][0]

    assert mock_state.fw.post.call_args[1]["params"] == {"job": True}

    job_input = mock_state.fw.post.call_args[1]["json"]["job"]
    label = mock_state.fw.post.call_args[1]["json"]["label"]

    assert job_input["gear_id"] == "gear_id"
    assert job_input["config"]["debug"] is True
    assert "file" in job_input["inputs"]
    assert "test_gear 01/01/2023 12:00:00" in label

    assert mock_manifest.get_value.call_count >= 2
    mock_manifest.get_value.assert_any_call("custom.gear-builder.category")
    mock_manifest.get_value.assert_any_call("name")


def test_job_run_utility_gear(
    mock_state,
    mock_prompt,
    get_gear_id,
    get_gear_doc_by_id,
    mock_manifest,
    populate_config,
    mock_to_uid,
    mock_get_input_file,
    mock_get_container_by_id,
    cli,
):
    mock_state.fw.post.return_value = {"_id": "job_id_123"}

    get_value_calls = {
        "custom.gear-builder.category": "utility",
        "name": "utility_gear",
    }

    def get_value_side_effect(key):
        return get_value_calls.get(key)

    mock_manifest.get_value.side_effect = get_value_side_effect

    result = cli.run("job run test_gear 1.0.0")

    assert result.exit_code == 0
    assert "Job run started with ID: job_id_123" in result.stdout

    mock_state.fw.post.assert_called_once()
    assert "/api/jobs/add" in mock_state.fw.post.call_args[0][0]

    job_input = mock_state.fw.post.call_args[1]["json"]
    assert job_input["gear_id"] == "gear_id"
    assert job_input["config"]["debug"] is True
    assert "file" in job_input["inputs"]
    assert "destination" in job_input

    mock_manifest.get_value.assert_any_call("custom.gear-builder.category")


def test_job_run_with_destination(
    mock_state,
    mock_prompt,
    get_gear_id,
    get_gear_doc_by_id,
    mock_manifest,
    populate_config,
    mock_to_uid,
    mock_get_input_file,
    mock_get_container_by_id,
    cli,
):
    mock_state.fw.post.return_value = {"_id": "job_id_123"}

    result = cli.run("job run test_gear 1.0.0 -d destination_123")

    assert result.exit_code == 0
    assert "Job run started with ID: job_id_123" in result.stdout

    if "/api/jobs/add" in mock_state.fw.post.call_args[0][0]:
        job_input = mock_state.fw.post.call_args[1]["json"]
    else:
        job_input = mock_state.fw.post.call_args[1]["json"]["job"]

    assert job_input["gear_id"] == "gear_id"
    assert "file" in job_input["inputs"]


def test_job_run_with_modify_config(
    mock_state,
    mock_prompt,
    mock_confirm,
    get_gear_id,
    get_gear_doc_by_id,
    mock_manifest,
    populate_config,
    mock_to_uid,
    mock_get_input_file,
    mock_get_container_by_id,
    cli,
):
    mock_state.fw.post.return_value = {"_id": "job_id_123"}

    mock_get_input_file.return_value = {
        "_id": "file_id_123",
        "parents": {"session": "session_id_123"},
    }

    cli.run("job run test_gear 1.0.0 -m -y")

    populate_config.assert_called_once()

    mock_state.fw.post.assert_called_once()
    assert "job_id_123" in str(mock_state.fw.post.return_value)


def test_job_run_with_yes_flag(
    mock_state,
    mock_prompt,
    mock_confirm,
    get_gear_id,
    get_gear_doc_by_id,
    mock_manifest,
    populate_config,
    mock_to_uid,
    mock_get_input_file,
    mock_get_container_by_id,
    cli,
):
    mock_state.fw.post.return_value = {"_id": "job_id_123"}

    mock_get_input_file.return_value = {
        "_id": "file_id_123",
        "parents": {"session": "session_id_123"},
    }

    cli.run("job run test_gear 1.0.0 -y")

    mock_state.fw.post.assert_called_once()
    assert "job_id_123" in str(mock_state.fw.post.return_value)


def test_job_run_no_inputs_with_destination(
    mock_state,
    mock_prompt,
    get_gear_id,
    get_gear_doc_by_id,
    mock_manifest,
    populate_config,
    mock_to_uid,
    mock_get_input_file,
    mock_get_container_by_id,
    cli,
):
    mock_manifest.inputs = {}

    mock_prompt.side_effect = ["destination_container_id"]
    mock_state.fw.post.return_value = {"_id": "job_id_123"}

    result = cli.run("job run test_gear 1.0.0")

    assert result.exit_code == 0
    assert "Job run started with ID: job_id_123" in result.stdout

    prompt_calls = [args[0] for args, _ in mock_prompt.call_args_list if args]
    assert any("No inputs provided" in call for call in prompt_calls)

    mock_to_uid.assert_called_with("destination_container_id", mock_state.fw)


def test_job_run_with_api_key_input(
    mock_state,
    mock_prompt,
    get_gear_id,
    get_gear_doc_by_id,
    mock_manifest,
    populate_config,
    mock_to_uid,
    mock_get_input_file,
    mock_get_container_by_id,
    cli,
):
    mock_state.fw.post.return_value = {"_id": "job_id_123"}

    mock_get_input_file.return_value = {
        "_id": "file_id_123",
        "parents": {"session": "session_id_123"},
    }

    result = cli.run("job run test_gear 1.0.0")

    assert result.exit_code == 0
    assert "Job run started with ID: job_id_123" in result.stdout

    if "/api/jobs/add" in mock_state.fw.post.call_args[0][0]:
        job_inputs = mock_state.fw.post.call_args[1]["json"]["inputs"]
    else:
        job_inputs = mock_state.fw.post.call_args[1]["json"]["job"]["inputs"]

    assert "file" in job_inputs

    assert any(
        "file" in str(args) and "optional" not in str(args)
        for args, _ in mock_prompt.call_args_list
    )

    assert not any("api-key" in str(args) for args, _ in mock_prompt.call_args_list)


def test_job_run_with_all_options(
    mock_state,
    mock_prompt,
    mock_confirm,
    get_gear_id,
    get_gear_doc_by_id,
    mock_manifest,
    populate_config,
    mock_to_uid,
    mock_get_input_file,
    mock_datetime,
    mock_get_container_by_id,
    cli,
):
    mock_state.fw.post.return_value = {"_id": "job_id_123"}

    mock_get_input_file.return_value = {
        "_id": "file_id_123",
        "parents": {"session": "session_id_123"},
    }

    cli.run("job run test_gear 1.0.0 -m -d dest_123 -y")

    mock_state.fw.post.assert_called_once()
    assert "job_id_123" in str(mock_state.fw.post.return_value)

    if "/api/jobs/add" in mock_state.fw.post.call_args[0][0]:
        job_input = mock_state.fw.post.call_args[1]["json"]
    else:
        job_input = mock_state.fw.post.call_args[1]["json"]["job"]

    assert job_input["gear_id"] == "gear_id"


def test_get_input_file_success(fw_client):
    fw_client.get.return_value = AttrDict(
        {"_id": "file_id_123", "file_id": "file_id_123"}
    )

    result = get_input_file("file_id_123", fw_client)

    fw_client.get.assert_called_once_with("/api/files/file_id_123")
    assert result == {"_id": "file_id_123", "file_id": "file_id_123"}


def test_get_input_file_not_a_file(fw_client):
    fw_client.get.return_value = AttrDict({"_id": "not_a_file_id", "file_id": None})

    with pytest.raises(Error) as excinfo:
        get_input_file("not_a_file_id", fw_client)

    assert "not_a_file_id is not a file" in str(excinfo.value)


def test_get_input_file_empty_input(fw_client):
    result = get_input_file(None, fw_client)

    assert result is None
    fw_client.get.assert_not_called()


def test_is_uid_valid():
    assert is_uid("abcdef1234567890abcdef12") is True


def test_is_uid_invalid():
    assert is_uid("not_a_uid") is False
    assert is_uid("abcdef123") is False
    assert is_uid("ABCDEF1234567890ABCDEF12") is False


def test_to_uid_with_name(fw_client, mocker):
    mocker.patch("fw_cli.commands.job.run.is_uid", return_value=False)
    lookup_mock = mocker.patch("fw_cli.commands.job.run.lookup")
    lookup_mock.return_value = AttrDict(
        {"_id": "looked_up_id", "container_type": "session"}
    )

    result = to_uid("container_name", fw_client)

    assert result == "looked_up_id"
    lookup_mock.assert_called_once_with("container_name", fw_client)


def test_to_uid_with_file(fw_client, mocker):
    mocker.patch("fw_cli.commands.job.run.is_uid", return_value=False)
    lookup_mock = mocker.patch("fw_cli.commands.job.run.lookup")
    lookup_mock.return_value = AttrDict(
        {"_id": "container_id", "file_id": "file_id_123", "container_type": "file"}
    )

    result = to_uid("file_name", fw_client)

    assert result == "file_id_123"
    lookup_mock.assert_called_once_with("file_name", fw_client)


def test_to_uid_with_uid(fw_client, mocker):
    """Test to_uid when the input is already a UID."""
    mocker.patch("fw_cli.commands.job.run.is_uid", return_value=True)

    result = to_uid("abcdef1234567890abcdef12", fw_client)

    assert result == "abcdef1234567890abcdef12"
    fw_client.assert_not_called()


def test_to_uid_not_found(fw_client, mocker):
    mocker.patch("fw_cli.commands.job.run.is_uid", return_value=False)
    lookup_mock = mocker.patch("fw_cli.commands.job.run.lookup")
    lookup_mock.side_effect = Exception("Not found")

    with pytest.raises(Error) as excinfo:
        to_uid("nonexistent", fw_client)

    assert "Could not find container/file 'nonexistent'" in str(excinfo.value)


def test_to_uid_with_empty_input(fw_client, mocker):
    result = to_uid(None, fw_client)

    assert result is None
    fw_client.assert_not_called()


def test_resolve_destination_no_inputs(fw_client, mocker):
    # Create dedicated mocks for this test instead of using the fixtures
    # to avoid interference with their predefined behavior
    mock_prompt = mocker.patch("fw_cli.commands.job.run.prompt")
    mock_prompt.return_value = "destination_container_id"

    mock_to_uid = mocker.patch("fw_cli.commands.job.run.to_uid")
    mock_to_uid.return_value = "destination_id_123"

    mock_get_container = mocker.patch("fw_cli.commands.job.run.get_container_by_id")
    mock_get_container.return_value = {
        "_id": "destination_id_123",
        "container_type": "session",
    }

    result = resolve_destination(
        fw_client,
        None,  # No destination param
        {},  # Empty inputs
        None,  # No first input
        False,  # Not an analysis job
    )

    assert result == {"id": "destination_id_123", "type": "session"}
    mock_prompt.assert_called_once()
    assert "No inputs provided" in mock_prompt.call_args[0][0]
    mock_to_uid.assert_called_once_with("destination_container_id", fw_client)
    mock_get_container.assert_called_once_with("destination_id_123", fw_client)


def test_resolve_destination_analysis_no_session(fw_client, mocker):
    """Test resolve_destination for analysis job with no session ID in the input."""
    inputs = {"file": {"_id": "file_id_123", "parents": {}}}

    with pytest.raises(Error) as excinfo:
        resolve_destination(
            fw_client,
            None,  # No destination param
            inputs,  # Input without session
            "file",  # First input name
            True,  # Is an analysis job
        )

    assert "Could not determine session for input 'file'" in str(excinfo.value)


def test_build_destination():
    destination = {"_id": "dest_123", "container_type": "project"}
    result = build_destination(destination)

    assert result == {"id": "dest_123", "type": "project"}


def test_job_run_analysis_with_session_container(
    mock_state,
    mock_prompt,
    get_gear_id,
    get_gear_doc_by_id,
    mock_manifest,
    populate_config,
    mock_to_uid,
    mock_get_input_file,
    mock_datetime,
    mock_get_container_by_id,
    cli,
):
    mock_state.fw.post.return_value = {"_id": "job_id_123"}

    mock_get_input_file.return_value = {
        "_id": "file_id_123",
        "parents": {"session": "session_id_123"},
    }

    result = cli.run("job run test_gear 1.0.0")

    assert result.exit_code == 0
    assert "Job run started with ID: job_id_123" in result.stdout

    mock_state.fw.post.assert_called_once()
    assert "/api/containers/" in mock_state.fw.post.call_args[0][0]

    assert mock_state.fw.post.call_args[1]["params"] == {"job": True}

    label = mock_state.fw.post.call_args[1]["json"]["label"]
    assert "test_gear 01/01/2023 12:00:00" in label

    mock_manifest.get_value.assert_any_call("custom.gear-builder.category")
    mock_manifest.get_value.assert_any_call("name")


def test_job_run_no_destination_found(
    mock_state,
    mock_prompt,
    get_gear_id,
    get_gear_doc_by_id,
    mock_manifest,
    populate_config,
    mock_to_uid,
    mock_get_input_file,
    mock_get_container_by_id,
    cli,
):
    mock_state.fw.post.return_value = {"_id": "job_id_123"}

    mock_get_input_file.return_value = {"_id": "file_id_123", "parents": {}}

    mock_get_container_by_id.side_effect = lambda container_id, fw: None

    get_value_calls = {
        "custom.gear-builder.category": "utility",
        "name": "utility_gear",
    }

    def get_value_side_effect(key):
        return get_value_calls.get(key)

    mock_manifest.get_value.side_effect = get_value_side_effect

    result = cli.run("job run test_gear 1.0.0")

    assert result.exit_code == 1

    mock_state.fw.post.assert_not_called()

    mock_manifest.get_value.assert_any_call("custom.gear-builder.category")
