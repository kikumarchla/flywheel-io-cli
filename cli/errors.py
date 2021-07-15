"""Flywheel CLI errors and error handlers."""
import logging
import typing as t

import typer
from fw_http_client.errors import RequestException

from .base import Exit

log = logging.getLogger(__name__)


def assertion_error_handler(exc: AssertionError) -> None:
    """Handle any assertion error."""
    log.debug(exc, exc_info=True)
    typer.secho(f"ERROR: {exc}", fg=typer.colors.RED)
    raise typer.Exit(code=1)


def request_error_handler(exc: RequestException) -> None:
    """General requests error handler."""
    msg = str(exc)
    log.debug(msg, exc_info=True)
    typer.secho(f"ERROR: {msg}", fg=typer.colors.RED)
    raise typer.Exit(code=1)


def exit_error_handler(exc: Exit) -> None:
    """General exit error handler."""
    if exc.exit_code > 0 and exc.msg:  # type: ignore
        typer.secho(f"ERROR: {exc.msg}", fg=typer.colors.RED)
    elif exc.msg:
        typer.echo(exc.msg)
    raise exc


exception_handlers: t.Dict[t.Type[Exception], t.Callable] = {
    AssertionError: assertion_error_handler,
    RequestException: request_error_handler,
    Exit: exit_error_handler,
}
