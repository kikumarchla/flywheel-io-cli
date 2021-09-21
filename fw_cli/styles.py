"""Styling shorthands."""
from functools import partial

from typer import style

red = partial(style, fg="red")
green = partial(style, fg="green")
yellow = partial(style, fg="yellow")
blue = partial(style, fg="blue")
magenta = partial(style, fg="magenta")
cyan = partial(style, fg="cyan")

bold = partial(style, bold=True)
underline = partial(style, underline=True)
reset = partial(style, reset=True)
