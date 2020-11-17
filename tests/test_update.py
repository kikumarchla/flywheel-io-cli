"""Test update command."""
# pylint: disable=missing-function-docstring
import hashlib
import io
import logging
import tarfile
from pathlib import Path

import flask
import pytest

from cli.config import load_config, save_config
from cli.update import iter_versions


@pytest.fixture(scope="function", autouse=True)
def install_dir_mock(run, as_user):  # pylint: disable=unused-argument
    # NOTE: the run fixture provides filesystem isolation for the tests
    config = load_config()
    config.install_dir = Path("./fw_install").as_posix()
    save_config(config)


@pytest.fixture(scope="function", autouse=True)
def gitlab_mock(server, mocker):
    mocker.patch(
        "cli.update.GITLAB_PROJECT_URL", new=f"http://localhost:{server.port}/gitlab"
    )
    server.add_response(
        "/gitlab/repository/tags",
        [dict(name="2.2.0-rc1"), dict(name="2.1.1"), dict(name="1.0.0")],
    )


@pytest.fixture(scope="function", autouse=True)
def dist_mock(server, mocker):
    mocker.patch("cli.update.DIST_URL", new=f"http://localhost:{server.port}/dist")


def create_cli_tar():
    file = io.BytesIO()
    with tarfile.open(mode="w:gz", fileobj=file) as tar:
        content = b"3.8.6"
        info = tarfile.TarInfo("cli/PYTHON_VERSION")
        info.size = len(content)
        tar.addfile(info, io.BytesIO(content))
    sha256_hash = hashlib.sha256()
    sha256_hash.update(file.getvalue())
    return file.getvalue(), sha256_hash.hexdigest()


def create_python_tar():
    file = io.BytesIO()
    with tarfile.open(mode="w:gz", fileobj=file) as tar:
        info = tarfile.TarInfo("python/install/bin/python3.8")
        tar.addfile(info, io.BytesIO())
    sha256_hash = hashlib.sha256()
    sha256_hash.update(file.getvalue())
    return file.getvalue(), sha256_hash.hexdigest()


def test_update_no_install_dir_set(run):
    config = load_config()
    config.install_dir = None
    save_config(config)

    result = run("update")

    assert result.exit_code == 1
    assert result.output == "ERROR: CLI is not installed using its install script.\n"


def test_update_wo_version(run, server):
    cli_tar, _ = create_cli_tar()
    python_tar, _ = create_python_tar()
    server.add_response("/api/version", dict(release="2.2.0"))
    server.add_response("/dist/fw-cli/2.1.1/cli-2.1.1-linux-x86_64.tar.gz", cli_tar)
    server.add_response(
        "/dist/dependencies/cpython-3.8.6/cpython-3.8.6-linux-x86_64.tar.gz", python_tar
    )

    result = run("update")

    assert result.exit_code == 0
    assert result.output == "Successfully updated CLI to 2.1.1.\n"
    update_dir = Path(load_config().install_dir) / "update"
    assert (update_dir / "lib/cli/PYTHON_VERSION").is_file()
    assert (update_dir / "python/install/bin/python3.8").is_file()


def test_update_wo_version_no_match(run, server):
    server.add_response("/api/version", dict(release="0.1.0"))

    result = run("update")

    assert result.exit_code == 1
    assert (
        result.output == "ERROR: No matching version found for Flywheel Core 0.1.0.\n"
    )


def test_update_already_on_that_verison(run, mocker):
    mocker.patch("cli.commands.update.__version__", new="1.1.1")

    result = run("update 1.1.1")

    assert result.exit_code == 0
    assert result.output == "Already up to date.\n"


def test_update_using_cache(run, server):
    install_dir = Path(load_config().install_dir)
    # setup cache
    cache_dir = install_dir / "cache"
    cache_dir.mkdir(parents=True)
    cli_tar, cli_sha256sum = create_cli_tar()
    (cache_dir / "cli-1.0.0-linux-x86_64.tar.gz").write_bytes(cli_tar)
    python_tar, python_sha256sum = create_python_tar()
    (cache_dir / "cpython-3.8.6-linux-x86_64.tar.gz").write_bytes(python_tar)
    # setup responses
    server.add_response("/api/version", dict(release="1.0.0"))
    server.add_response(
        "/dist/fw-cli/1.0.0/cli-1.0.0-linux-x86_64.tar.gz.sha256sum", cli_sha256sum
    )
    server.add_response(
        "/dist/dependencies/cpython-3.8.6/cpython-3.8.6-linux-x86_64.tar.gz.sha256sum",
        python_sha256sum,
    )

    result = run("update")

    assert result.exit_code == 0
    assert result.output == "Successfully updated CLI to 1.0.0.\n"
    assert (install_dir / "update/lib/cli/PYTHON_VERSION").is_file()
    assert (install_dir / "update/python/install/bin/python3.8").is_file()


