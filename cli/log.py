"""Flywheel CLI log utils."""
import logging.config
from pathlib import Path

from fw_logging import LoggingConfig, get_log_config


def configure_logging(log_file: Path) -> None:
    """Configure logging with filehandler."""
    log_file.parent.mkdir(parents=True, exist_ok=True)
    log_config = get_log_config(LoggingConfig(level="DEBUG", use_colors=False))
    log_config["handlers"]["default"] = {
        "formatter": "default",
        "class": "logging.FileHandler",
        "filename": log_file,
        "mode": "w",
    }
    logging.config.dictConfig(log_config)


def rollover_logs(*files: Path, backup_count: int = 5):
    """Backup the given files and rollover existing backups.

    Keeps only the given number of backups. Prepend suffix
    number with zeros if the backup count is more than one digit.

    Examples:
        - 2 backup:
            foo.bar -> foo1.bar -> foo2.bar
        - 20 backup:
            foo.bar -> foo01.bar -> foo02.bar
        - more suffixes:
            foo.bar.baz -> foo1.bar.baz
    """
    if not backup_count:
        return

    suffix = lambda i: f"{i}".zfill(len(str(backup_count)))

    for file in files:
        f_name = file.name.split(".", maxsplit=1)[0]

        for i in range(backup_count - 1, 0, -1):
            sfn = file.with_name("".join([f_name, suffix(i)] + file.suffixes))
            dfn = file.with_name("".join([f_name, suffix(i + 1)] + file.suffixes))

            if sfn.exists():
                if dfn.exists():
                    dfn.unlink()
                sfn.rename(dfn)

        if file.exists():
            dfn = file.with_name("".join([f_name, suffix(1)] + file.suffixes))
            if dfn.exists():
                dfn.unlink()
            file.rename(dfn)
