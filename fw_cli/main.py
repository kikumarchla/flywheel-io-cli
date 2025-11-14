# ruff: noqa: PLC0415
"""Main CLI entrypoint for the top-level fw command."""

import logging
import platform
import sys
import tarfile
import time
import traceback
from argparse import ArgumentParser
from functools import partial
from pathlib import Path

import argcomplete
from rich import print as rprint

import fw_cli

from . import __version__
from .commands.admin import admin_command
from .commands.exports import export_command
from .commands.gear import gear_command
from .commands.imports import import_command
from .commands.job import job_command
from .commands.login import login_command, logout_command
from .commands.ls import ls_command
from .commands.update import update_command
from .commands.utils import utils_command
from .exceptions import Abort, Error, Exit
from .parser import CLI, DOCS_ARG, HELP_ARG, add_argument, eager_action
from .styles import cyan, red, yellow

log = logging.getLogger(__name__)
wrap_errors = True


def setup_global_state(args):
    """Setup logging and state after argument parsing."""
    from fw_logging import setup_logging

    from .state import (
        CONNECT_TIMEOUT,
        DEBUG,
        LOG_BACKUP_COUNT,
        LOG_MAX_BYTES,
        READ_TIMEOUT,
        SSL_VERIFY,
        get_state,
    )

    state = get_state()
    state.profile_name = args.profile
    # Use env var if CLI arg was not explicitly set (action store_true defaults to False)
    state.debug = args.debug or DEBUG()
    # Use env var if CLI arg was not provided (None means not provided)
    state.connect_timeout = args.connect_timeout or CONNECT_TIMEOUT()
    state.read_timeout = args.read_timeout or READ_TIMEOUT()
    state.ssl_verify = args.ssl_verify or SSL_VERIFY()
    state.container_client = args.container_client or "docker"

    log_opts = {"backup_count": LOG_BACKUP_COUNT(), "max_bytes": LOG_MAX_BYTES()}
    setup_logging_ = partial(setup_logging, level="DEBUG", **log_opts)

    if state.debug:
        setup_logging_(handler="stderr")
    else:
        state.log_file.parent.mkdir(parents=True, exist_ok=True)
        setup_logging_(handler="file", filename=state.log_file)

    log.info(f"Flywheel CLI {__version__} on {platform.platform()}")
    try:
        log.info(f"Logged in to {state.profile.format(no_colors=True)}")
    except Error:
        pass
    log.info(f"Command: {sys.argv}")
    log.info(f"Using container client {state.container_client}")


def show_version():
    """Print the version and exit."""
    rprint(f"Flywheel CLI (beta) {cyan(__version__)}")


def collect_logs(path: str | None):  # pragma: no cover
    """Collect logs to the specified directory."""
    from .state import get_state

    dst_dir = Path(path or "").resolve().absolute()
    if not dst_dir.is_dir():
        raise Error(f"Path {dst_dir} is not a directory")

    dst_file = dst_dir / f"fw-cli-logs-{time.time()}.tar.gz"
    rprint(f"Collecting logs to {dst_file}")
    logs_dir = get_state().app_dir / "logs"
    with tarfile.open(dst_file, "w:gz") as tar:
        tar.add(logs_dir, arcname=logs_dir.name)


def show_completion():  # pragma: no cover # noqa: PLR0912
    """Generate and print completion script for the current shell."""
    import os

    shell = None
    shell_env = os.environ.get("SHELL", "")
    if "bash" in shell_env:
        shell = "bash"
    elif "zsh" in shell_env:
        shell = "zsh"
    elif "fish" in shell_env:
        shell = "fish"

    # If SHELL env var didn't help, try shellingham
    if not shell:
        try:
            import shellingham

            shell_name, _ = shellingham.detect_shell()
            shell = shell_name
        except Exception:
            pass

    try:
        import subprocess

        if shell == "zsh":
            result = subprocess.run(
                ["register-python-argcomplete", "fw-beta"],
                check=False,
                capture_output=True,
                text=True,
            )
            if result.returncode == 0:
                print("autoload -U bashcompinit")
                print("bashcompinit")
                print(result.stdout)
            else:
                raise Error("Failed to generate zsh completion")
        elif shell == "bash":
            result = subprocess.run(
                ["register-python-argcomplete", "fw-beta"],
                check=False,
                capture_output=True,
                text=True,
            )
            if result.returncode == 0:
                print(result.stdout)
            else:
                raise Error("Failed to generate bash completion")
        elif shell == "fish":
            result = subprocess.run(
                ["register-python-argcomplete", "--shell", "fish", "fw-beta"],
                check=False,
                capture_output=True,
                text=True,
            )
            if result.returncode == 0:
                print(result.stdout)
            else:
                raise Error("Failed to generate fish completion")
        else:
            rprint(yellow("Could not detect your shell."))
            rprint("\nFor bash, run:")
            rprint("  fw-beta --completion >> ~/.bashrc")
            rprint("\nFor zsh, run:")
            rprint("  fw-beta --completion >> ~/.zshrc")
            rprint("\nFor fish, run:")
            rprint("  fw-beta --completion > ~/.config/fish/completions/fw-beta.fish")

    except ImportError:
        rprint(red("argcomplete is not installed."))
        rprint("Completion functionality is not available.")


