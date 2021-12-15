# pylint: disable=protected-access
import json
from pathlib import Path

import pytest
from docker.errors import APIError, ImageNotFound
from typer import Exit


@pytest.fixture(scope="function")
def _manifest(mocker):
    m_mock = mocker.patch("fw_cli.commands.gear.run.validate_manifest")
    m_mock.return_value.get_docker_image_name_tag.return_value = "flywheel/test:0.0.1"
    return m_mock


@pytest.fixture(scope="function")
def _config(mocker):
    c_mock = mocker.patch("fw_cli.commands.gear.run.validate_config")
    return c_mock


def test_gear_run_location_doesnt_exist(cli):
    res = cli.run("gear run /tmp/random_blob")
    assert res.exit_code == 1
    assert "Cannot find gear location" in res.stderr


def test_gear_run_prepare_manifest_missing(cli, tmp_path):
    res = cli.run(f"gear run --prepare {tmp_path}")
    assert res.exit_code == 1
    assert "A manifest is required in directory" in res.stderr


def test_gear_run_prepare_config_missing(cli, tmp_path, _manifest):
    res = cli.run(f"gear run --prepare {tmp_path}")
    assert res.exit_code == 1
    assert "A config must be present" in res.stderr


def test_gear_run_prepare_structure_present(cli, tmp_path, _manifest, _config, mocker):
    shutil_mock = mocker.patch("fw_cli.commands.gear.run.shutil")
    # Exit early since we're only testing up to this portion
    e_mock = mocker.patch("fw_cli.commands.gear.run.populate_inputs")
    e_mock.side_effect = Exit()
    res = cli.run(
        f"gear run --prepare --prepare-directory {tmp_path /'test'} {tmp_path}"
    )
    calls = [list(val)[0] for val in shutil_mock.copy.call_args_list]
    assert len(calls) == 2
    assert (tmp_path / "config.json", tmp_path / "test/config.json") in calls
    assert (tmp_path / "manifest.json", tmp_path / "test/manifest.json") in calls
    for d in ["input", "output", "work"]:
        assert (tmp_path / f"test/{d}").is_dir()
    assert "Building gear structure" in res.stdout


def test_gear_run_mount_dirs_skips(cli, tmp_path, _manifest, _config, mocker):
    mocker.patch("fw_cli.commands.gear.run.shutil.copy")
    e_mock = mocker.patch("fw_cli.commands.gear.run.populate_inputs")
    e_mock.side_effect = Exit()
    res = cli.run(
        f"gear run --prepare --prepare-directory {tmp_path /'test'} {tmp_path}"
    )
    assert f"{tmp_path / 'test/manifest.json'} does not exist" in res.stdout
    assert f"{tmp_path / 'test/config.json'} does not exist" in res.stdout


def test_gear_run_mount_dirs_adds(cli, default_gear, mocker):
    e_mock = mocker.patch("fw_cli.commands.gear.run.get_docker_container")
    mocker.patch("fw_cli.commands.gear.run.docker")
    write_run = mocker.patch("fw_cli.commands.gear.run.write_run_sh")
    e_mock.side_effect = Exit()
    tmp_path = default_gear()
    _ = cli.run(
        f"gear run -v /home/test:/opt/test1 -v /home/test2:/opt/test2 {tmp_path}"
    )
    volumes = write_run.call_args[0][2]
    for name in ["config.json", "manifest.json"]:
        assert f"{tmp_path / name}:/flywheel/v0/{name}" in volumes
    assert "/home/test:/opt/test1" in volumes
    assert "/home/test2:/opt/test2" in volumes


def test_gear_run_input_map_missing(cli, tmp_path, _manifest, _config, mocker):
    mocker.patch.object(Path, "mkdir")
    mocker.patch("fw_cli.commands.gear.run.shutil.copy")
    mocker.patch("fw_cli.commands.gear.run.mount_dirs")
    e_mock = mocker.patch("fw_cli.commands.gear.run.write_run_sh")
    e_mock.side_effect = Exit()
    res = cli.run(f"gear run --prepare {tmp_path}")
    assert "Could not find input map" in res.stdout


