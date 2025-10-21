import base64

import pytest

from fw_cli.exchange.interface import ExchangeInterace

GITLAB_ENDPT = "/api/v4/projects/36522442/repository/files"


@pytest.fixture
def gitlab(http_testserver):
    """Set up GitLab test server."""
    ExchangeInterace._ept = http_testserver.url + GITLAB_ENDPT
    return http_testserver


@pytest.fixture
def exchange_with_multiple_gears(gitlab):
    """Mock exchange.json with multiple gears."""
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


def test_list_all_gears(exchange_with_multiple_gears):
    """Test that list_all_gears returns all gears from the exchange."""
    exc = ExchangeInterace()
    all_gears = exc.list_all_gears()

    # Should return 4 total gears (2 versions of gear-a, 1 of gear-b, 1 of gear-c)
    assert len(all_gears) == 4

    # Check that all gear names are present
    gear_names = [g["name"] for g in all_gears]
    assert "gear-a" in gear_names
    assert "gear-b" in gear_names
    assert "gear-c" in gear_names

    # Check that we have both versions of gear-a
    gear_a_versions = [g["version"] for g in all_gears if g["name"] == "gear-a"]
    assert "2.0.0" in gear_a_versions
    assert "1.0.0" in gear_a_versions


def test_list_all_gears_empty_exchange(gitlab):
    """Test list_all_gears with an empty exchange."""
    gitlab.add_response(
        url=GITLAB_ENDPT + "/exchange.json",
        body={"content": base64.b64encode(b"[]").decode()},
        method="GET",
    )

    exc = ExchangeInterace()
    all_gears = exc.list_all_gears()

    assert len(all_gears) == 0


def test_list_all_gears_preserves_metadata(exchange_with_multiple_gears):
    """Test that list_all_gears preserves all gear metadata."""
    exc = ExchangeInterace()
    all_gears = exc.list_all_gears()

    # Find gear-a version 2.0.0
    gear_a_latest = next(
        (g for g in all_gears if g["name"] == "gear-a" and g["version"] == "2.0.0"),
        None,
    )

    assert gear_a_latest is not None
    assert gear_a_latest["latest"] is True
    assert gear_a_latest["exchange-path"] == "gear-a-2"
    assert "custom" in gear_a_latest
    assert gear_a_latest["custom"]["gear-builder"]["category"] == "analysis"


@pytest.fixture
def exchange_with_single_gear(gitlab):
    """Mock exchange.json with a single gear."""
    gitlab.add_response(
        url=GITLAB_ENDPT + "/exchange.json",
        body={
            "content": base64.b64encode(
                b"""[
                        [
                            {
                                "name": "test-gear",
                                "version": "1.0.0",
                                "exchange-path": "test-gear-0",
                                "latest": true
                            }
                        ]
                    ]
                """
            ).decode()
        },
        method="GET",
    )


def test_find_gear_latest(exchange_with_single_gear, gitlab):
    """Test finding the latest version of a gear."""
    # Add the manifest file response
    gitlab.add_response(
        url=GITLAB_ENDPT + "/test-gear-0",
        body={
            "file_name": "test-gear-0.json",
            "file_path": "manifests/test-gear-0.json",
            "encoding": "base64",
            "content": base64.b64encode(
                b'{"gear": {"name": "test-gear", "version": "1.0.0"}}'
            ).decode(),
        },
        method="GET",
    )

    exc = ExchangeInterace()
    manifest = exc.find_gear("test-gear", version="latest")

    assert manifest is not None
    assert manifest["gear"]["name"] == "test-gear"
    assert manifest["gear"]["version"] == "1.0.0"


def test_find_gear_not_found(exchange_with_single_gear):
    """Test finding a gear that doesn't exist."""
    exc = ExchangeInterace()
    manifest = exc.find_gear("nonexistent-gear", version="latest")

    assert manifest is None


def test_find_gear_specific_version(exchange_with_multiple_gears, gitlab):
    """Test finding a specific version of a gear."""
    # Add the manifest file response for gear-a version 1.0.0
    gitlab.add_response(
        url=GITLAB_ENDPT + "/gear-a-1",
        body={
            "file_name": "gear-a-1.json",
            "file_path": "manifests/gear-a-1.json",
            "encoding": "base64",
            "content": base64.b64encode(
                b'{"gear": {"name": "gear-a", "version": "1.0.0"}}'
            ).decode(),
        },
        method="GET",
    )

    exc = ExchangeInterace()
    manifest = exc.find_gear("gear-a", version="1.0.0")

    assert manifest is not None
    assert manifest["gear"]["name"] == "gear-a"
    assert manifest["gear"]["version"] == "1.0.0"


def test_find_gear_version_not_found(exchange_with_multiple_gears):
    """Test finding a version that doesn't exist for a gear."""
    exc = ExchangeInterace()
    manifest = exc.find_gear("gear-a", version="99.99.99")

    assert manifest is None

