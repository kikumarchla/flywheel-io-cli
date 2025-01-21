import pytest

from fw_cli.commands.gear.utils import attempt_to_correct_manifest, run_cmd
from fw_cli.exceptions import Error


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


def test_run_cmd_missing():
    cmd = ["missing", "test"]
    with pytest.raises(Error, match=f"Missing required command {cmd[0]!r}"):
        run_cmd(cmd)
