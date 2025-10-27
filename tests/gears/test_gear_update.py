import base64
from unittest.mock import MagicMock

import pytest
from fw_client import ClientError, ServerError

from fw_cli.containers import ContainerException
from fw_cli.exchange.interface import ExchangeInterace

GITLAB_ENDPT = "/api/v4/projects/36522442/repository/files"


@pytest.fixture
def gitlab(http_testserver):
    ExchangeInterace._ept = http_testserver.url + GITLAB_ENDPT
    return http_testserver


@pytest.fixture
def get_file(gitlab):
    gitlab.add_response(
        url=GITLAB_ENDPT + "/test-gear-0",
        body={
            "file_name": "flywheel-test-gear-sha384-123.json",
            "file_path": "manifests/flywheel/flywheel-test-gear-sha384-123.json",
            "encoding": "base64",
            "content": "eyJnZWFyIjogeyJuYW1lIjogInRlc3QtZ2VhciIsICJ2ZXJzaW9uIjogIjEuMC4wIn19",
        },
        method="GET",
    )
    gitlab.add_response(
        url=GITLAB_ENDPT + "/test-gear-1",
        body={
            "file_name": "flywheel-test-gear-sha384-234.json",
            "file_path": "manifests/flywheel/flywheel-test-gear-sha384-234.json",
            "encoding": "base64",
            "content": "eyJnZWFyIjogeyJuYW1lIjogInRlc3QtZ2VhciIsICJ2ZXJzaW9uIjogIjEuMC4xIn19",
        },
        method="GET",
    )


@pytest.fixture
def get_exc(gitlab):
    gitlab.add_response(
        url=GITLAB_ENDPT + "/exchange.json",
        body={
            "content": base64.b64encode(
                b"""[
                        [
                            {
                                "name": "test-gear",
                                "version": "1.0.1",
                                "exchange-path": "test-gear-1",
                                "latest": true,
                                "custom":
                                    {
                                        "gear-builder":
                                            {
                                                "category": "utility"
                                            }
                                    }
                            },
                            {
                                "name": "test-gear",
                                "version": "1.0.0",
                                "exchange-path": "test-gear-0",
                                "latest": false
                            }
                        ]
                    ]
                """
            ).decode()
        },
        method="GET",
    )


@pytest.fixture
def no_gears_installed(mocker):
    m = mocker.patch("fw_cli.gear.update.get_gears_by_filter")
    m.return_value = []


@pytest.fixture
def confirm(mocker):
    m = mocker.patch("fw_cli.gear.update.Confirm.ask")
    m.return_value = True


def test_gear_update_specific_gear_not_installed(
    cli, get_exc, gitlab, no_gears_installed
):
    """Test updating a gear that is not installed."""
    runscript = "gear update my-gear --yes"
    res = cli.run(runscript)
    assert "not installed" in res.stderr


def test_gear_update_all_no_gears_installed(cli, get_exc, gitlab, no_gears_installed):
    """Test updating all gears when none are installed."""
    runscript = "gear update --all --yes"
    res = cli.run(runscript)
    assert "No gears installed" in res.stdout


def test_gear_update_no_arguments(cli, get_exc, gitlab):
    """Test that calling update without arguments shows an error."""
    runscript = "gear update"
    res = cli.run(runscript)
    assert "Please specify a gear name or use --all" in res.stderr


@pytest.fixture
def gear_at_latest_version(api):
    """Mock API to return gear at latest version (1.0.1)."""
    api.add_response(
        "/api/gears",
        [
            {
                "_id": "test-id",
                "disabled": None,
                "gear": {
                    "name": "test-gear",
                    "label": "Test Gear",
                    "version": "1.0.1",
                },
            }
        ],
    )


def test_gear_update_already_at_latest_version(
    cli, get_exc, get_file, gitlab, gear_at_latest_version
):
    """Test updating a gear that is already at the latest version."""
    runscript = "gear update test-gear --yes"
    res = cli.run(runscript)
    assert "already at the latest version" in res.stdout


