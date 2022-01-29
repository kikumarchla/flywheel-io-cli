"""Gear availability module."""
import logging
import typing as t

from fw_core_client import ClientError, ServerError
from rich import get_console
from rich.live import Live
from rich.prompt import Prompt
from typer import Argument, Option

from ...exceptions import Error
from ...state import get_state
from .utils import gear_table, gears_dict, parse_gear_name_or_id

log = logging.getLogger(__name__)

force_option = Option(
    False,
    "-f",
    "--force",
    help=(
        "Force action (disable prompt). Assume that `names_or_ids` is a list "
        "of gear ids that are to be changed."
    ),
    metavar=None,
)


def availability_help(action):
    """Helper to return help text for availability fns."""
    return f"""{action.capitalize()} gear(s) by name or id.

        Summary:
            A table of matching gears will be displayed with gear numbers.  To
            confirm, enter in the gear number(s) you want to {action}, i.e. "1,2",
            "1-4", "1,3,4-6"

            To avoid interaction (i.e. prompting for numbers to {action}), pass in a
            list of IDs for `names_or_ids` and specify the `force` option, e.g.
                `gear {action} -f 61ea6ceb97c109b8cb215965 61ea6ceb97c109b8cb215965`

            You can find IDs to disable via `gear list`

        Notes:
            Searching
                This command will not search for gears, it will only match a
                specific name, name+version, or id.  If you want to search for
                gears, consider using `gear list`
            Permission
                This command requires site_admin privilege.
        """


def gear_disable(
    names_or_ids: t.List[str] = Argument(
        ...,
        help=(
            "Space-separated list of gear(s) to disable by name or id\n"
            "May also specify a specific gear version by including a `:` and\n"
            "version number, i.e. `my-gear:0.2.0`"
        ),
    ),
    force: bool = force_option,
) -> None:
    """Placeholder."""
    _change_availability(names_or_ids, False, force)


gear_disable.__doc__ = availability_help("disable")


def gear_enable(
    names_or_ids: t.List[str] = Argument(
        ...,
        help=(
            "Space-separated list of gear(s) to enable by name or id\n"
            "May also specify a specific gear version by including a `:` and\n"
            "version number, i.e. `my-gear:0.2.0`"
        ),
    ),
    force: bool = force_option,
) -> None:
    """Placeholder."""
    _change_availability(names_or_ids, True, force)


gear_enable.__doc__ = availability_help("enable")


def _change_availability(names_or_ids: t.List[str], enable, force) -> None:
    """Handle enable/disable."""
    # pylint: disable=too-many-locals
    state = get_state()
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
        idx_list = list(range(len(ids)))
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
