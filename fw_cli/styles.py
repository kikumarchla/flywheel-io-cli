"""Styling shorthands."""
from functools import partial

from typer import echo, style

red = partial(style, fg="red")
green = partial(style, fg="green")
yellow = partial(style, fg="yellow")
blue = partial(style, fg="blue")
magenta = partial(style, fg="magenta")
cyan = partial(style, fg="cyan")

bold = partial(style, bold=True)
underline = partial(style, underline=True)
reset = partial(style, reset=True)


def header(text: str, thickness: int = 0):
    """Helper to write text with a header under it."""
    num = len(text)
    if thickness == 1:
        echo(text)
        echo("*" * num)
    elif thickness == 0:
        echo(text)
        echo("-" * num)
    else:  # pragma: no cover
        echo(text)
        echo("=" * num)
