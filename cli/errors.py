"""Flywheel CLI errors and error handlers."""
import logging
import typing as t

import requests
import typer

log = logging.getLogger(__name__)


def requests_http_error_handler(  # pylint: disable=unused-argument
    ctx: typer.Context, exc: requests.HTTPError
) -> None:
    """General requests HTTPError handler."""
    if exc.response is not None and exc.response.status_code == 401:
        msg = "Authentication error."
    else:
        msg = "Unknown http error."
    log.debug(msg, exc_info=True)
    typer.secho(f"ERROR: {msg} Details: {exc}", fg=typer.colors.RED)
    raise typer.Exit(code=1)


def requests_connection_error_handler(  # pylint: disable=unused-argument
    ctx: typer.Context, exc: requests.ConnectionError
) -> None:
    """Handle ConntectionErrors."""
    msg = "Connection error."
    log.debug(msg, exc_info=True)
    typer.secho(f"ERROR: {msg} Details: {exc}", fg=typer.colors.RED)
    raise typer.Exit(code=1)


exception_handlers: t.Dict[t.Type[Exception], t.Callable] = {
    requests.HTTPError: requests_http_error_handler,
    requests.ConnectionError: requests_connection_error_handler,
}