def test_update_cache_sha256sum_mismatch(run, server, caplog):
    install_dir = Path(load_config().install_dir)
    # setup cache
    cache_dir = install_dir / "cache"
    cache_dir.mkdir(parents=True)
    cli_tar, _ = create_cli_tar()
    (cache_dir / "cli-1.0.0-linux-x86_64.tar.gz").write_bytes(cli_tar)
    python_tar, python_sha256sum = create_python_tar()
    (cache_dir / "cpython-3.8.6-linux-x86_64.tar.gz").write_bytes(python_tar)
    # setup responses
    server.add_response("/api/version", dict(release="1.0.0"))
    server.add_response("/dist/fw-cli/1.0.0/cli-1.0.0-linux-x86_64.tar.gz", cli_tar)
    server.add_response(
        "/dist/fw-cli/1.0.0/cli-1.0.0-linux-x86_64.tar.gz.sha256sum", "wrong_sum"
    )
    server.add_response(
        "/dist/dependencies/cpython-3.8.6/cpython-3.8.6-linux-x86_64.tar.gz.sha256sum",
        python_sha256sum,
    )

    with caplog.at_level(logging.DEBUG, logger="cli.update"):
        result = run("update")

    assert result.exit_code == 0
    assert result.output == "Successfully updated CLI to 1.0.0.\n"
    assert (
        "cli.update",
        logging.DEBUG,
        (
            "sha256sum mismatch: "
            "fw-cli/1.0.0/cli-1.0.0-linux-x86_64.tar.gz - "
            "fw_install/cache/cli-1.0.0-linux-x86_64.tar.gz"
        ),
    ) in caplog.record_tuples
    assert (install_dir / "update/lib/cli/PYTHON_VERSION").is_file()
    assert (install_dir / "update/python/install/bin/python3.8").is_file()


def test_update_failure_update_dir_clean_up(run, server):
    install_dir = Path(load_config().install_dir)
    # setup responses
    cli_tar, _ = create_cli_tar()
    server.add_response("/api/version", dict(release="1.0.0"))
    server.add_response("/dist/fw-cli/1.0.0/cli-1.0.0-linux-x86_64.tar.gz", cli_tar)
    server.add_response(
        "/dist/dependencies/cpython-3.8.6/cpython-3.8.6-linux-x86_64.tar.gz", status=404
    )

    result = run("update")

    assert result.exit_code == 1
    assert "404 Client Error: NOT FOUND" in result.output
    assert not (install_dir / "update").exists()


def test_iter_versions_pagination(server):
    server.reset()
    tags = [dict(name=f"{i}.0.0") for i in reversed(range(120))]

    def tags_callback():
        page = int(flask.request.args.get("page"))
        per_page = int(flask.request.args.get("per_page"))
        start = (page - 1) * per_page
        end = page * per_page
        return flask.jsonify(tags[start:end]), 200

    server.add_callback("/gitlab/repository/tags", tags_callback)

    versions = list(iter_versions())

    assert len(versions) == 120
    assert len(server.requests) == 2
    assert server.requests[0]["params"] == dict(
        order_by="name", page="1", per_page="100"
    )
    assert server.requests[1]["params"] == dict(
        order_by="name", page="2", per_page="100"
    )


def test_iter_versions_invalid_semver(server):
    server.reset()
    server.add_response(
        "/gitlab/repository/tags", [dict(name="invalid"), dict(name="0.1.0")]
    )

    versions = list(iter_versions())

    assert len(versions) == 1
    assert versions[0] == "0.1.0"


def test_iter_versions_not_allow_prerelease(server):
    server.reset()
    server.add_response(
        "/gitlab/repository/tags", [dict(name="0.2.0-rc1"), dict(name="0.1.0")]
    )

    versions = list(iter_versions())

    assert len(versions) == 1
    assert versions[0] == "0.1.0"


def test_iter_versions_allow_prerelease(server):
    server.reset()
    server.add_response(
        "/gitlab/repository/tags", [dict(name="0.2.0-rc1"), dict(name="0.1.0")]
    )

    versions = list(iter_versions(allow_prerelease=True))

    assert len(versions) == 2
    assert versions[0] == "0.2.0-rc1"
    assert versions[1] == "0.1.0"
