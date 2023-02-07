"""Main CLI entrypoint for the top-level fw command."""
import logging
import platform
import sys
import traceback
from typing import Optional

from click import ClickException
from fw_client import errors
from fw_logging import setup_logging
from rich import print as rprint
from typer import Option
from typer.completion import show_callback as show_completion

from . import ENV_PREFIX, __version__
from .commands.admin import admin
from .commands.export import export
from .commands.gear import gear
from .commands.import_ import import_
from .commands.job import job
from .commands.login import login, logout
from .commands.ls import ls
from .commands.todo import cp
from .commands.update import update
from .exceptions import Abort, Error, Exit
from .patch import FWGroup, FWTyper
from .state import get_state
from .styles import cyan, to_ansi

log = logging.getLogger(__name__)
banner = f"Flywheel CLI (beta) {cyan(__version__)}"


def show_version(version_option: bool) -> None:
    """Display the CLI version and exit when using --version."""
    if not version_option:
        return
    rprint(banner)
    raise Exit()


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
    container_client: Optional[str] = Option(
        None,
        "-c",
        "--container-client",
        envvar=f"{ENV_PREFIX}_CONTAINER_CLIENT",
        help="Override default container client.",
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
    if container_client:
        state.container_client = container_client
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
    log.debug(f"Using container client {state.container_client}")


class FWRoot(FWGroup):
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
            *trace, exc_str = traceback.format_exception(exc, limit=-1)
            trace_str = "".join(trace).strip().replace("call last", "call")
            msg = f"Unhandled {exc_str}{trace_str}"
            log.error(msg, exc_info=True)
            # TODO show trace when verbose?
            # TODO offer uploading last run log.tar.gz?
            raise Error(msg) from None


fw = FWTyper(
    name="fw-beta",
    help="Flywheel Command Line Interface",
    cls=FWRoot,
    callback=global_options,
    add_completion=False,
)
fw.add_command(login)
fw.add_command(cp, hidden=True)
fw.add_command(ls)
fw.add_command(import_, name="import", hidden=True)  # TODO uncomment once ready
fw.add_command(import_, name="imports", alias_of="import")
fw.add_command(export)
fw.add_command(export, name="exports", alias_of="export")
fw.add_command(gear)
fw.add_command(job)
fw.add_command(admin)
fw.add_command(update)
fw.add_command(logout)


if __name__ == "__main__":
    fw(prog_name="fw-beta")  # pragma: no cover
