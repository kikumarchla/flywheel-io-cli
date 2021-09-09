"""CLI utilities."""
from functools import partial

from click.exceptions import ClickException as Error
from typer import Abort, Exit, colors, style

__all__ = ["Abort", "Error", "Exit", "bold", "cyan"]

bold = partial(style, bold=True)
cyan = partial(style, fg=colors.CYAN)
