"""Main entrypoint."""
import logging
import platform
import subprocess
import sys
import traceback

from click import Group
from fw_logging import setup_logging
from typer import Option, Typer, echo
from typer.completion import show_callback as show_completion

from . import APP_VERSION, ENV_PREFIX, VERSION_BANNER
from .cmds.login import login, logout
from .cmds.ls import ls
from .cmds.todo import cp, export, import_
from .state import get_state
from .utils import Abort, Error, Exit

log = logging.getLogger(__name__)


class FWGroup(Group):
    """Command group with custom help formatting and error handling."""

    def get_help(self, ctx):
        """Add version banner when displaying the main help."""
        return f"{VERSION_BANNER}\n\n{super().get_help(ctx)}"

    def format_help_text(self, ctx, formatter):
        """Do not display the description on the main command."""

    def invoke(self, ctx):
        """Add error handling - log trace instead of printing."""
        try:
            super().invoke(ctx)
        # let click exceptions through - they are formatted before exiting
        # commands should raise an instance of these when handling errors
        except (Abort, Error, Exit):
            raise
        # TODO consider adding handlers for some errors (http 500, etc)
        # log unhandled errors and raise click exceptions from them
        except Exception as exc:
            msg = "".join(traceback.format_exception_only(type(exc), exc)).strip()
            log.error(f"Unhandled {msg}", exc_info=True)
            # TODO show trace when verbose?
            # TODO offer uploading last run log.tar.gz?
            raise Error(msg) from None


context_settings = dict(help_option_names=["-h", "--help"], max_content_width=100)
app = Typer(cls=FWGroup, context_settings=context_settings, add_completion=False)


def show_version(version_option: bool) -> None:
    """Display the CLI version and exit when using --version."""
    if not version_option:
        return
    echo(VERSION_BANNER)
    raise Exit()


# TODO cover after revisiting the installer / updater scripts
def update_cli(update_option: bool) -> None:  # pragma: no cover
    """Update the CLI using the install script in a subprocess."""
    if not update_option:
        return
    url = "https://gitlab.com/flywheel-io/tools/app/fw-cli/-/raw/master/install.sh"
    raise Exit(subprocess.call(f"curl {url} | bash -s", shell=True))


@app.callback()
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
        help="Enable logging to stderr",
    ),
    update: bool = Option(
        False,
        "--update",
        is_eager=True,
        callback=update_cli,
        show_default=False,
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
    log.info(f"Flywheel CLI {APP_VERSION} on {platform.platform()}")
    log.info(f"Command: {sys.argv}")


def add_command(func, **kwargs):
    """Register a CLI command."""
    app.command(context_settings=context_settings, **kwargs)(func)


add_command(login)
add_command(ls)
add_command(cp)
add_command(import_, name="import")
add_command(export)
add_command(logout)


if __name__ == "__main__":
    app(prog_name="fw")  # pragma: no cover
