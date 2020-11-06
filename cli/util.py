"""Utility functions."""
import functools
import re

import typer

text_green = functools.partial(typer.style, fg=typer.colors.GREEN)
text_red = functools.partial(typer.style, fg=typer.colors.RED)


def validate_api_key(api_key: str) -> None:
    """Validate the format of the api key.

    Raise assertion error if the format is wrong.
    """
    match = re.match(r"(?P<host>[^:]+)(:(?P<port>\d+))?:(?P<key>)", api_key)
    assert match, "Invalid api key format, expected in '<host>:<key>' format."
