import json

import pytest
from fw_client import FWClient

from fw_cli.commands.job.batch_run import SimpleNode, get_target_list
from fw_cli.commands.utils import Node
from fw_cli.exceptions import Error

EXAMPLE_GEAR = {
    "gear": {
        "name": "gear_name",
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
            "file2": {
                "base": "file",
                "description": "Input file",
                "type": "file",
                "optional": True,
            },
        },
    }
}


@pytest.fixture
def fw_client(mocker):
    return mocker.MagicMock(spec=FWClient)


@pytest.fixture
def lookup(mocker):
    m = mocker.patch("fw_cli.commands.job.batch_run.lookup")
    m.return_value = Node(
        {"_id": "12345", "node_type": "session", "label": "test_session"}
    )


@pytest.fixture
def get_container_by_id(mocker):
    m = mocker.patch("fw_cli.commands.job.batch_run.get_container_by_id")
    m.return_value = {"_id": "container_id", "container_type": "session"}


@pytest.fixture
def get_gears_by_name_or_label(mocker):
    m = mocker.patch("fw_cli.commands.job.batch_run.get_gears_by_name_or_label")
    m.return_value = [{"id": "gear_id"}]


@pytest.fixture
def get_gear_doc_by_id(mocker):
    m = mocker.patch("fw_cli.commands.job.batch_run.get_gear_doc_by_id")
    m.return_value = EXAMPLE_GEAR


@pytest.fixture
def create_batch(api):
    api.add_response(
        url="/api/batch",
        body={"_id": "7890", "ambiguous": [{"_id": 1}], "matched": [{"_id": 2}]},
        status=200,
        method="POST",
    )


@pytest.fixture
def run_batch(api):
    api.add_response(
        url="/api/batch/7890/run", body={"_id": "7890"}, status=200, method="POST"
    )


@pytest.fixture
def get_acqs(api):
    api.add_response(
        url="/api/acquisitions", body=[{"_id": "acq_id"}], status=200, method="GET"
    )


@pytest.fixture
def mocks(
    lookup,
    get_gears_by_name_or_label,
    get_gear_doc_by_id,
    create_batch,
    run_batch,
    get_acqs,
    get_container_by_id,
):
    pass


def test_batch_run(mocks, cli):
    result = cli.run(
        "job batch_run gear_name 1.0.0 fw://path/to/container containerid123"
    )
    assert result.exit_code == 0
    assert "Jobs to be queued: 1" in result.stdout
    assert "Containers skipped due to ambiguous file inputs: 1" in result.stdout
    assert "Batch run started with ID: 7890" in result.stdout


def test_no_target_acquisitions(mocks, cli, mocker):
    mocker.patch("fw_cli.commands.job.batch_run.get_target_list", return_value=[])
    result = cli.run("job batch_run gear_name 1.0.0 fw://path/to/nothing")
    assert result.exit_code != 0
    assert "No target acquisitions found" in result.stderr


def test_invalid_path(mocks, cli, mocker):
    m = mocker.patch("fw_cli.commands.job.batch_run.get_container_by_id")
    m.return_value = {}
    result = cli.run("job batch_run gear_name 1.0.0 fakecontainerid123")
    assert result.exit_code != 0
    assert "Invalid container" in result.stderr


def test_gear_not_found(mocks, cli, mocker):
    mocker.patch(
        "fw_cli.commands.job.batch_run.get_gears_by_name_or_label", return_value=[]
    )
    result = cli.run("job batch_run gear_name 1.0.0 fw://path/to/container")
    assert result.exit_code != 0
    assert "Gear gear_name:1.0.0 not found." in result.stderr