global_parser = ArgumentParser(
    add_help=False, formatter_class=fw_cli.parser.FWHelpFormatter
)
# Create a group for global options
global_group = global_parser.add_argument_group("global options")

global_group.add_argument(
    "-P",
    "--profile",
    metavar="NAME",
    default="default",
    help="Login profile name to use",
)
global_group.add_argument(
    "-C",
    "--container-client",
    metavar="(docker|podman)",
    default=fw_cli.DEFAULT_CONTAINER_CLIENT,
    help=rf"Container client to use for gear related commands \[default: {fw_cli.DEFAULT_CONTAINER_CLIENT}]",
)
global_group.add_argument(
    "--connect-timeout",
    metavar="SEC",
    type=int,
    default=None,
    help=rf"Override default HTTP connect timeout seconds \[default: {fw_cli.DEFAULT_CONNECT_TIMEOUT}]",
)
global_group.add_argument(
    "--read-timeout",
    metavar="SEC",
    type=int,
    default=None,
    help=rf"Override default HTTP read timeout seconds \[default: {fw_cli.DEFAULT_READ_TIMEOUT}]",
)
global_group.add_argument(
    "--ssl-verify",
    metavar="PATH",
    default=None,
    help=rf"Use SSL CA cert file/dir or set to 'no' to disable validation \[default: {fw_cli.DEFAULT_SSL_VERIFY}]",
)
global_group.add_argument(
    "-D",
    "--debug",
    action="store_true",
    help="Enable debug logging",
)
global_group.add_argument(
    "--collect-logs",
    metavar="DIR",
    nargs="?",
    action=eager_action(collect_logs),
    help="Collect logs to a tarball to help diagnose issues [default: pwd]",
)


def create_parser():
    """Create the main argument parser."""
    # Parser for global arguments

    cli = CLI(prog="fw-beta")
    cli.add_argument(
        "-V",
        "--version",
        action=eager_action(show_version),
        nargs=0,
        help="Show the CLI version and exit",
    )
    cli.add_argument(
        "--completion",
        action=eager_action(show_completion),
        nargs=0,
        help="Show shell completion and exit",
    )
    # Add global arguments directly to the main parser
    cli.add(login_command)
    cli.add(import_command)
    cli.add(export_command)
    cli.add(gear_command)
    cli.add(job_command)
    cli.add(admin_command)
    cli.add(utils_command)
    cli.add(update_command)
    cli.add(logout_command)
    cli.add(ls_command)
    add_argument(cli, DOCS_ARG)
    add_argument(cli, HELP_ARG)
    argcomplete.autocomplete(cli)
    return cli


def main():  # noqa: PLR0912, PLR0915
    """Main entry point."""
    try:
        # NOTE: In order to get `global` options allowable in any position, we parse in two stages.
        # The first only knows the `global` options and consumes them from sys.argv, then we pass
        # the remaining args to the full parser.
        #
        # Additionally, in order to get the help formatter to show the `GLOBAL OPTIONS` section,
        # we have to use the `global_parser` defined above.
        parser = create_parser()
        global_opts, remaining = global_parser.parse_known_args()
        # print(global_opts, remaining)
        args = parser.parse_args(namespace=global_opts, args=remaining)
        # print(args)
        setup_global_state(args)
        if hasattr(args, "func"):
            args.func(args)
        else:  # pragma: no cover
            parser.print_help()
    except KeyboardInterrupt:
        sys.exit(130)  # pragma: no cover
    except Exception as exc:
        from fw_client import (
            ClientError,
            ConnectError,
            ServerError,
            TimeoutException,
            ValidationError,
        )

        if isinstance(exc, Exit):
            sys.exit(exc.exit_code)
        if isinstance(exc, Abort):  # pragma: no cover
            sys.exit(1)
        if isinstance(
            exc,
            (ClientError, ConnectError, ServerError, TimeoutException, ValidationError),
        ):
            exc_class = f"{exc.__class__.__module__}.{exc.__class__.__name__}"
            msg = f"{exc_class}: {exc}"
            log.error(msg)
            sys.stderr.write(f"Error: {msg}\n")
            sys.exit(1)
        if isinstance(exc, Error):
            sys.stderr.write(f"Error: {exc}\n")
            sys.exit(exc.exit_code)

        *trace, exc_str = traceback.format_exception(exc, limit=-1)
        trace_str = "".join(trace).strip().replace("call last", "call")
        msg = f"Unhandled {exc_str}{trace_str}"
        log.error(msg, exc_info=True)

        if wrap_errors:
            sys.stderr.write(f"Error: Unhandled {type(exc).__name__}: {exc}\n")
            sys.exit(1)
        raise  # pragma: no cover


def add_global_arguments(parser):
    """Add common global arguments to a parser."""


if __name__ == "__main__":
    main()  # pragma: no cover
