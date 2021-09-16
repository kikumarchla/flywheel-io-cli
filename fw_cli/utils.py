"""CLI utilities."""
import typing as t
from functools import partial
from itertools import chain, islice
from shutil import get_terminal_size

from click.exceptions import ClickException as Error
from typer import Abort, Exit, colors, echo, echo_via_pager, style

__all__ = ["Abort", "Error", "Exit", "bold", "cyan", "echo"]

bold = partial(style, bold=True)
under = partial(style, underline=True)
cyan = partial(style, fg=colors.CYAN)


def autopager(text: t.Union[str, t.Iterable[str]]) -> None:
    """Automatically use pager based on the terminal height."""
    if isinstance(text, str):
        text = (f"{line}\n" for line in text.split("\n"))
    term_height = get_terminal_size()[1]
    head = list(islice(text, term_height))
    if len(head) < term_height - 1:
        echo("".join(head))
    else:
        echo_via_pager(chain(head, text))  # pragma: no cover