def test_modify_gear_config(mocks, api, cli, mocker):
    mock_prompt = mocker.patch(
        "fw_cli.commands.job.batch_run.prompt", return_value=True
    )
    local_gear = EXAMPLE_GEAR.copy()
    local_gear["gear"] = local_gear["gear"].copy()
    local_gear["gear"]["config"] = local_gear["gear"]["config"].copy()
    local_gear["gear"]["config"].update({"opt2": {"optional": False}})
    mocker.patch(
        "fw_cli.commands.job.batch_run.get_gear_doc_by_id", return_value=local_gear
    )

    result = cli.run("job batch_run gear_name 1.0.0 fw://path/to/container -m")
    assert result.exit_code == 0
    assert "Batch run started with ID: 7890" in result.stdout
    assert mock_prompt.called
    assert mock_prompt.call_args_list[0][0][0] == "New value for 'debug'"
    assert mock_prompt.call_args_list[1][0][0] == "New value for 'opt2'"
    assert '"debug": true' in json.dumps(api.requests)
    assert '"debug": false' not in json.dumps(api.requests)


def test_abandon_batch_run(mocks, cli, mocker):
    mocker.patch("fw_cli.commands.job.batch_run.confirm", return_value=False)
    result = cli.run("job batch_run gear_name 1.0.0 fw://path/to/container")
    assert result.exit_code != 0
    assert "Abandoned batch run. Exiting." in result.stderr


def test_error_handling(mocks, cli, mocker):
    mocker.patch(
        "fw_cli.commands.job.batch_run.get_target_list", side_effect=Error("Test error")
    )
    result = cli.run("job batch_run gear_name 1.0.0 fw://path/to/container -y")
    assert result.exit_code != 0
    assert "Test error" in result.stderr


def test_no_modify_gear_config(mocks, api, cli, mocker):
    mock_prompt = mocker.patch(
        "fw_cli.commands.job.batch_run.prompt", return_value=True
    )
    mocker.patch("fw_cli.commands.job.batch_run.confirm", return_value=False)
    local_gear = EXAMPLE_GEAR.copy()
    local_gear["gear"] = local_gear["gear"].copy()
    local_gear["gear"]["config"] = local_gear["gear"]["config"].copy()
    local_gear["gear"]["config"].update({"opt2": {"optional": False}})

    mocker.patch(
        "fw_cli.commands.job.batch_run.get_gear_doc_by_id", return_value=local_gear
    )

    result = cli.run("job batch_run gear_name 1.0.0 fw://path/to/container")
    assert result.exit_code != 0
    assert mock_prompt.assert_called_once()
    assert '"debug": true' not in json.dumps(api.requests)
    assert '"debug": false' in json.dumps(api.requests)
    assert '"opt2": true' in json.dumps(api.requests)


def test_missing_argument(cli):
    result = cli.run("job batch_run gear_name 1.0.0 -y")
    assert "Missing argument 'CONTAINERS...'" in result.stderr
    assert result.exit_code != 0


def test_decline_run_batch_job(mocks, cli, mocker):
    mocker.patch("fw_cli.commands.job.batch_run.confirm", return_value=False)
    result = cli.run("job batch_run gear_name 1.0.0 /path/to/container")
    assert result.exit_code != 0
    assert "Abandoned batch run. Exiting." in result.stderr


def test_multiple_gears_found(mocks, cli, mocker):
    mocker.patch(
        "fw_cli.commands.job.batch_run.get_gears_by_name_or_label",
        return_value=[{"id": "gear_id1"}, {"id": "gear_id2"}],
    )
    result = cli.run("job batch_run gear_name 1.0.0 fw://path/to/container")
    assert result.exit_code != 0
    assert "Gear gear_name:1.0.0 not found." in result.stderr


def test_fake_optional_input_policy(mocks, cli):
    result = cli.run("job batch_run gear_name 1.0.0 fw://path/to/container -o fake")
    assert result.exit_code != 0
    assert "'fake' is not one of 'ignored', 'flexible', 'required'" in result.stderr


def test_default_optional_input_policy(mocks, api, cli):
    result = cli.run("job batch_run gear_name 1.0.0 fw://path/to/container")
    assert result.exit_code == 0
    assert "Jobs to be queued: 1" in result.stdout
    assert "Containers skipped due to ambiguous file inputs: 1" in result.stdout
    assert "Batch run started with ID: 7890" in result.stdout
    assert '"optional_input_policy": "ignored"' in json.dumps(api.requests)


