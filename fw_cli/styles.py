"""Styling shorthands."""
import typing as t
from collections import defaultdict
from functools import partial

from rich import get_console
from rich import print as rprint


def ansi(style: str, text: str) -> str:
    """Apply style on text."""
    return f"[{style}]{text}[/]"


def ansi_fn(style: str) -> t.Callable:
    """Return ansi partial with the given style."""
    return partial(ansi, style)


def status(status_: str) -> str:
    """Colorize status."""
    clrs: dict[str, str] = defaultdict(lambda: "yellow", success="green", failed="red")
    return ansi(clrs[status_.strip()], status_)


red = ansi_fn("red")
green = ansi_fn("green")
yellow = ansi_fn("yellow")
blue = ansi_fn("blue")
magenta = ansi_fn("magenta")
cyan = ansi_fn("cyan")

bold = ansi_fn("bold")
dim = ansi_fn("dim")
underline = ansi_fn("underline")


def header(text: str, thickness: int = 0):
    """Helper to write text with a header under it."""
    num = len(text)
    if thickness == 1:
        rprint(text)
        rprint("*" * num)
    elif thickness == 0:
        rprint(text)
        rprint("-" * num)
    else:  # pragma: no cover
        rprint(text)
        rprint("=" * num)


def to_ansi(text: str) -> str:
    """Convert rich styles to ansi."""
    # pylint: disable=protected-access
    console = get_console()
    segments = list(console.render_str(text).render(console))
    return console._render_buffer(segments)