def test_gear_run_input_map_success(cli, mocker, default_gear):
    location = default_gear()
    tmp_path = location / "test"
    with open(location / "config.json", "w", encoding="utf-8") as fp:
        json.dump(
            {
                "config": {
                    "anonymize_bids": True,
                    "bids_sidecar": "n",
                    "coil_combine": False,
                    "comment": "",
                    "timezone": "CST",
                },
                # Exists, and has path in inputmap
                "inputs": {
                    "dcm2niix_input": {
                        "location": {
                            "path": "/flywheel/v0/input/dcm2niix_input/my_file.dcm",
                            "name": "my_file.dcm",
                        }
                    },
                    # Doesn't have path in inputmap
                    "rec_file_input": {
                        "location": {
                            "path": "/flywheel/v0/input/rec_file_input/my_file2.txt",
                            "name": "my_file2.txt",
                        }
                    },
                    # Doesn't exist but has file in inputmap
                    "pydeface_template": {
                        "location": {
                            "path": "/flywheel/v0/input/pydeface_template/my_file3.txt",
                            "name": "my_file3.txt",
                        }
                    },
                },
                "destination": {},
            },
            fp,
        )

    with open(location / ".input_map.json", "w", encoding="utf-8") as fp:
        pre = "/flywheel/v0/input"
        json.dump(
            {
                f"{pre}/dcm2niix_input/my_file.dcm": f"{location / 'my_file.dcm'}",
                f"{pre}/pydeface_template/my_file3.txt": f"{location / 'my_file3.txt'}",
            },
            fp,
        )
    (location / "my_file.dcm").touch()

    mocker.patch("fw_cli.commands.gear.run.mount_dirs")
    e_mock = mocker.patch("fw_cli.commands.gear.run.write_run_sh")
    e_mock.side_effect = Exit()
    res = cli.run(f"gear run --prepare --prepare-directory {tmp_path} {location}")
    assert (tmp_path / "input/dcm2niix_input/my_file.dcm").is_file()
    assert (
        f"Found file input with source path: {location / 'my_file.dcm'}" in res.stdout
    )
    assert (
        f"Found file input with source path: {location / 'my_file3.txt'}" in res.stdout
    )
    assert "Couldn't copy input pydeface_template: my_file3.txt" in res.stdout
    assert "Local path for input rec_file_input not found" in res.stdout


@pytest.fixture
def setup_create_container(cli, mocker, default_gear):
    location = default_gear()
    tmp_path = location / "test"
    mocker.patch("fw_cli.commands.gear.run.populate_inputs")
    d_patch = mocker.patch("fw_cli.commands.gear.utils.docker.from_env")
    pre = "/flywheel/v0/"
    exp_dirs = ["input", "output", "work", "manifest.json", "config.json"]
    exp_binds = {}
    for d in exp_dirs:
        src = tmp_path / d
        dst = pre + d
        exp_binds[str(src)] = {"bind": dst, "mode": "rw"}
    cli.run(f"gear run --prepare --prepare-directory {tmp_path} {location}")
    return (location, tmp_path, d_patch, exp_binds)


def test_gear_run_create_container_success(cli, setup_create_container):
    _, location, d_patch, exp_binds = setup_create_container
    cli.run(f"gear run {location}")
    d_patch.return_value.containers.create.assert_called_once_with(
        image="flywheel/dcm2niix:1.2.0_1.0.20201102",
        stdin_open=False,
        tty=False,
        volumes=exp_binds,
        environment={
            "LD_LIBRARY_PATH": "/usr/lib/fsl/5.0",
            "FSLDIR": "/usr/share/fsl/5.0",
            "PATH": (
                "/usr/lib/fsl/5.0:/usr/local/sbin:/usr/local/bin"
                ":/usr/sbin:/usr/bin:/sbin:/bin"
            ),
            "FSLOUTPUTTYPE": "NIFTI_GZ",
        },
    )


def test_gear_run_create_invalid_volume(cli, setup_create_container):
    _, location, _, _ = setup_create_container
    res = cli.run(f"gear run -v test_invalid_volume_format {location}")
    assert res.exit_code == 1
    assert "Volume not in proper format:" in res.stderr


