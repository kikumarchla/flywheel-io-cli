# ruff: noqa: PLC0415
"""Login and logout commands."""

import argparse

from ..parser import Command


def cmd_login(args):
    """Log in using a Flywheel API key.

    Examples:
      fw-beta login
      fw-beta login --status
    """
    from ..core.login import login, show_list, show_status

    # Handle --status flag
    if args.status:
        show_status()
        return

    # Handle --list flag
    if args.list:
        show_list()
        return

    # Perform login
    login(api_key=args.api_key)


def cmd_logout(args):
    """Log out and remove profile credentials."""
    from ..core.login import logout

    logout(all_=args.all)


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
