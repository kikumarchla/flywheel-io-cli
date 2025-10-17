# ruff: noqa: PLC0415
"""Login and logout commands."""

import argparse
import getpass
import os

from .. import ENV_PREFIX
from ..parser import Command


def cmd_login(args):
    """Log in using a Flywheel API key.

    Examples:
      fw-beta login
      fw-beta login --status
    """
    from ..core.login import login

    # todo call login


def cmd_logout(args):
    """Log out and remove profile credentials."""
    from ..core.login import logout

    # todo call logout


login_command = Command(
    name="login",
    func=cmd_login,
    arguments=[
        {
            "names": ["--status"],
            "action": "store_true",
            "help": "Show the login status and exit",
        },
        {
            "names": ["--list"],
            "action": "store_true",
            "help": "List saved login profiles and exit",
        },
        {
            "names": ["--api-key"],
            "metavar": "KEY",
            "default": None,
            "help": argparse.SUPPRESS,
        },
    ],
)

logout_command = Command(
    name="logout",
    func=cmd_logout,
    arguments=[
        {
            "names": ["-a", "--all"],
            "action": "store_true",
            "help": "Log out from all saved profiles",
        },
    ],
)
