import json
import shutil

import docker
import pytest

# pylint: disable=line-too-long
from docker.errors import APIError

from .conftest import assets


@pytest.fixture
def default_build():
    def gen():
        stream = [
            {"stream": "Step 1/11 : FROM python:3.8-slim as base"},
            {"stream": "\n"},
            {"stream": " ---> 9118f94eabf5\n"},
            {"stream": 'Step 2/11 : ENV FLYWHEEL="/flywheel/v0"'},
            {"stream": "\n"},
            {"stream": " ---> Running in 8acdd0a90e5d\n"},
            {"stream": " ---> 2a6ddc273312\n"},
            {"stream": "Step 3/11 : WORKDIR ${FLYWHEEL}"},
            {"stream": "\n"},
            {"stream": " ---> Running in 4555cc49c8a8\n"},
            {"stream": " ---> 43ea3e26b99b\n"},
            {
                "stream": 'Step 4/11 : RUN apt-get update && apt-get install -y git &&     pip install "poetry==1.1.2"'
            },
            {"stream": "\n"},
            {"stream": " ---> Running in 8627e671d09f\n"},
            {"stream": " ---> 7228ac1436ed\n"},
            {"stream": "Step 5/11 : COPY pyproject.toml poetry.lock ./"},
            {"stream": "\n"},
            {"stream": " ---> c29fb68fc140\n"},
            {"stream": "Step 6/11 : RUN poetry install --no-dev"},
            {"stream": "\n"},
            {"stream": " ---> Running in b2d2a75c83d8\n"},
            {
                "stream": "Creating virtualenv fw-gear-hierarchy-curator-n1iZ4KF1-py3.8 in /root/.cache/pypoetry/virtualenvs\n"
            },
            {"stream": "Installing dependencies from lock file\n"},
            {"stream": "\n"},
            {"stream": "Package operations: 57 installs, 0 updates, 0 removals\n\n"},
            {"stream": "  \u2022 Installing six (1.16.0)\n"},
            {"stream": "  \u2022 Installing cycler (0.10.0)\n"},
            {"stream": " ---> 39e17b984c22\n"},
            {"stream": "Step 7/11 : COPY run.py manifest.json $FLYWHEEL/"},
            {"stream": "\n"},
            {"stream": " ---> 77d14816a9e1\n"},
            {
                "stream": "Step 8/11 : COPY fw_gear_hierarchy_curator $FLYWHEEL/fw_gear_hierarchy_curator"
            },
            {"stream": "\n"},
            {"stream": " ---> cfb0d36a4cbc\n"},
            {"stream": "Step 9/11 : COPY curator $FLYWHEEL/curator"},
            {"stream": "\n"},
            {"stream": " ---> df07d85686c2\n"},
            {"stream": "Step 10/11 : RUN chmod a+x $FLYWHEEL/run.py"},
            {"stream": "\n"},
            {"stream": " ---> Running in 55433e619a50\n"},
            {"stream": " ---> 46e1d3f4939d\n"},
            {
                "stream": 'Step 11/11 : ENTRYPOINT ["poetry","run","python","/flywheel/v0/run.py"]'
            },
            {"stream": "\n"},
            {"stream": " ---> Running in 75d6f572d590\n"},
            {"stream": " ---> 23df84b74e8f\n"},
            {"aux": {"ID": "sha256:23df84b74e8fb5863863949bbe9f76"}},
            {"stream": "Successfully built 23df84b74e8f\n"},
            {"stream": "Successfully tagged flywheel/hierarchy-curator:0.1.2\n"},
        ]
        for line in stream:
            yield line

    return gen


def test_gear_run_missing_dockerfile(cli, mocker, tmp_path):
    _ = mocker.patch("fw_cli.commands.gear.build.validate_manifest")
    res = cli.run(f"gear build {tmp_path}")
    assert res.exit_code == 1
    assert "Could not find Dockerfile" in res.stderr


def test_gear_build_renders(cli, mocker, tmp_path, default_build):
    (tmp_path / "Dockerfile").touch()
    manifest = mocker.patch("fw_cli.commands.gear.build.validate_manifest")
    docker = mocker.patch("fw_cli.commands.gear.build.docker.from_env")
    docker.return_value.api.build.return_value = default_build()
    manifest.return_value.get_docker_image_name_tag.return_value = "test:0.1.1"
    res = cli.run(
        f"gear build --no-rm --no-pull --no-cache "
        f"--build-arg test=test_val --build-arg test2=test2_val {tmp_path}"
    )
    assert res.exit_code == 0
    im_id = "sha256:23df84b74e8fb5863863949bbe9f76"
    assert f"Built image with id: {im_id}" in res.stdout
    docker.return_value.api.build.assert_called_once_with(
        path=str(tmp_path),
        tag="test:0.1.1",
        rm=False,
        pull=False,
        nocache=True,
        buildargs={"test": "test_val", "test2": "test2_val"},
        decode=True,
    )


