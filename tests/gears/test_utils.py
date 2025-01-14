import pytest

from fw_cli.commands.gear.utils import attempt_to_correct_manifest
from fw_cli.commands.gear.utils import run_cmd


@pytest.mark.parametrize(
    "in_dir,out_dir",
    [
        ({"capabilities": None}, {"capabilities": []}),
        ({"environment": None}, {"environment": {}}),
        ({"cite": None}, {"cite": ""}),
    ],
)
def test_attempt_to_correct_manifest(in_dir, out_dir):
    attempt_to_correct_manifest(in_dir)
    assert in_dir == out_dir


def test_cmd_does_not_exist():
    cmd = ["not_a_real_command, test, arg"]
    with pytest.raises(OSError, match=f"Command '{cmd[0]}' not found in system PATH"):
        run_cmd(cmd)