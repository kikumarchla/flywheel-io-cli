# ruff: noqa: PLC0415
"""List command."""

import argparse

from ..parser import Command


def ls(args):  # noqa: PLR0915
    """List files and containers in FW.

    Examples:
      fw-beta ls fw://group/Project
      fw-beta ls --all
    """
    from ..core.ls import ls

    ls(args.path, args.exhaustive)


ls_command = Command(
    name="ls",
    func=ls,
    help_text=argparse.SUPPRESS,
    arguments=[
        {
            "names": ["path"],
            "nargs": "?",
            "help": "Flywheel hierarchy path to list [optional]",
        },
        {
            "names": ["-a", "--all"],
            "dest": "exhaustive",
            "action": "store_true",
            "help": "Show all items using site admin role",
        },
    ],
)