@pytest.fixture
def gear_with_old_version(mocker):
    """Mock get_gears_by_filter to return gear at old version (1.0.0)."""
    m = mocker.patch("fw_cli.gear.update.get_gears_by_filter")
    # First call: get current version (returns gear at 1.0.0)
    # Second call: check if latest version is already installed (returns empty)
    m.side_effect = [
        [
            {
                "_id": "test-id",
                "disabled": None,
                "name": "test-gear",
                "label": "Test Gear",
                "version": "1.0.0",
            }
        ],
        [],  # Latest version not installed
    ]


@pytest.fixture
def gear_upload_success(api):
    """Mock successful gear upload."""
    api.add_response(
        url="/api/gears/test-gear", body={"ok": True}, status=200, method="POST"
    )


@pytest.fixture
def mock_gear_category(mocker):
    """Mock get_gear_category to return a category."""
    mocker.patch("fw_cli.gear.update.get_gear_category", return_value="utility")


def test_gear_update_successful(
    cli,
    get_exc,
    get_file,
    gitlab,
    gear_with_old_version,
    gear_upload_success,
    mock_gear_category,
    confirm,
):
    """Test successfully updating a gear to the latest version."""
    runscript = "gear update test-gear --yes"
    res = cli.run(runscript)
    assert "Updating test-gear: 1.0.0 → 1.0.1" in res.stdout
    assert "Successfully updated test-gear to 1.0.1" in res.stdout


@pytest.fixture
def gear_latest_already_installed(mocker):
    """Mock get_gears_by_filter to return both old and new versions installed."""
    m = mocker.patch("fw_cli.gear.update.get_gears_by_filter")
    # First call: get current version (returns gear at 1.0.0)
    # Second call: check if latest version is already installed (returns gear at 1.0.1)
    m.side_effect = [
        [
            {
                "_id": "test-id-1",
                "disabled": None,
                "name": "test-gear",
                "label": "Test Gear",
                "version": "1.0.0",
            }
        ],
        [
            {
                "_id": "test-id-2",
                "disabled": None,
                "name": "test-gear",
                "label": "Test Gear",
                "version": "1.0.1",
            }
        ],
    ]


def test_gear_update_latest_already_installed(
    cli, get_exc, get_file, gitlab, gear_latest_already_installed
):
    """Test updating when latest version is already installed (but not current)."""
    runscript = "gear update test-gear --yes"
    res = cli.run(runscript)
    assert "Latest exchange version (1.0.1) is already installed" in res.stdout


@pytest.fixture
def gear_not_in_exchange(gitlab):
    """Mock exchange with gear not present."""
    gitlab.add_response(
        url=GITLAB_ENDPT + "/exchange.json",
        body={
            "content": base64.b64encode(
                b"""[
                        [
                            {
                                "name": "other-gear",
                                "version": "1.0.0",
                                "exchange-path": "other-gear-0",
                                "latest": true
                            }
                        ]
                    ]
                """
            ).decode()
        },
        method="GET",
    )


@pytest.fixture
def gear_installed(mocker):
    """Mock get_gears_by_filter to return an installed gear."""
    m = mocker.patch("fw_cli.gear.update.get_gears_by_filter")
    m.return_value = [
        {
            "_id": "test-id",
            "disabled": None,
            "name": "test-gear",
            "label": "Test Gear",
            "version": "1.0.0",
        }
    ]


def test_gear_update_not_in_exchange(cli, gear_not_in_exchange, gitlab, gear_installed):
    """Test updating a gear that is not found in the exchange."""
    runscript = "gear update test-gear --yes"
    res = cli.run(runscript)
    assert "not found in exchange" in res.stderr


def test_gear_update_declined_confirmation(
    cli, get_exc, get_file, gitlab, gear_with_old_version, mocker
):
    """Test declining the update confirmation."""
    m = mocker.patch("fw_cli.gear.update.Confirm.ask")
    m.return_value = False
    runscript = "gear update test-gear"
    res = cli.run(runscript)
    assert "Abandoned gear update" in res.stderr


