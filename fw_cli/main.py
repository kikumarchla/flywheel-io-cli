"""Main CLI entrypoint for the top-level fw command."""

import argparse
import logging
import os
import platform
import sys
import tarfile
import time
import traceback
from functools import partial
from pathlib import Path

from . import __version__
from . import ENV_PREFIX
from .parser import CLI
import argcomplete

from .styles import cyan
from .commands.admin import admin_command
from .commands.exports import export_command
from .commands.gear import gear_command
from .commands.imports import import_command
from .commands.job import job_command
from .commands.login import login_command, logout_command
from .commands.ls import ls_command
from .commands.update import update_command

log = logging.getLogger(__name__)
wrap_errors = True


def parse_bool_env(value: str | None) -> bool:
    """Parse boolean environment variable.

    Accepts: '1', 'true', 'yes', 'on' (case-insensitive) as True
    Accepts: '0', 'false', 'no', 'off', None, '' as False
    """
    if not value:
        return False
    return value.lower() in ("1", "true", "yes", "on")


def setup_global_state(args):
    """Setup logging and state after argument parsing."""
    from fw_logging import setup_logging

    from .state import LOG_BACKUP_COUNT, LOG_MAX_BYTES, get_state

    state = get_state()
    state.profile_name = args.profile
    state.debug = getattr(args, "debug", False)
    state.connect_timeout = getattr(args, "connect_timeout", 10)
    state.read_timeout = getattr(args, "read_timeout", 30)
    state.ssl_verify = getattr(args, "ssl_verify", "")
    state.container_client = getattr(args, "container_client", "docker")

    log_opts = {"backup_count": LOG_BACKUP_COUNT, "max_bytes": LOG_MAX_BYTES}
    setup_logging_ = partial(setup_logging, level="DEBUG", **log_opts)

    if state.debug:
        setup_logging_(handler="stderr")
    else:
        state.log_file.parent.mkdir(parents=True, exist_ok=True)
        setup_logging_(handler="file", filename=state.log_file)

    log.info(f"Flywheel CLI {__version__} on {platform.platform()}")
    try:
        from .exceptions import Error

        log.info(f"Logged in to {state.profile.format(no_colors=True)}")
    except Error:
        pass
    log.info(f"Command: {sys.argv}")
    log.info(f"Using container client {state.container_client}")


class VersionAction(argparse.Action):
    """Custom action for --version flag."""

    def __call__(self, parser, namespace, values, option_string=None):
        from rich import print as rprint

        rprint(f"Flywheel CLI (beta) {cyan(__version__)}")
        parser.exit()


class CollectLogsAction(argparse.Action):  # pragma: no cover
    """Custom action for --collect-logs."""

    def __call__(self, parser, namespace, values, option_string=None):
        from rich import print as rprint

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


def show_completion():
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
        except:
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
                # Fallback
                print("autoload -U bashcompinit")
                print("bashcompinit")
                print('eval "$(register-python-argcomplete fw-beta)"')
        elif shell == "bash":
            import subprocess

            result = subprocess.run(
                ["register-python-argcomplete", "fw-beta"],
                check=False,
                capture_output=True,
                text=True,
            )
            if result.returncode == 0:
                print(result.stdout)
            else:
                print("""# bash completion for fw-beta
eval "$(register-python-argcomplete fw-beta)\"""")
        elif shell == "fish":
            import subprocess

            result = subprocess.run(
                ["register-python-argcomplete", "--shell", "fish", "fw-beta"],
                check=False,
                capture_output=True,
                text=True,
            )
            if result.returncode == 0:
                print(result.stdout)
            else:
                print("# fish completion for fw-beta")
                print(
                    "# Install with: fw-beta --completion > ~/.config/fish/completions/fw-beta.fish"
                )
        else:
            from rich import print as rprint

            rprint("[yellow]Could not detect your shell.[/yellow]")
            rprint("\nFor bash, run:")
            rprint("  [cyan]fw-beta --completion >> ~/.bashrc[/cyan]")
            rprint("\nFor zsh, run:")
            rprint("  [cyan]fw-beta --completion >> ~/.zshrc[/cyan]")
            rprint("\nFor fish, run:")
            rprint(
                "  [cyan]fw-beta --completion > ~/.config/fish/completions/fw-beta.fish[/cyan]"
            )

    except ImportError:
        from rich import print as rprint

        rprint("[red]argcomplete is not installed.[/red]")
        rprint("Completion functionality is not available.")


def create_parser():
    """Create the main argument parser."""
    cli = CLI(prog="fw-beta")

    add_global_arguments(cli, ENV_PREFIX)

    cli.add(login_command)
    cli.add(logout_command)
    cli.add(ls_command)
    cli.add(admin_command)
    cli.add(gear_command)
    cli.add(job_command)
    cli.add(update_command)
    cli.add(import_command)
    cli.add(export_command)

    argcomplete.autocomplete(cli)
    return cli


def main():
    """Main entry point."""
    try:
        if "--completion" in sys.argv:
            show_completion()
            sys.exit(0)

        if "--docs" in sys.argv:
            import subprocess
            import webbrowser
            from functools import partial

            from rich import print as rprint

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
        else:
            parser.print_help()

    except KeyboardInterrupt:
        sys.exit(130)
    except Exception as exc:
        from fw_client import (
            ClientError,
            ConnectError,
            ServerError,
            TimeoutException,
            ValidationError,
        )

        from .exceptions import Abort, Error, Exit

        if isinstance(exc, Exit):
            sys.exit(exc.exit_code)

        if isinstance(exc, Abort):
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
        raise


def add_global_arguments(parser, env_prefix: str = "FW"):
    """Add common global arguments to a parser."""
    parser.add_argument(
        "--profile",
        metavar="NAME",
        default=os.getenv(f"{env_prefix}_PROFILE", "default"),
        help="Login profile name to use",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        default=parse_bool_env(os.getenv(f"{env_prefix}_DEBUG")),
        help=argparse.SUPPRESS,
    )
    parser.add_argument(
        "-c",
        "--container-client",
        metavar="NAME",
        default=os.getenv(f"{env_prefix}_CONTAINER_CLIENT", "docker"),
        help=argparse.SUPPRESS,
    )
    parser.add_argument(
        "--connect-timeout",
        metavar="SEC",
        type=int,
        default=int(os.getenv(f"{env_prefix}_HTTP_CONNECT_TIMEOUT", "10")),
        help="Override default HTTP connect timeout seconds",
    )
    parser.add_argument(
        "--read-timeout",
        metavar="SEC",
        type=int,
        default=int(os.getenv(f"{env_prefix}_HTTP_READ_TIMEOUT", "30")),
        help="Override default HTTP read timeout seconds",
    )
    parser.add_argument(
        "--ssl-verify",
        metavar="PATH",
        default=os.getenv(f"{env_prefix}_SSL_VERIFY", ""),
        help="Use SSL CA cert file/dir or set to 'no' to disable validation",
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

    return parser


if __name__ == "__main__":
    main()
