# pylint: disable=line-too-long
import json
import shutil

import docker
import pytest

from .conftest import assets


@pytest.fixture(scope="function")
def default_env():
    def gen(valid=True, to_add=None):
        env = [
            b"PATH=/usr/local/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin\n",
            b"HOSTNAME=e3fa780ccc91\n",
            b"LANG=C.UTF-8\n",
            b"PYTHON_VERSION=3.8.12\n",
        ]
        if to_add:
            env.append(to_add)
        if valid:
            env.append(b"HOME=/root\n")
        else:
            env.append(b"HOME/root\n")
        for line in env:
            yield line

    return gen


@pytest.fixture(scope="function")
def default_manifest(tmp_path):
    def run():
        shutil.copy(assets / "dcm2niix.json", tmp_path / "manifest.json")
        return tmp_path

    return run


def test_update_env_cant_parse_blocklist(default_manifest, cli):
    tmp_path = default_manifest()
    res = cli.run(f"gear update-env --block test=yes --block test2=maybe {tmp_path}")
    assert res.exit_code == 1
    assert "Please enter blocklist in the format" in res.stderr


def test_update_env_manifest_not_exist(  # pylint: disable=unused-argument
    tmp_path, cli
):
    res = cli.run("gear update-env {tmp_path}")
    assert res.exit_code == 1
    assert "A manifest is required" in res.stderr


def test_update_env_dry_run(default_env, default_manifest, cli, mocker):
    d_patch = mocker.patch.object(docker, "from_env")
    d_patch.return_value.containers.run.return_value = default_env()
    tmp_path = default_manifest()
    res = cli.run(f"gear update-env --dry-run {tmp_path}")
    assert res.exit_code == 0
    assert "Would write to manifest" in res.stdout
    with open(tmp_path / "manifest.json", "r", encoding="utf-8") as fp:
        manifest = json.load(fp)
        assert manifest["environment"] == {
            "LD_LIBRARY_PATH": "/usr/lib/fsl/5.0",
            "FSLDIR": "/usr/share/fsl/5.0",
            "PATH": "/usr/lib/fsl/5.0:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
            "FSLOUTPUTTYPE": "NIFTI_GZ",
        }


# Updated for GEAR-1912
def test_update_env_wet_run(default_env, default_manifest, cli, mocker):
    d_patch = mocker.patch.object(docker, "from_env")
    d_patch.return_value.containers.run.return_value = default_env(
        to_add=b"MY_VAL=CURRENT_VERSION=2.1.3"
    )
    tmp_path = default_manifest()
    print(tmp_path)
    res = cli.run(f"gear update-env {tmp_path}")
    assert res.exit_code == 0
    assert "Successfully wrote environment" in res.stdout
    with open(tmp_path / "manifest.json", "r", encoding="utf-8") as fp:
        manifest = json.load(fp)
        assert manifest["environment"] == {
            "PATH": "/usr/local/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
            "LANG": "C.UTF-8",
            "PYTHON_VERSION": "3.8.12",
            "LD_LIBRARY_PATH": "/usr/lib/fsl/5.0",
            "FSLDIR": "/usr/share/fsl/5.0",
            "FSLOUTPUTTYPE": "NIFTI_GZ",
            "MY_VAL": "CURRENT_VERSION=2.1.3",
        }


def test_cant_parse_docker_stream(default_env, default_manifest, cli, mocker):
    d_patch = mocker.patch.object(docker, "from_env")
    d_patch.return_value.containers.run.return_value = default_env(valid=False)
    tmp_path = default_manifest()
    res = cli.run(f"gear update-env {tmp_path}")
    assert "Could not parse" in res.stdout
    assert res.exit_code == 0
    with open(tmp_path / "manifest.json", "r", encoding="utf-8") as fp:
        manifest = json.load(fp)
        assert manifest["environment"] == {
            "PATH": "/usr/local/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
            "LANG": "C.UTF-8",
            "PYTHON_VERSION": "3.8.12",
            "LD_LIBRARY_PATH": "/usr/lib/fsl/5.0",
            "FSLDIR": "/usr/share/fsl/5.0",
            "FSLOUTPUTTYPE": "NIFTI_GZ",
        }


def test_complex_blocklist(default_env, default_manifest, cli, mocker):
    d_patch = mocker.patch.object(docker, "from_env")
    d_patch.return_value.containers.run.return_value = default_env()
    tmp_path = default_manifest()
    res = cli.run(
        "gear update-env --block PATH --block HOME=no "
        f"--block PYTHON_VERSION=yes {tmp_path}"
    )
    assert res.exit_code == 0
    assert "Successfully wrote environment" in res.stdout
    with open(tmp_path / "manifest.json", "r", encoding="utf-8") as fp:
        manifest = json.load(fp)
        assert manifest["environment"] == {
            "PATH": "/usr/lib/fsl/5.0:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
            "LANG": "C.UTF-8",
            "HOME": "/root",
            "LD_LIBRARY_PATH": "/usr/lib/fsl/5.0",
            "FSLDIR": "/usr/share/fsl/5.0",
            "FSLOUTPUTTYPE": "NIFTI_GZ",
        }