@pytest.fixture
def multiple_gears_exchange(gitlab):
    """Mock exchange with multiple gears."""
    gitlab.add_response(
        url=GITLAB_ENDPT + "/exchange.json",
        body={
            "content": base64.b64encode(
                b"""[
                        [
                            {
                                "name": "gear-a",
                                "version": "2.0.0",
                                "exchange-path": "gear-a-2",
                                "latest": true,
                                "custom": {
                                    "gear-builder": {
                                        "category": "analysis"
                                    }
                                }
                            },
                            {
                                "name": "gear-a",
                                "version": "1.0.0",
                                "exchange-path": "gear-a-1",
                                "latest": false
                            }
                        ],
                        [
                            {
                                "name": "gear-b",
                                "version": "1.5.0",
                                "exchange-path": "gear-b-1",
                                "latest": true,
                                "custom": {
                                    "gear-builder": {
                                        "category": "utility"
                                    }
                                }
                            }
                        ],
                        [
                            {
                                "name": "gear-c",
                                "version": "3.0.0",
                                "exchange-path": "gear-c-1",
                                "latest": true
                            }
                        ]
                    ]
                """
            ).decode()
        },
        method="GET",
    )


@pytest.fixture
def multiple_gears_installed(mocker):
    """Mock get_gears_by_filter to return multiple installed gears with various versions."""
    m = mocker.patch("fw_cli.gear.update.get_gears_by_filter")
    # First call: get all installed gears
    # Subsequent calls: check if latest versions are already installed (return empty)
    m.side_effect = [
        [
            {
                "_id": "gear-a-id",
                "disabled": None,
                "name": "gear-a",
                "label": "Gear A",
                "version": "1.0.0",
            },
            {
                "_id": "gear-b-id",
                "disabled": None,
                "name": "gear-b",
                "label": "Gear B",
                "version": "1.5.0",
            },
            {
                "_id": "gear-d-id",
                "disabled": None,
                "name": "gear-d",
                "label": "Gear D",
                "version": "1.0.0",
            },
        ],
        [],  # Check for gear-a 2.0.0 - not installed
        [],  # Check for gear-b 1.5.0 - not needed (already at latest)
        [],  # Check for gear-d - not in exchange
    ]


def test_gear_update_all_mixed_scenarios(
    cli, multiple_gears_exchange, gitlab, multiple_gears_installed
):
    """Test updating all gears with mixed scenarios (update needed, already latest, not in exchange)."""
    runscript = "gear update --all --yes"
    res = cli.run(runscript)

    # Should find 3 installed gears
    assert "Found 3 installed gears" in res.stdout

    # gear-a needs update (1.0.0 → 2.0.0)
    assert "gear-a: 1.0.0 → 2.0.0" in res.stdout

    # gear-b is already at latest (1.5.0)
    assert "gear-b: Already at latest version (1.5.0)" in res.stdout

    # gear-d is not in exchange
    assert "gear-d: Not found in exchange. Skipping." in res.stdout

    # Should show summary
    assert "Update complete:" in res.stdout


@pytest.fixture
def gear_files_for_update(gitlab):
    """Mock gear manifest files for update all test."""
    gitlab.add_response(
        url=GITLAB_ENDPT + "/gear-a-2",
        body={
            "file_name": "gear-a-2.json",
            "file_path": "manifests/gear-a-2.json",
            "encoding": "base64",
            "content": base64.b64encode(
                b'{"gear": {"name": "gear-a", "version": "2.0.0"}}'
            ).decode(),
        },
        method="GET",
    )