def test_gear_run_create_cant_find_image(cli, setup_create_container):
    _, location, d_patch, _ = setup_create_container
    d_patch.return_value.containers.create.side_effect = ImageNotFound("")
    res = cli.run(f"gear run {location}")
    assert res.exit_code == 1
    assert "Could not find image" in res.stderr


def test_gear_run_extra_kwargs(cli, setup_create_container, mocker):
    _, location, d_patch, exp_binds = setup_create_container
    mocker.patch("fw_cli.commands.gear.run.dockerpty.start")
    res = cli.run(
        f"gear run -v test:test:ro --interactive --no-rm "
        f"--entrypoint /bin/bash {location}"
    )
    exp_binds["test"] = {"bind": "test", "mode": "ro"}
    d_patch.return_value.containers.create.assert_called_once_with(
        image="flywheel/dcm2niix:1.2.0_1.0.20201102",
        stdin_open=True,
        tty=True,
        volumes=exp_binds,
        entrypoint="/bin/bash",
        environment={
            "LD_LIBRARY_PATH": "/usr/lib/fsl/5.0",
            "FSLDIR": "/usr/share/fsl/5.0",
            "PATH": (
                "/usr/lib/fsl/5.0:/usr/local/sbin:/usr/local/bin"
                ":/usr/sbin:/usr/bin:/sbin:/bin"
            ),
            "FSLOUTPUTTYPE": "NIFTI_GZ",
        },
    )
    assert "Starting container in interactive" in res.stdout
    assert "Exited container" in res.stdout


def test_gear_run_docker_error(cli, _manifest, _config, tmp_path, mocker):
    mocker.patch.object(Path, "mkdir")
    d_patch = mocker.patch("fw_cli.commands.gear.run.docker.from_env")
    d_patch.return_value.containers.create.return_value.start.side_effect = APIError(
        "test", explanation="undefined"
    )
    res = cli.run(f"gear run {tmp_path}")
    assert res.exit_code == 1
    assert "Could not run docker container" in res.stderr


def test_gear_run_docker_logs(cli, _manifest, _config, tmp_path, mocker):
    def logs(**_):
        lines = [b"test-log-1\n", b"test-log-2\n"]
        for line in lines:
            yield line

    d_patch = mocker.patch("fw_cli.commands.gear.run.docker.from_env")
    d_patch.return_value.containers.create.return_value.logs.side_effect = logs
    res = cli.run(f"gear run {tmp_path}")
    assert res.exit_code == 0
    assert "test-log-1" in res.stdout
    assert "test-log-2" in res.stdout


# GEAR-1897
@pytest.mark.parametrize("escape", [True, False])
def test_gear_run_docker_logs_with_brackets_escaped(
    cli, _manifest, _config, tmp_path, mocker, escape
):
    escaped = (
        "2021-12-02 12:04:27 (INFO): /opt/ants/bin/antsRegistration -d 3 "
        "-m MSQ[test1.nii.gz,test2.nii.gz,1,4] "
        "-t Rigid[0.1] -o "
        "[affine.txt,test3.nii.gz] "
        "-c 5x5x5x5 -f 8x4x2x1 -s 3x2x1x0vox -v\n"
    )

    def logs(**_):
        lines = [b"test-log-1\n", b"test-log-2\n", escaped.encode()]
        for line in lines:
            yield line

    # Conditionally patch out rich.markup.escape
    if not escape:
        rich_patch = mocker.patch("fw_cli.commands.gear.run.escape")
        rich_patch.side_effect = lambda x: x
    d_patch = mocker.patch("fw_cli.commands.gear.run.docker.from_env")
    d_patch.return_value.containers.create.return_value.logs.side_effect = logs
    res = cli.run(f"gear run {tmp_path}")
    assert res.exit_code == 0
    assert "test-log-1" in res.stdout
    assert "test-log-2" in res.stdout
    # If we are escaping with rich.markup.escape, the full output is printed,
    # otherwise, some text within the square brackets is removed since it's
    # interpreted as rich markup
    if escape:
        assert escaped in res.stdout
    else:
        assert escaped not in res.stdout


def test_gear_run_no_prepare(cli, _manifest, _config, tmp_path, mocker):
    mocker.patch("fw_cli.commands.gear.run.docker.from_env")
    res = cli.run(f"gear run {tmp_path}")
    assert "Running container" in res.stdout
