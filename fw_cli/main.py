"""Main CLI entrypoint for the top-level fw command."""
import logging
import platform
import subprocess
import sys
import traceback

from click import ClickException, Parameter, Context, Option as ClickOption
from fw_core_client import errors
from fw_logging import setup_logging
from rich import print as rprint
import typing as t
from typer import Option
from typer.completion import show_callback as show_completion
from typer.core import TyperGroup

from . import ENV_PREFIX, __version__
from .commands.admin import admin
from .commands.export import export
from .commands.gear import gear
from .commands.job import job
from .commands.login import login, logout
from .commands.ls import ls
from .commands.todo import cp, import_
from .exceptions import Abort, Error, Exit
from .patch import FWTyper
from .state import get_state
from .styles import cyan, to_ansi

log = logging.getLogger(__name__)
banner = f"Flywheel CLI (beta) {cyan(__version__)}"

DOCS = "https://flywheel-io.gitlab.io/tools/app/cli/"


def show_version(version_option: bool) -> None:
    """Display the CLI version and exit when using --version."""
    if not version_option:
        return
    rprint(banner)
    raise Exit()


# TODO cover after revisiting the installer / updater scripts
def update_cli(update_option: bool) -> None:  # pragma: no cover
    """Update the CLI using the install script in a subprocess."""
    if not update_option:
        return
    # TODO switch to stable once new CLI is tagged
    url = "https://storage.googleapis.com/flywheel-dist/fw-cli/stable/install.sh"
    raise Exit(subprocess.call(f"curl {url} | bash", shell=True))

def docs(ctx: Context, param: Parameter, value: str) -> None:
    URL = f"{DOCS}/{ctx.command_path}"
    breakpoint()
    # open(URL) in browser


def global_options(  # pylint: disable=unused-argument, too-many-arguments
    profile: str = Option(
        "default",
        "--profile",
        metavar="NAME",
        envvar=f"{ENV_PREFIX}_PROFILE",
        show_envvar=False,
        show_default=False,
        help="Login profile name to use",
    ),
    debug: bool = Option(
        False,
        "--debug",
        envvar=f"{ENV_PREFIX}_DEBUG",
        show_envvar=False,
        show_default=False,
        hidden=True,
        help="Enable logging to stderr",
    ),
    docs: bool = Option(
        False,
        "--docs",
        callback=docs,
        show_envvar=False,
        show_default=False,
        help="Show command HTML docs",
    ),
    update: bool = Option(
        False,
        "--update",
        is_eager=True,
        callback=update_cli,
        show_default=False,
        hidden=True,
        help="Update the CLI and exit",
    ),
    completion: bool = Option(
        False,
        "--completion",
        is_eager=True,
        callback=show_completion,
        show_default=False,
        help="Show shell completion and exit",
    ),
    version: bool = Option(
        False,
        "-V",
        "--version",
        is_eager=True,
        callback=show_version,
        show_default=False,
        help="Show the CLI version and exit",
    ),
) -> None:
    """Setup logging and update the state with the global options."""
    # TODO make this so eager that it happens before version/update/completion
    state = get_state()
    state.profile_name = profile
    state.debug = debug
    if debug:
        setup_logging(level="DEBUG", handler="stderr")
    else:
        setup_logging(level="DEBUG", handler="file", filename=state.log_file)
        state.log_file.parent.mkdir(parents=True, exist_ok=True)
        if state.log_file.exists():
            for handler in logging.root.handlers:
                handler.doRollover()  # type: ignore
    log.info(f"Flywheel CLI {__version__} on {platform.platform()}")
    log.info(f"Command: {sys.argv}")


class FWGroup(TyperGroup):
    """Command group with custom help formatting and error handling."""

    def get_help(self, ctx):
        """Add version banner when displaying the main help."""
        return f"{to_ansi(banner)}\n\n{super().get_help(ctx)}"

    def format_help_text(self, ctx, formatter):
        """Do not display the description on the main command."""
        # by default this would print the global_options docstring

    def invoke(self, ctx):
        """Add error handling - log trace instead of printing."""
        try:
            super().invoke(ctx)
        # let click exceptions through - they are formatted before exiting
        # commands should raise an instance of these when handling errors
        except (Abort, ClickException, Exit):
            raise
        # log connection/server errors and re-raise for display
        except (errors.ConnectionError, errors.Timeout, errors.ServerError) as exc:
            msg = str(exc)
            log.error(msg)
            raise Error(msg) from None
        # log unhandled errors with trace and re-raise for display
        except Exception as exc:
            msg = "".join(traceback.format_exception_only(type(exc), exc)).strip()
            log.error(f"Unhandled {msg}", exc_info=True)
            # TODO show trace when verbose?
            # TODO offer uploading last run log.tar.gz?
            raise Error(msg) from None


fw = FWTyper(
    name="fw-beta",
    help="Flywheel Command Line Interface",
    cls=FWGroup,
    callback=global_options,
    add_completion=False,
)
fw.add_command(login)
fw.add_command(cp, hidden=True)
fw.add_command(ls)
fw.add_command(import_, name="import", hidden=True)
fw.add_command(export)
fw.add_command(gear)
fw.add_command(job)
fw.add_command(admin)
fw.add_command(logout)


if __name__ == "__main__":
    fw()  # pragma: no cover
