"""Gear list module."""

from rich import print as rprint

from .. import utils
from ..state import get_state
from ..styles import yellow
from .utils import gear_table, get_gears_by_filter


def list_gears(  # noqa: PLR0913
    simple_filter: str,
    f_filter: str,
    limit: int,
    all_versions: bool,
    disabled: bool,
    output: str,
):
    """List installed gears with a simple or full filter."""
    state = get_state()
    filter_ = ""
    if simple_filter:
        filter_ = f"gear.name=~{simple_filter}"
        if f_filter:
            msg = f"Full filter {f_filter} overrides simple filter {simple_filter}"
            rprint(yellow(msg))
            filter_ = f_filter
    else:
        filter_ = f_filter
    gears = get_gears_by_filter(
        filter_,
        state.fw,
        limit=limit,
        all_versions=all_versions,
        include_invalid=disabled,
    )
    if output == utils.OutputFormat.text:
        utils.autopager(gear_table(dict(enumerate(gears))))
    elif output == utils.OutputFormat.yaml:
        utils.autopager(utils.format_yaml(gears))
    else:
        utils.autopager(utils.format_json(gears))
