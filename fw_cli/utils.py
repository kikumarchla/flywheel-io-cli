"""CLI utilities."""
from functools import partial

from click.exceptions import Abort
from click.exceptions import ClickException as Error
from click.exceptions import Exit
from typer import colors, style

__all__ = ["Abort", "Error", "Exit", "bold", "cyan"]

bold = partial(style, bold=True)
cyan = partial(style, fg=colors.CYAN)