@pytest.fixture
def multiple_gears_for_upload(mocker):
    """Mock get_gears_by_filter for upload test."""
    m = mocker.patch("fw_cli.gear.update.get_gears_by_filter")
    # First call: get all installed gears
    # Second call: check if gear-a 2.0.0 is already installed (return empty)
    # Third call: check if gear-b 1.5.0 is already installed (not needed)
    # Fourth call: check if gear-d is in exchange (not needed)
    m.side_effect = [
        [
            {
                "_id": "gear-a-id",
                "disabled": None,
                "name": "gear-a",
                "label": "Gear A",
                "version": "1.0.0",
            },
            {
                "_id": "gear-b-id",
                "disabled": None,
                "name": "gear-b",
                "label": "Gear B",
                "version": "1.5.0",
            },
            {
                "_id": "gear-d-id",
                "disabled": None,
                "name": "gear-d",
                "label": "Gear D",
                "version": "1.0.0",
            },
        ],
        [],  # Check for gear-a 2.0.0 - not installed
        [],  # Check for gear-b 1.5.0 - not needed
        [],  # Check for gear-d - not in exchange
    ]


def test_gear_update_all_with_upload(
    cli,
    multiple_gears_exchange,
    gear_files_for_update,
    gitlab,
    multiple_gears_for_upload,
    api,
    mocker,
):
    """Test updating all gears with actual upload."""
    # Mock get_gear_category
    mocker.patch("fw_cli.gear.update.get_gear_category", return_value="analysis")

    # Mock successful upload
    api.add_response(
        url="/api/gears/gear-a", body={"ok": True}, status=200, method="POST"
    )

    runscript = "gear update --all --yes"
    res = cli.run(runscript)

    assert "Found 3 installed gears" in res.stdout
    assert "1 updated" in res.stdout or "Update complete:" in res.stdout


def test_gear_update_all_exchange_fetch_fails(cli, gitlab, mocker):
    """Test --all when exchange fetch fails."""
    mocker.patch(
        "fw_cli.gear.update.get_gears_by_filter",
        return_value=[{"name": "test-gear", "version": "1.0.0"}],
    )
    m = mocker.patch("fw_cli.gear.update.ExchangeInterace.list_all_gears")
    m.side_effect = Exception("Network error")
    runscript = "gear update --all --yes"
    res = cli.run(runscript)
    assert "Failed to fetch gears from exchange" in res.stderr


def test_gear_update_all_latest_already_installed(
    cli, multiple_gears_exchange, gitlab, mocker, confirm
):
    """Test --all when latest version is already installed (but not current)."""
    mocker.patch(
        "fw_cli.gear.update.get_gears_by_filter",
        side_effect=[
            [{"name": "gear-a", "version": "1.0.0"}],  # First call: current installed
            [
                {"name": "gear-a", "version": "2.0.0"}
            ],  # Second call: latest already installed
        ],
    )
    runscript = "gear update --all"
    res = cli.run(runscript)
    assert "Latest exchange version (2.0.0) already installed" in res.stdout


def test_gear_update_manifest_not_found(cli, gitlab, mocker):
    """Test when manifest cannot be found."""
    mocker.patch(
        "fw_cli.gear.update.get_gears_by_filter",
        return_value=[{"name": "test-gear", "version": "1.0.0"}],
    )
    mocker.patch("fw_cli.gear.update.ExchangeInterace.find_gear", return_value=None)
    runscript = "gear update test-gear --yes"
    res = cli.run(runscript)
    assert "not found in exchange" in res.stderr


def test_gear_update_public_gear_upload_fails(
    cli, get_exc, get_file, gitlab, gear_with_old_version, mocker
):
    """Test when public gear upload fails."""
    mocker.patch("fw_cli.gear.update.Confirm.ask", return_value=True)
    mocker.patch("fw_cli.gear.update.get_gear_category", return_value="utility")
    mock_request = MagicMock()
    mock_response = MagicMock()
    mocker.patch(
        "fw_cli.gear.update.get_state"
    ).return_value.fw.post.side_effect = ServerError(
        "Upload failed", request=mock_request, response=mock_response
    )
    runscript = "gear update test-gear"
    res = cli.run(runscript)
    assert "Upload of test-gear:1.0.1 failed" in res.stderr


