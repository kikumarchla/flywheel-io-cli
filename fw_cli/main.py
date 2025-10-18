# ruff: noqa: PLC0415
"""Main CLI entrypoint for the top-level fw command."""

import argparse
import logging
import platform
import sys
import tarfile
import time
import traceback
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
from .exceptions import Abort, Error, Exit
from .parser import CLI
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


class VersionAction(argparse.Action):
    """Custom action for --version flag."""

    def __call__(self, parser, namespace, values, option_string=None):
        """Print the version and exit."""
        rprint(f"Flywheel CLI (beta) {cyan(__version__)}")
        parser.exit()


class CollectLogsAction(argparse.Action):  # pragma: no cover
    """Custom action for --collect-logs."""

    def __call__(self, parser, namespace, values, option_string=None):
        """Collect logs to the specified directory."""
        from .state import get_state

        dst_dir = Path(values).resolve().absolute()
        if not dst_dir.is_dir():
            parser.error(f"Path {dst_dir} is not a directory")

        path = dst_dir / f"fw-cli-logs-{time.time()}.tar.gz"
        rprint(f"Collecting logs to {path}")
        logs_dir = get_state().app_dir / "logs"
        with tarfile.open(path, "w:gz") as tar:
            tar.add(logs_dir, arcname=logs_dir.name)
        parser.exit()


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


def create_parser():
    """Create the main argument parser."""
    cli = CLI(prog="fw-beta")
    add_global_arguments(cli)
    cli.add(login_command)
    cli.add(import_command)
    cli.add(export_command)
    cli.add(gear_command)
    cli.add(job_command)
    cli.add(admin_command)
    cli.add(update_command)
    cli.add(logout_command)
    cli.add(ls_command)
    argcomplete.autocomplete(cli)
    return cli


def main():  # noqa: PLR0912, PLR0915
    """Main entry point."""
    try:
        if "--completion" in sys.argv:  # pragma: no cover
            show_completion()
            sys.exit(0)

        if "--docs" in sys.argv:
            import subprocess
            import webbrowser
            from functools import partial

            # Build command path from sys.argv
            cmd_parts = ["fw-beta"]
            for arg in sys.argv[1:]:
                if arg.startswith("-"):
                    break  # Stop at first flag
                cmd_parts.append(arg)

            docs_url = "https://flywheel-io.gitlab.io/tools/app/cli"
            url = f"{docs_url}/{'/'.join(cmd_parts)}"
            rprint(f"Opening docs in your browser: {url}")

            # Hide browser logs in the terminal
            popen, devnull = subprocess.Popen, subprocess.DEVNULL
            subprocess.Popen = partial(popen, stdout=devnull, stderr=devnull)
            webbrowser.open(url)
            sys.exit(0)

        parser = create_parser()
        args = parser.parse_args()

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
    parser.add_argument(
        "--profile",
        metavar="NAME",
        default="default",
        help="Login profile name to use",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help=argparse.SUPPRESS,
    )
    parser.add_argument(
        "-c",
        "--container-client",
        metavar="NAME",
        default=fw_cli.DEFAULT_CONTAINER_CLIENT,
        help=argparse.SUPPRESS,
    )
    parser.add_argument(
        "--connect-timeout",
        metavar="SEC",
        type=int,
        default=None,
        help=rf"Override default HTTP connect timeout seconds \[default: {fw_cli.DEFAULT_CONNECT_TIMEOUT}]",
    )
    parser.add_argument(
        "--read-timeout",
        metavar="SEC",
        type=int,
        default=None,
        help=rf"Override default HTTP read timeout seconds \[default: {fw_cli.DEFAULT_READ_TIMEOUT}]",
    )
    parser.add_argument(
        "--ssl-verify",
        metavar="PATH",
        default=None,
        help=rf"Use SSL CA cert file/dir or set to 'no' to disable validation \[default: {fw_cli.DEFAULT_SSL_VERIFY}]",
    )
    parser.add_argument(
        "-V",
        "--version",
        action=VersionAction,
        nargs=0,
        help="Show the CLI version and exit",
    )
    parser.add_argument(
        "--completion",
        action="store_true",
        help="Show shell completion and exit",
    )
    parser.add_argument(
        "--collect-logs",
        metavar="DIR",
        action=CollectLogsAction,
        help="Collect logs to a tarball to help diagnose issues [default: pwd]",
    )
    parser.add_argument(
        "--docs",
        action="store_true",
        help="Show HTML docs for command",
    )
    parser.add_argument(
        "-h",
        "--help",
        action="help",
        help="show this help message and exit",
    )


if __name__ == "__main__":
    main()  # pragma: no cover
