"""Gear list module."""
from rich.console import Console
from typer import Option

from ...state import get_state
from .utils import gear_table, get_gears_by_filter


def list_gears(
    filter_: str = Option(
        "",
        "-f",
        "--filter",
        help="""Optional filter for gears, ex.

        * Search for gears named test: --filter gear.name=test
        * Search for gears uploaded in the last month:
            --filter created>2021-10-01
        * Combine the above two (with time control):
            --filter created>2021-10-01T00:00:00,gear.name=test
        """,
    ),
    limit: int = Option(100, "-l", "--limit", help="Number of gears to return"),
    all_versions: bool = Option(
        False, "-a", "--all-versions", help="Return all gear versions."
    ),
    disabled: bool = Option(
        False, "-d", "--disabled", help="Include disabled gears as well."
    ),
):
    """List installed gears with optional filters."""
    state = get_state()
    gear_dict = dict(
        enumerate(
            get_gears_by_filter(
                filter_,
                state.fw,
                limit=limit,
                all_versions=all_versions,
                include_invalid=disabled,
            )
        )
    )
    console = Console()
    console.print(gear_table(gear_dict))
