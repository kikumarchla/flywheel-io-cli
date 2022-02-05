import logging
import typing as t
from pathlib import Path

from flywheel_gear_toolkit.utils.manifest import Manifest, ManifestValidationError
from fw_core_client import ClientError, ServerError
from rich import print as rprint
from rich.prompt import Prompt
from typer import Option

from ...exceptions import Error
from ...state import get_state
from ...styles import green, red
from .utils import gear_table, gears_dict, parse_gear_name_or_id

log = logging.getLogger(__name__)


def gear_options(
    enable: str = Option(
        "",
        "--enable",
        help="Enable matching gear(s) and exit. See `gear` option details",
        metavar="GEAR",
    ),
    disable: str = Option(
        "",
        "--disable",
        help="Disable matching gear(s) and exit. See `gear` option details",
        metavar="GEAR",
    ),
    version: str = Option(
        "",
        "--version",
        is_flag=False,
        flag_value="show",
        help="Show or update gear version in current directory and exit",
        metavar=r"\[version]",
    ),
    validate: bool = Option(
        False, "--validate", help="Validate gear manifest in current directory and exit"
    ),
) -> None:
    if enable or disable:
        if enable and disable:
            raise Error("Only one of `--enable` or `--disable` may be passed.")
        name_or_id = enable or disable
        _change_availability(name_or_id, bool(enable))
        return
    manifest_file = Path.cwd() / "manifest.json"
    manifest = None
    if manifest_file.exists() and manifest_file.is_file():
        try:
            manifest = Manifest(manifest=manifest_file)
        except ManifestValidationError:
            log.debug(f"Exception reading manifest at {manifest_file}", exc_info=True)
    if version:
        if not manifest:
            rprint(red(f"No gear manifest found in {Path.cwd()}. Exiting"))
            return
        if version == "show":
            rprint(f"Current version: {manifest.name}:{manifest.version}")
            return
        update_gear_version(manifest, version)
    if validate:
        if not manifest:
            rprint(red(f"No gear manifest found in {Path.cwd()}. Exiting"))
            return
        rprint(f"Validating manifest at {manifest_file}")
        manifest.validate()


# https://semver.org/#is-there-a-suggested-regular-expression-regex-to-check-a-semver-string
semver_re = (
    r"(?P<major>0|[1-9]\d*)\.(?P<minor>0|[1-9]\d*)\.(?P<patch>0|[1-9]\d*)"
    r"(?:-(?P<prerelease>(?:0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*)"
    r"(?:\.(?:0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*))*))?"
    r"(?:\+(?P<buildmetadata>[0-9a-zA-Z-]+(?:\.[0-9a-zA-Z-]+)*))?"
)

# Allow wrapped algorithms to be whatever
fw_semver_re = fr"^{semver_re}_.*$"


def update_gear_version(manifest: Manifest, version):
    pass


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
        rprint("No gears found, nothing to do! Exiting")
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
