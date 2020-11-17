"""Test log utils."""
# pylint: disable=missing-function-docstring,unused-argument
from pathlib import Path

from cli.log import rollover_logs


def test_rollover_logs_one_digit(isolated_filesystem):
    log_dir = Path("logs")
    log_dir.mkdir()
    log_file = log_dir / "foo.bar.baz"

    for i in range(5, 0, -1):
        log_file.write_text(f"foo{i}")
        rollover_logs(log_file, backup_count=3)

    assert [f.read_text() for f in log_dir.iterdir()] == [
        "foo1",
        "foo2",
        "foo3",
    ]


def test_rollover_logs_more_digits(isolated_filesystem):
    log_dir = Path("logs")
    log_dir.mkdir()
    log_file = log_dir / "foo.bar.baz"
    log_file.write_text("foo")

    rollover_logs(log_file, backup_count=100)

    assert [f.name for f in log_dir.iterdir()] == ["foo001.bar.baz"]


def test_rollover_logs_single_backup(isolated_filesystem):
    log_dir = Path("logs")
    log_dir.mkdir()
    log_file = log_dir / "foo.bar"

    for i in range(3, 0, -1):
        log_file.write_text(f"foo{i}")
        rollover_logs(log_file, backup_count=1)

    assert [f.read_text() for f in log_dir.iterdir()] == ["foo1"]


def test_rollover_logs_zero_backup(isolated_filesystem):
    log_dir = Path("logs")
    log_dir.mkdir()
    log_file = log_dir / "foo.bar"
    log_file.write_text("foo")

    rollover_logs(log_file, backup_count=0)

    assert [f.name for f in log_dir.iterdir()] == ["foo.bar"]