def test_nondefault_optional_input_policy(mocks, api, cli):
    result = cli.run("job batch_run gear_name 1.0.0 fw://path/to/container -o flexible")
    assert result.exit_code == 0
    assert "Jobs to be queued: 1" in result.stdout
    assert "Containers skipped due to ambiguous file inputs: 1" in result.stdout
    assert "Batch run started with ID: 7890" in result.stdout
    assert '"optional_input_policy": "flexible"' in json.dumps(api.requests)


def test_no_input_files(mocks, api, cli):
    result = cli.run("job batch_run gear_name 1.0.0 fw://path/to/container")
    assert result.exit_code == 0
    assert "Jobs to be queued: 1" in result.stdout
    assert "Containers skipped due to ambiguous file inputs: 1" in result.stdout
    assert "Batch run started with ID: 7890" in result.stdout


def test_get_target_list_no_input(fw_client):
    fw_client.get.return_value = [{"_id": "12345", "container_type": "session"}]
    node = SimpleNode({"_id": "12345", "container_type": "subject"})
    assert get_target_list(node, fw_client, False) == [
        {"id": "12345", "type": "session"}
    ]


def test_get_target_list_with_input(fw_client):
    fw_client.get.return_value = [{"_id": "12345", "container_type": "acquisition"}]
    node = SimpleNode({"_id": "12345", "container_type": "subject"})
    assert get_target_list(node, fw_client, True) == [
        {"id": "12345", "type": "acquisition"}
    ]


def test_get_target_list_no_input_acq_container(fw_client):
    node = SimpleNode({"_id": "12345", "container_type": "acquisition"})
    with pytest.raises(Error) as e:
        get_target_list(node, fw_client, False)
    assert "Cannot batch run on an acquisition without a gear input" in str(e.value)


def test_get_target_list_no_input_ses_container(fw_client):
    fw_client.get.return_value = [{"_id": "12345", "container_type": "session"}]
    node = SimpleNode({"_id": "12345", "container_type": "session"})
    assert get_target_list(node, fw_client, False) == [
        {"id": "12345", "type": "session"}
    ]
    assert not fw_client.get.called


def test_get_target_list_with_input_acq_container(fw_client):
    fw_client.get.return_value = [{"_id": "12345", "container_type": "acquisition"}]
    node = SimpleNode({"_id": "12345", "container_type": "acquisition"})
    assert get_target_list(node, fw_client, True) == [
        {"id": "12345", "type": "acquisition"}
    ]
    assert not fw_client.get.called


def test_get_gear_doc_by_id(mocker, get_gears_by_name_or_label, lookup, api, cli):
    mocker.patch("fw_cli.commands.job.batch_run.get_target_list", return_value=[])
    api.add_response(
        url="/api/gears/gear_id", body=EXAMPLE_GEAR, status=200, method="GET"
    )
    result = cli.run("job batch_run gear_name 1.0.0 fw://path/to/nothing")
    assert "No target acquisitions found" in result.stderr
    assert "GET /api/gears/gear_id" in api.request_log


@pytest.mark.parametrize("input_val", ["name", "label"])
def test_get_gears_by_name_or_label(mocker, api, cli, input_val):
    mocker.patch("fw_cli.commands.job.batch_run.get_target_list", return_value=[])
    gear = {"name": "g_name", "version": "g_version", "label": "g_label"}

    responses = {
        "name": [[{"id": "name", "gear": gear}], []],
        "label": [[], [{"id": "label", "gear": gear}]],
    }

    counter = 0

    def proper_response(*args, **kwargs):
        nonlocal counter
        result = responses[input_val][counter]
        counter += 1
        return result

    mocker.patch(
        "fw_cli.commands.gear.utils.get_gears_by_filter", side_effect=proper_response
    )

    api.add_response(
        url="/api/gears/gear_id",
        body={
            "_id": input_val,
            "disabled": False,
            "gear": gear,
        },
        status=200,
        method="GET",
    )
    cli.run(f"job batch_run g_{input_val} 1.0.0 fw://path/to/nothing")
    assert input_val in api.requests[0]["name"]
