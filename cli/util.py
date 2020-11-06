"""Utility functions."""
import functools
import re
import typing as t

import typer

text_blue = functools.partial(typer.style, fg=typer.colors.BLUE)
text_green = functools.partial(typer.style, fg=typer.colors.GREEN)
text_red = functools.partial(typer.style, fg=typer.colors.RED)
text_yellow = functools.partial(typer.style, fg=typer.colors.YELLOW)


def validate_api_key(api_key: str) -> None:
    """Validate the format of the api key.

    Raise assertion error if the format is wrong.
    """
    match = re.match(r"(?P<host>[^:]+)(:(?P<port>\d+))?:(?P<key>)", api_key)
    assert match, "Invalid api key format, expected in '<host>:<key>' format."


def hrsize(size: int) -> t.Tuple[str, str]:
    """Return human-readable file size for given number of bytes."""
    decimals, unit = 0, "B"
    for unit in "BKMGTPEZY":
        decimals = 0 if unit == "B" or round(size) > 9 else 1
        if round(size) < 100 or unit == "Y":
            break
        size /= 1024  # type: ignore
    return f"{size:.{decimals}f}", unit
