"""Gear availability module."""
import logging
import typing as t

from fw_core_client import ClientError, ServerError
from rich import print as rprint
from rich.prompt import Prompt
from typer import Argument, Option

from ...exceptions import Error
from ...state import get_state
from ...styles import green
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
            The specified gear version will be {action}d.  If more than one
            gear version is matched, a table will be rendered from which you
            can select which version(s) to be {action}d.

        Details:
            Gear Version
                This command will match a specific name, <name>:<version>, or
                id.  If you want to search for gears, consider using `gear
                list`
            Permission
                This command requires site_admin privilege.
        """


def gear_disable(
    name_or_id: str = Argument(
        ...,
        help="Specification for gear version(s) to disable",
    ),
) -> None:
    """Placeholder."""
    _change_availability(name_or_id, False)


gear_disable.__doc__ = availability_help("disable")


def gear_enable(
    name_or_id: str = Argument(
        ...,
        help="Specification for gear version(s) to enable",
    ),
) -> None:
    """Placeholder."""
    _change_availability(name_or_id, True)


gear_enable.__doc__ = availability_help("enable")


def _change_availability(name_or_id: str, enable) -> None:
    """Handle enable/disable."""
    # pylint: disable=too-many-locals
    state = get_state()
    if not state.profile.is_admin:
        raise Error("Must be site admin to use this command")
    names, ids = parse_gear_name_or_id([name_or_id])
    try:
        gear_dict = gears_dict(names, ids, state.fw)
    except (ClientError, ServerError) as exc:
        raise Error("Could not get list of gears") from exc
    method = "enable" if enable else "disable"
    if len(gear_dict) == 0:
        rprint("No gears found, nothing to do!  Exiting")
        return
    to_handle = None
    rprint(green("Found: "))
    rprint(gear_table(gear_dict))
    if len(gear_dict) > 1:
        to_handle = Prompt.ask(f"Enter the gear number(s) to {method}")
        if not to_handle:
            rprint("Nothing to do. Exiting")
            return
        idx_list = parse_to_handle(to_handle)
    else:
        idx_list = [0]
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
    rprint(green("Result: "))
    rprint(gear_table(gear_dict))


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
