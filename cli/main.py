"""Flywheel CLI."""
# pylint: disable=wrong-import-position
import os  # isort:skip
import sys  # isort:skip
from pathlib import Path  # isort:skip

if os.environ.get("FW_CLI_INSTALL_DIR"):  # pragma: no cover
    lib = Path(__file__).parent.parent
    vendor = lib / "vendor"
    sys.path.insert(0, lib.as_posix())
    sys.path.insert(0, vendor.as_posix())

import logging
import logging.config
import time
import typing as t

import typer
import typer.completion

from cli import __version__
from cli.base import App, Context
from cli.commands import auth, ls, update
from cli.config import load_config
from cli.errors import exception_handlers
from cli.log import configure_logging, rollover_logs
from cli.state import update_state

log = logging.getLogger(__name__)

app = App(name="fw", add_completion=False)


# Add commands
app.add_command(auth.login, name="login")
app.add_command(auth.logout, name="logout")
app.add_command(auth.status, name="status")
app.add_command(ls.command, name="ls")
app.add_command(update.command, name="update")


# Add exception handlers
for exception, handler in exception_handlers.items():
    app.add_exception_handler(exception, handler)


def version_callback(value: bool) -> None:
    """Display Flywheel CLI version."""
    if not value:
        return
    version = typer.style(__version__, fg=typer.colors.CYAN)
    typer.echo(f"Flywheel CLI version: {version}")
    raise typer.Exit()


@app.callback()
def callback(  # pylint: disable=unused-argument
    ctx: Context,
    no_interaction: bool = typer.Option(
        False,
        "-I",
        "--no-interaction",
        show_default=False,
        help="Run in non-interactive mode.",
    ),
    verbose: int = typer.Option(
        0,
        "-v",
        "--verbose",
        count=True,
        max=3,
        show_default=False,
        help="Increase the verbosity of messages.",
    ),
    version: t.Optional[bool] = typer.Option(  # pylint: disable=unused-argument
        None,
        "-V",
        "--version",
        callback=version_callback,
        is_eager=True,
        help="Display this application version.",
    ),
    show_completion: bool = typer.Option(
        None,
        "--completion",
        is_flag=True,
        callback=typer.completion.show_callback,
        expose_value=False,
        help="Show completion for the current shell.",
    ),
) -> None:
    """Flywheel command line interface."""
    update_state(ctx)


def main():
    """Main entrypoint of CLI.

    Configure logging and rollover existing logs and log some
    useful debug information before calling Typer App instance.
    """
    start = time.time()
    config = load_config()

    log_file = config.log_dir / "cli.log"
    rollover_logs(log_file, backup_count=config.log_backup_count)
    configure_logging(log_file)

    log.info(f"CLI version: {__version__}")
    log.info(f"CLI args: {sys.argv}")
    log.info(f"Platform: {sys.platform}")
    python_version = sys.version.replace("\n", " ")
    log.info(f"Python version: {python_version}")
    log.info(f"Python executable: {sys.executable}")

    try:
        app(prog_name="fw")
    except SystemExit as exc:
        log.info(f"CLI execution time: {time.time() - start}s")
        log.info(f"CLI exit code: {exc.code}")
        raise


if __name__ == "__main__":
    main()  # pragma: no cover
