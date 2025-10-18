"""Common helpers for the commands."""

import re
import argparse


def validate_fail_fast(value: str) -> str:
    """Validate fail-fast format for argparse type parameter."""
    if not re.match(r"^(0|[1-9][0-9]*)%?$", value):
        raise argparse.ArgumentTypeError("Invalid number/percent")
    return value  # pragma: no cover


def validate_limit(value: str) -> int:
    """Validate limit is a positive integer for argparse type parameter."""
    try:
        limit = int(value)
    except ValueError:  # pragma: no cover
        raise argparse.ArgumentTypeError("Positive integer expected")

    if limit <= 0:
        raise argparse.ArgumentTypeError("Positive integer expected")
    return limit  # pragma: no cover


# Common argument definitions for reuse across commands
def project_arg(required: bool = True, help_suffix: str = "") -> dict:
    """Project argument definition."""
    return {
        "names": ["-p", "--project"],
        "required": required,
        "metavar": "PRJ",
        "help": f"Flywheel project{help_suffix}",
    }


def storage_arg(required: bool = True, help_suffix: str = "") -> dict:
    """Storage argument definition."""
    return {
        "names": ["-s", "--storage"],
        "required": required,
        "metavar": "ID",
        "help": f"Storage{help_suffix}",
    }


def snapshot_arg() -> dict:
    """Snapshot argument definition."""
    return {
        "names": ["--snapshot"],
        "metavar": "SNAPSHOT",
        "help": "Use a specific snapshot instead of creating one",
    }


def label_arg(default_text: str = "generated") -> dict:
    """Label argument definition."""
    return {
        "names": ["--label"],
        "metavar": "TXT",
        "help": rf"Label to assign  [default: {default_text}]",
    }


def description_arg() -> dict:
    """Description argument definition."""
    return {
        "names": ["--description"],
        "metavar": "TXT",
        "help": r"Description to assign",
    }


def level_arg(help_suffix: str = "") -> dict:
    """Level argument definition."""
    return {
        "names": ["-l", "--level"],
        "metavar": "LVL",
        "help": f"Flywheel container hierarchy level{help_suffix}",
    }


def include_arg(help_suffix: str = "") -> dict:
    """Include filter argument definition."""
    from .. import styles as s

    return {
        "names": ["-i", "--include"],
        "action": "append",
        "dest": "include",
        "metavar": "FILT",
        "help": rf"Include only files matching filter {s.cyan('FILT')}{help_suffix}",
    }


def exclude_arg(help_suffix: str = "") -> dict:
    """Exclude filter argument definition."""
    from .. import styles as s

    return {
        "names": ["-e", "--exclude"],
        "action": "append",
        "dest": "exclude",
        "metavar": "FILT",
        "help": rf"Exclude any files matching filter {s.cyan('FILT')}{help_suffix}",
    }


def rules_file_arg(operation: str = "rules") -> dict:
    """Rules file argument definition."""
    return {
        "names": ["--rules-file"],
        "metavar": "FILE",
        "help": f"Load {operation} from a YAML file",
    }


def fail_fast_arg() -> dict:
    """Fail-fast argument definition."""
    return {
        "names": ["--fail-fast"],
        "type": validate_fail_fast,
        "metavar": "N[%]",
        "help": "Stop processing after reaching a failure threshold",
    }


def limit_arg(help_text: str = None) -> dict:
    """Limit argument definition."""
    from .. import styles as s

    default_help = f"Process max {s.cyan('N')} files and skip the rest"
    return {
        "names": ["--limit"],
        "type": validate_limit,
        "metavar": "N",
        "help": help_text or default_help,
    }


def storage_override_arg() -> dict:
    """Storage override argument definition."""
    return {
        "names": ["--storage-config"],
        "dest": "storage_override",
        "metavar": "CFG",
        "help": r"Override default storage config \[inline YAML]",
    }


def page_limit_arg(default: int = 25) -> dict:
    """Page limit argument for list commands."""
    return {
        "names": ["--limit"],
        "type": int,
        "default": default,
        "metavar": "INT",
        "help": r"Page limit",
    }


# Schedule arguments
def cron_arg() -> dict:
    """Cron expression argument for schedules."""
    return {
        "names": ["--cron"],
        "metavar": "EXPR",
        "help": "Cron expression for the schedule",
    }


def start_arg() -> dict:
    """Start date argument for schedules."""
    return {
        "names": ["--start"],
        "metavar": "DATE",
        "help": "Start date for the schedule",
    }


def end_arg() -> dict:
    """End date argument for schedules."""
    return {
        "names": ["--end"],
        "metavar": "DATE",
        "help": "End date for the schedule",
    }


# Listing/pagination arguments
def after_id_arg() -> dict:
    """After ID argument for pagination."""
    return {
        "names": ["--after-id"],
        "metavar": "ID",
        "help": "Page token to show results after",
    }


def filter_arg() -> dict:
    """Filter argument for list commands."""
    return {
        "names": ["--filter"],
        "action": "append",
        "dest": "filters",
        "metavar": "EXPR",
        "help": "Filter results using expressions",
    }


def sort_arg() -> dict:
    """Sort argument for list commands."""
    return {
        "names": ["--sort"],
        "metavar": "FIELD",
        "help": "Sort results by the given field[:order]",
    }


def schedule_id_arg(help_suffix: str = "") -> dict:
    """Schedule ID argument definition."""
    return {
        "names": ["schedule_id"],
        "metavar": "SCHEDULE",
        "help": f"Schedule ID{help_suffix}",
    }
