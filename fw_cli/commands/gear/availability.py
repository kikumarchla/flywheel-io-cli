"""Gear availability module."""
import logging
import typing as t

from fw_core_client import ClientError, ServerError
from rich import get_console
from rich import print as rprint
from rich.live import Live
from rich.prompt import Prompt
from typer import Argument, Option

from ...exceptions import Error
from ...state import get_state
from .utils import gear_table, gears_dict, parse_gear_name_or_id

log = logging.getLogger(__name__)

force_option: bool = Option(
    False,
    "-f",
    "--force",
    help=(
        "Force action (disable prompt). Assume that `names_or_ids` is a list "
        "of gear ids that are to be changed."
    ),
)


def gear_disable(
    names_or_ids: t.List[str] = Argument(
        ...,
        help=(
            "Space-separated list of gear(s) to disable by name or id\n"
            "May also specify a specific gear version by including a `:` and\n"
            "version number, i.e. `my-gear:0.2.0`"
        ),
    ),
    force=force_option,
) -> None:
    """Disable gear(s) by name or id, NOTE: Requires site_admin privilege.

    A table of matching gears will be displayed with gear numbers.  To confirm,
    enter in the gear number(s) you want to disable, i.e. "1,2", "1-4",
    "1,3,4-6"
    """
    _change_availability(names_or_ids, False, force)


def gear_enable(
    names_or_ids: t.List[str] = Argument(
        ...,
        help=(
            "Space-separated list of gear(s) to enable by name or id\n"
            "May also specify a specific gear version by including a `:` and\n"
            "version number, i.e. `my-gear:0.2.0`"
        ),
    ),
    force=force_option,
) -> None:
    """Enable gear(s) by name or id, NOTE: Requires site_admin privilege.

    A table of matching gears will be displayed with gear numbers.  To confirm,
    enter in the gear number(s) you want to disable, i.e. "1,2", "1-4",
    "1,3,4-6"
    """
    _change_availability(names_or_ids, True, force)


def _change_availability(names_or_ids: t.List[str], enable, force) -> None:
    """Handle enable/disable."""
    state = get_state()
    if state.yes:
        raise Error(
            "--yes option not supported in this command. "
            "Use --force to avoid prompt."
        )
    if not state.profile.is_admin:
        raise Error("Must be site admin to use this command")
    names, ids = parse_gear_name_or_id(names_or_ids)
    try:
        gear_dict = gears_dict(names, ids, state.fw)
    except (ClientError, ServerError) as exc:
        raise Error("Could not get list of gears") from exc
    console = get_console()
    console.print(gear_table(gear_dict))
    method = "enable" if enable else "disable"
    to_handle = None
    if force:
        if not ids:
            console.print("Nothing to do. Exiting")
            return
        idx_list = range(len(ids))
    else:
        to_handle = Prompt.ask(f"Enter the gear number(s) to {method}", console=console)
        if not to_handle:
            console.print("Nothing to do. Exiting")
            return
        idx_list = parse_to_handle(to_handle)
    console.print("Result: ")
    with Live(gear_table(gear_dict), console=console) as live:
        for idx in idx_list:
            try:
                g = gear_dict[idx]
            except KeyError as exc:
                raise Error(f"Could not parse {to_handle}") from exc
            if g["enabled"] == (not enable):
                try:
                    state.fw.post(f"/api/gears/{g['id']}/{method}")
                    g["enabled"] = enable
                except (ClientError, ServerError) as e:
                    raise Error(f"Could not {method} {g['name']}") from e
            live.update(gear_table(gear_dict))
    console.print("Success!")


def parse_to_handle(to_handle: str) -> t.List[int]:
    """Parse input of gears to handle."""
    to_return: t.List[int] = []
    if not to_handle:
        return to_return
    sections = [to_handle]
    try:
        if "," in to_handle:
            sections = to_handle.split(",")
        for section in sections:
            if "-" in section:
                from_, to = section.split("-")
                take_range = list(range(int(from_), int(to) + 1))
            else:
                take_range = [int(section)]
            for val in take_range:
                to_return.append(val)
    except (IndexError, ValueError) as exc:
        raise Error(f"Could not parse {to_handle}: {exc.args}") from exc
    return to_return