def test_gear_build_debug(cli, mocker, tmp_path, default_build):
    render = mocker.patch("fw_cli.commands.gear.build.render_docker_build")
    (tmp_path / "Dockerfile").touch()
    manifest = mocker.patch("fw_cli.commands.gear.build.validate_manifest")
    docker = mocker.patch("fw_cli.commands.gear.build.docker.from_env")
    docker.return_value.api.build.return_value = default_build()
    manifest.return_value.get_docker_image_name_tag.return_value = "test:0.1.1"
    res = cli.run(f"--debug gear build {tmp_path}")
    assert res.exit_code == 0
    im_id = "sha256:23df84b74e8fb5863863949bbe9f76"
    assert f"Built image with id: {im_id}" in res.stdout
    render.assert_not_called()


def test_gear_build_docker_error(cli, mocker, tmp_path):
    (tmp_path / "Dockerfile").touch()
    manifest = mocker.patch("fw_cli.commands.gear.build.validate_manifest")
    docker = mocker.patch("fw_cli.commands.gear.build.docker.from_env")
    docker.return_value.api.build.side_effect = APIError("test", explanation="test")
    manifest.return_value.get_docker_image_name_tag.return_value = "test:0.1.1"
    res = cli.run(f"gear build {tmp_path}")
    assert res.exit_code == 1
    assert "Unhandled exception building" in res.stderr


######### Test update-env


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
def setup_update_env(tmp_path, mocker):
    def run():
        # Mock out handle docker
        mocker.patch("fw_cli.commands.gear.build.handle_docker")
        # Create a dockerfile
        (tmp_path / "Dockerfile").touch()
        # Copy a default manifest
        shutil.copy(assets / "dcm2niix.json", tmp_path / "manifest.json")
        return tmp_path

    return run


def test_update_env_cant_parse_blocklist(setup_update_env, cli):
    tmp_path = setup_update_env()
    res = cli.run(f"gear build  -i test=yes -i test2=maybe {tmp_path}")
    assert res.exit_code == 1
    assert "Please enter `ignore` in the format" in res.stderr


def test_update_env_dry_run(default_env, setup_update_env, cli, mocker):
    d_patch = mocker.patch.object(docker, "from_env")
    d_patch.return_value.containers.run.return_value = default_env()
    tmp_path = setup_update_env()
    res = cli.run(f"gear build --env-dry-run {tmp_path}")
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
def test_update_env_wet_run(default_env, setup_update_env, cli, mocker):
    d_patch = mocker.patch.object(docker, "from_env")
    d_patch.return_value.containers.run.return_value = default_env(
        to_add=b"MY_VAL=CURRENT_VERSION=2.1.3"
    )
    tmp_path = setup_update_env()
    print(tmp_path)
    res = cli.run(f"gear build {tmp_path}")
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


def test_cant_parse_docker_stream(default_env, setup_update_env, cli, mocker):
    d_patch = mocker.patch.object(docker, "from_env")
    d_patch.return_value.containers.run.return_value = default_env(valid=False)
    tmp_path = setup_update_env()
    res = cli.run(f"gear build {tmp_path}")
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


def test_complex_blocklist(default_env, setup_update_env, cli, mocker):
    d_patch = mocker.patch.object(docker, "from_env")
    d_patch.return_value.containers.run.return_value = default_env()
    tmp_path = setup_update_env()
    res = cli.run(f"gear build -i PATH -i HOME=no -i PYTHON_VERSION=yes {tmp_path}")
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


# Created for bug GEAR-2451
def test_env_missing_in_manifest(default_env, setup_update_env, cli, mocker):
    d_patch = mocker.patch.object(docker, "from_env")
    d_patch.return_value.containers.run.return_value = default_env()
    tmp_path = setup_update_env()
    # Before running command, delete environment key from manifest
    with open(tmp_path / "manifest.json", "r", encoding="utf-8") as fp:
        manifest = json.load(fp)
    del manifest["environment"]
    with open(tmp_path / "manifest.json", "w", encoding="utf-8") as fp:
        json.dump(manifest, fp, indent=2)
    res = cli.run(f"gear build -i PATH -i HOME=no -i PYTHON_VERSION=yes {tmp_path}")
    # Should still exit with code 0 and success
    assert res.exit_code == 0
    assert "Successfully wrote environment" in res.stdout