def test_gear_update_private_gear_docker_login_error(
    cli, gitlab, gear_with_old_version, mocker
):
    """Test private gear update when docker login is required."""
    # Mock private gear manifest
    private_manifest = {
        "gear": {
            "name": "test-gear",
            "version": "1.0.1",
            "custom": {"flywheel": {"private": True}},
        }
    }
    mocker.patch(
        "fw_cli.gear.update.ExchangeInterace.find_gear", return_value=private_manifest
    )
    mocker.patch("fw_cli.gear.update.Confirm.ask", return_value=True)
    mocker.patch("fw_cli.gear.update.get_gear_category", return_value="utility")
    mocker.patch(
        "fw_cli.gear.update.pull_private_docker_img",
        side_effect=ContainerException(
            "", r_code=1, out="", err="docker login required"
        ),
    )
    runscript = "gear update test-gear"
    res = cli.run(runscript)
    assert "Failed to pull private gear image" in res.stderr
    assert "docker login" in res.stderr


def test_gear_update_private_gear_other_error(
    cli, gitlab, gear_with_old_version, mocker
):
    """Test private gear update with other container errors."""
    # Mock private gear manifest
    private_manifest = {
        "gear": {
            "name": "test-gear",
            "version": "1.0.1",
            "custom": {"flywheel": {"private": True}},
        }
    }
    mocker.patch(
        "fw_cli.gear.update.ExchangeInterace.find_gear", return_value=private_manifest
    )
    mocker.patch("fw_cli.gear.update.Confirm.ask", return_value=True)
    mocker.patch("fw_cli.gear.update.get_gear_category", return_value="utility")
    mocker.patch(
        "fw_cli.gear.update.pull_private_docker_img",
        side_effect=ContainerException("", r_code=1, out="", err="network error"),
    )
    runscript = "gear update test-gear"
    res = cli.run(runscript)
    assert "Failed to pull private gear image" in res.stderr


def test_gear_update_private_gear_upload_fails(
    cli, gitlab, gear_with_old_version, mocker
):
    """Test private gear update when upload fails."""
    # Mock private gear manifest
    private_manifest = {
        "gear": {
            "name": "test-gear",
            "version": "1.0.1",
            "custom": {"flywheel": {"private": True}},
        }
    }
    mocker.patch(
        "fw_cli.gear.update.ExchangeInterace.find_gear", return_value=private_manifest
    )
    mocker.patch("fw_cli.gear.update.Confirm.ask", return_value=True)
    mocker.patch("fw_cli.gear.update.get_gear_category", return_value="utility")
    mock_client = MagicMock()
    mock_image = MagicMock()
    mocker.patch(
        "fw_cli.gear.update.pull_private_docker_img",
        return_value=(mock_client, mock_image),
    )
    mock_request = MagicMock()
    mock_response = MagicMock()
    mocker.patch(
        "fw_cli.gear.update.upload_gear",
        side_effect=ClientError(
            "Upload failed", request=mock_request, response=mock_response
        ),
    )
    runscript = "gear update test-gear"
    res = cli.run(runscript)
    assert "Upload of test-gear:1.0.1 failed" in res.stderr


def test_gear_update_all_manifest_not_found(
    cli, multiple_gears_exchange, gitlab, mocker
):
    """Test --all when manifest cannot be found during install."""
    mocker.patch(
        "fw_cli.gear.update.get_gears_by_filter",
        side_effect=[
            [{"name": "gear-a", "version": "1.0.0"}],  # First call: current installed
            [],  # Second call: latest version not installed
        ],
    )
    # Return None for manifest
    mocker.patch(
        "fw_cli.gear.update.ExchangeInterace.find_gear",
        return_value=None,
    )
    runscript = "gear update --all --yes"
    res = cli.run(runscript)
    assert "Failed to find manifest" in res.stdout or "Failed to update" in res.stdout
