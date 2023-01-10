import json
import subprocess

import pytest

from fw_cli.containers import (
    ContainerException,
    DockerClient,
    get_container_client,
    run,
)
from fw_cli.state import get_state


@pytest.fixture
def process_res():
    def _gen(stdout=b"", stderr=b"", r_code=0):
        return subprocess.CompletedProcess([], r_code, stdout, stderr)

    return _gen


@pytest.fixture
def json_res(process_res):
    def _gen(json_result):
        out = bytes(json.dumps(json_result), encoding="utf-8")
        return process_res(out)

    return _gen


def test_set_container_client(cli):
    res = cli.run("--debug --container-client docker login --list")
    assert res.exit_code == 0
    assert "Using container client docker" in res.stderr


@pytest.mark.parametrize("type_, exp", [("docker", DockerClient)])
def test_get_container_client(type_, exp):
    state = get_state()
    state.container_client = type_
    assert isinstance(get_container_client(), exp)


def test_get_container_client_not_implemented():
    state = get_state()
    state.container_client = "test"
    with pytest.raises(NotImplementedError):
        _ = get_container_client()


def test_run_success(mocker, tmp_path):
    run_mock = mocker.patch("fw_cli.containers.sp.run")
    run_mock.return_value.returncode = 0
    res = run(["test", "test1"], in_="asdf", env={"a": "b"}, cwd=tmp_path)
    run_mock.assert_called_once_with(
        ["test", "test1"],
        input="asdf",
        env={"a": "b"},
        cwd=tmp_path,
        capture_output=False,
        check=False,
    )
    assert res == run_mock.return_value


def test_run_raises(mocker, tmp_path):
    run_mock = mocker.patch("fw_cli.containers.sp.run")
    run_mock.return_value.returncode = 1
    with pytest.raises(ContainerException):
        run(["test", "test1"], capture=True, cwd=tmp_path)
    run_mock.assert_called_once_with(
        ["test", "test1"],
        input=None,
        env=None,
        cwd=tmp_path,
        capture_output=True,
        check=False,
    )


##### Docker tests


def test_docker_build(tmp_path, mocker):
    run = mocker.patch("fw_cli.containers.run")
    tag = "test:0.1"
    buildargs = {"test": "test1"}

    c = DockerClient()
    c.build(str(tmp_path), tag, rm=True, pull=True, cache=True, buildargs=buildargs)
    call = " ".join(run.call_args[0][0])
    assert call.startswith("docker build")
    assert "--pull" in call
    assert "--rm" in call
    assert f"-t {tag}" in call
    assert "--build-arg=test=test1" in call
    assert str(tmp_path) in call


def test_docker_run(mocker):
    run = mocker.patch("fw_cli.containers.run")
    image = "test:0.1.0"
    entry = "/bin/bash -c python -m pdb run.py"
    volumes = ["/test:/test"]
    env = {"PATH": "/test"}

    c = DockerClient()
    c.run(
        image,
        entrypoint=entry,
        interactive=True,
        volumes=volumes,
        env=env,
        capture=True,
    )

    call = " ".join(run.call_args[0][0])
    assert run.call_args[1]["capture"]
    assert call.startswith("docker run")
    assert "--rm" in call
    assert "-it" in call
    assert "--entrypoint /bin/bash" in call
    assert "-c python -m pdb run.py" in call
    assert "-e PATH='/test'" in call
    assert image in call


@pytest.mark.parametrize(
    "res,exp_out",
    [
        ([{"Id": 1}], {"Id": 1}),
        ([], None),
        ([{"Id": 1}, {"Id": 2}], {"Id": 1}),
    ],
)
def test_docker_inspect(mocker, json_res, res, exp_out):
    run = mocker.patch("fw_cli.containers.run")
    run.return_value = json_res(res)
    c = DockerClient()
    out = c.inspect("")
    assert out == exp_out


def test_docker_inspect_no_obj(mocker):
    run = mocker.patch("fw_cli.containers.run")
    run.side_effect = ContainerException([], r_code=1, err="Error: No such object")
    c = DockerClient()
    res = c.inspect("")
    assert res is None


def test_docker_inspect_other_error(mocker):
    run = mocker.patch("fw_cli.containers.run")
    run.side_effect = ContainerException([], r_code=1, err="test")
    c = DockerClient()
    with pytest.raises(ContainerException):
        _ = c.inspect("")


def test_docker_tag(mocker, json_res):
    run = mocker.patch("fw_cli.containers.run")
    run.side_effect = [
        None,  # Tag
        json_res([{"Id": 1}]),  # Inspect
    ]
    image = "test:0.1.0"
    target = "other-test:0.1.0"
    c = DockerClient()
    res = c.tag(image, target)
    assert res
    assert res["Id"] == 1


def test_docker_pull(mocker):
    run = mocker.patch("fw_cli.containers.run")
    c = DockerClient()
    c.pull("test")

    login, pull = [" ".join(call[0][0]) for call in run.call_args_list]
    assert login.startswith("docker login")
    assert pull == "docker pull test"


@pytest.mark.parametrize(
    "inspect_res, exp",
    [
        ("", ""),
        # No repo digest, return empty digest
        ({"Id": 1}, ""),
        # No repo digest matches image name
        ({"Id": 1, "RepoDigests": ["test.flywheel.io/tester@sha256:aefb1"]}, ""),
        # Repo digest matches name
        (
            {"Id": 1, "RepoDigests": ["test.flywheel.io/test@sha256:aefb1"]},
            "sha256:aefb1",
        ),
    ],
)
def test_docker_push(mocker, json_res, inspect_res, exp):
    run = mocker.patch("fw_cli.containers.run")
    run.side_effect = [
        None,
        None,
        json_res([inspect_res]) if inspect_res else json_res([]),
    ]
    c = DockerClient()
    res = c.push("test.flywheel.io/test")
    assert res == exp

    login, push, inspect = [" ".join(call[0][0]) for call in run.call_args_list]
    assert login.startswith("docker login")
    assert push == "docker push test.flywheel.io/test"
    assert inspect == "docker inspect test.flywheel.io/test"


def test_login(mocker):
    state = get_state()
    run = mocker.patch("fw_cli.containers.run")
    c = DockerClient()
    c.login()

    call = " ".join(run.call_args[0][0])
    domain = state.fw.config.baseurl.split("://")[1]  # type: ignore
    assert call.startswith("docker login")
    assert domain in call
    assert f"-u {state.profile.id}" in call
    assert f"-p {state.profile.api_key}" in call
