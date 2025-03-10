import pytest

from fw_cli.commands.utils import Node
from fw_cli.exceptions import Error


@pytest.fixture
def lookup(mocker):
    m = mocker.patch("fw_cli.commands.job.batch_run.lookup")
    m.return_value = Node(
        {"_id": "12345", "node_type": "session", "label": "test_session"}
    )


@pytest.fixture
def get_gears_by_filter(mocker):
    m = mocker.patch("fw_cli.commands.job.batch_run.get_gears_by_filter")
    m.return_value = [{"id": "gear_id"}]


@pytest.fixture
def get_gear_doc_by_id(mocker):
    m = mocker.patch("fw_cli.commands.job.batch_run.get_gear_doc_by_id")
    m.return_value = {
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
        }
    }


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
    lookup, get_gears_by_filter, get_gear_doc_by_id, create_batch, run_batch, get_acqs
):
    pass


def test_batch_run(mocks, cli, mocker):
    result = cli.run("job batch_run -n gear_name -v 1.0.0 --path /path/to/container")
    mocker.patch("fw_cli.commands.job.batch_run.confirm", return_value=True)
    assert result.exit_code == 0
    assert "Jobs to be queued: 1" in result.stdout
    assert "Containers skipped due to ambiguous file inputs: 1" in result.stdout
    assert "Batch run started with ID 7890" in result.stdout


def test_no_target_acquisitions(mocks, cli, mocker):
    mocker.patch("fw_cli.commands.job.batch_run.get_target_list", return_value=[])
    result = cli.run("job batch_run -n gear_name -v 1.0.0 --path /path/to/container -y")
    assert result.exit_code != 0
    assert "No target acquisitions found" in result.stderr


def test_gear_not_found(mocks, cli, mocker):
    mocker.patch("fw_cli.commands.job.batch_run.get_gears_by_filter", return_value=[])
    result = cli.run("job batch_run -n gear_name -v 1.0.0 --path /path/to/container -y")
    assert result.exit_code != 0
    assert "Gear gear_name:1.0.0 not found." in result.stderr


def test_modify_gear_config(mocks, cli, mocker):
    mocker.patch("fw_cli.commands.job.batch_run.confirm", side_effect=[True, True])
    mock_prompt = mocker.patch(
        "fw_cli.commands.job.batch_run.prompt", return_value=True
    )
    result = cli.run("job batch_run -n gear_name -v 1.0.0 --path /path/to/container -m")
    assert result.exit_code == 0
    assert "Batch run started with ID 7890" in result.stdout
    assert mock_prompt.called
    assert mock_prompt.call_args_list[0][0][0] == "New value for 'debug'"


def test_abandon_batch_run(mocks, cli, mocker):
    mocker.patch("fw_cli.commands.job.batch_run.confirm", return_value=False)
    result = cli.run("job batch_run -n gear_name -v 1.0.0 --path /path/to/container")
    assert result.exit_code != 0
    assert "Abandoned batch run. Exiting." in result.stderr


def test_error_handling(mocks, cli, mocker):
    mocker.patch(
        "fw_cli.commands.job.batch_run.get_target_list", side_effect=Error("Test error")
    )
    result = cli.run("job batch_run -n gear_name -v 1.0.0 --path /path/to/container -y")
    assert result.exit_code != 0
    assert "Test error" in result.stderr


def test_no_modify_gear_config(mocks, cli, mocker):
    mocker.patch("fw_cli.commands.job.batch_run.confirm", return_value=False)
    result = cli.run(
        "job batch_run -n gear_name -v 1.0.0 --path /path/to/container -m -y"
    )
    assert result.exit_code == 0
    assert "Batch run started with ID 7890" in result.stdout


def test_both_container_path_and_id_provided(cli):
    result = cli.run(
        "job batch_run -n gear_name -v 1.0.0 -p /path/to/container -c container_id -y"
    )
    assert result.exit_code != 0
    assert "Provide either a container path or id, not both." in result.stderr


def test_neither_container_path_nor_id_provided(cli):
    result = cli.run("job batch_run -n gear_name -v 1.0.0 -y")
    assert result.exit_code != 0
    assert "Provide either a container path or id" in result.stderr


def test_decline_modify_gear_config(mocks, cli, mocker):
    mocker.patch("fw_cli.commands.job.batch_run.confirm", return_value=False)
    result = cli.run(
        "job batch_run -n gear_name -v 1.0.0 --path /path/to/container -m -y"
    )
    assert result.exit_code == 0
    assert "Batch run started with ID 7890" in result.stdout


def test_decline_run_batch_job(mocks, cli, mocker):
    mocker.patch("fw_cli.commands.job.batch_run.confirm", return_value=False)
    result = cli.run("job batch_run -n gear_name -v 1.0.0 --path /path/to/container")
    assert result.exit_code != 0
    assert "Abandoned batch run. Exiting." in result.stderr


def test_empty_target_list(mocks, cli, mocker):
    mocker.patch("fw_cli.commands.job.batch_run.get_target_list", return_value=[])
    result = cli.run("job batch_run -n gear_name -v 1.0.0 --path /path/to/container -y")
    assert result.exit_code != 0
    assert "No target acquisitions found" in result.stderr


def test_multiple_gears_found(mocks, cli, mocker):
    mocker.patch(
        "fw_cli.commands.job.batch_run.get_gears_by_filter",
        return_value=[{"id": "gear_id1"}, {"id": "gear_id2"}],
    )
    result = cli.run("job batch_run -n gear_name -v 1.0.0 --path /path/to/container -y")
    assert result.exit_code != 0
    assert "Gear gear_name:1.0.0 not found." in result.stderr
