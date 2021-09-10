"""CLI utilities."""
import typing as t
from functools import partial

from click.exceptions import ClickException as Error
from typer import Abort, Exit, colors, style

__all__ = ["Abort", "Error", "Exit", "bold", "cyan"]

bold = partial(style, bold=True)
cyan = partial(style, fg=colors.CYAN)


def truncate(text: t.Union[str, None], max_length: int = 50) -> str:
    """Return text truncated to the specified length."""
    if not text:  # pragma: no cover
        return ""
    if len(text) > max_length:
        text = text[: max_length - 3].rstrip() + "..."
    return text
