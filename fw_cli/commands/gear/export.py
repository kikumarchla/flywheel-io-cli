"""Command to export gear from Flywheel instance to another."""
import typing as t
from contextlib import ExitStack

from rich import print as rprint
from typer import Argument, Option

from ...exceptions import Error
from ...state import get_core_client, get_state
from .download import get_and_render_gears, get_gear
from .upload import add_gear
from .utils import attempt_to_correct_manifest, gear_download_renderable


def export_gear(  # pylint: disable=too-many-locals
    names_or_ids: t.List[str] = Argument(
        ...,
        help=(
            "Space-separated list of gear(s) to export by name or id\n"
            "May also specify a specific gear version by including a `:` and\n"
            "version number, i.e. `my-gear:0.2.0`\n, see Details->Gear "
            "selection on the main command help for details."
        ),
    ),
    dest: str = Option(
        ...,
        "-d",
        "--destination",
        help=("Destination profile for sites to which to export the gear(s)."),
    ),
    all_versions: bool = Option(
        False,
        "-a",
        "--all-versions",
        help="Show all versions of gears specified with just a <name>",
    ),
) -> None:
    """Export gear(s) from one Flywheel site to another.

    Summary:

    Specify a gear or list of gears and a profile name for the
    destination site (must be logged in).

    Details:
        Gear selection
            You may specify gears by a single value, or a space separated list
            of any combination of <id> (gear id), <name> (gear name), or
            <name>:<version> (gear name and a specific version).

            For each value in the list, if it's an <id> or a <name>:<version>
            only that gear will be downloaded.

            If only a <name> is specified, by default the most recent ENABLED
            version of that gear will be exported. If you want to export a
            different version pass in the flag `--all-versions` and a list of
            gears will be presented from which you can choose which to
            download.

    Examples:
        1.) `gear export 619542005c0c1baeeb68981a test-gear:0.1.0 test-1`

            Will export
                * The gear with ID 619542005c0c1baeeb68981a
                * The gear with name `test-gear` @ version 0.1.0
                * The latest version of `test-1`

        2.) `gear export -a test-1`

            Will present a list of `test-1` versions from which you can
            choose which version(s) to export.
    """
    state = get_state()
    gear_dict, idx_list, to_handle_export = get_and_render_gears(
        state, names_or_ids, all_versions
    )
    num_gears = len(idx_list)
    profile = None
    for p in state.config.profiles:
        if p.name == dest:
            profile = p
    if not profile:
        raise Error(
            f"Could not find profile {dest}. " f"Please login using `--profile {dest}`"
        )
    fw = get_core_client(api_key=profile.api_key)
    if not all(export_idx in gear_dict for export_idx in idx_list):
        msg = f"Invalid gear number {idx_list}"
        if to_handle_export:
            msg = f" Could not parse user input: {to_handle_export}"
        raise Error(msg)
    with ExitStack() as stack:
        rprint(f"Exporting {num_gears} gears")
        total_p, gear_p, total = gear_download_renderable(state, stack, num_gears)
        for export_idx in idx_list:
            if not state.debug:
                gear_p.reset_tasks()  # type: ignore
            g = gear_dict.get(export_idx)
            assert g
            gear_name = f"{g['name']}:{g['version']}"
            rprint(f"[bold]{gear_name}[/]: Exporting")
            gear_doc = get_gear(
                state.fw, state.profile, g, progress=gear_p, debug=state.debug
            )
            attempt_to_correct_manifest(gear_doc["gear"])
            rprint(
                f"[bold]({gear_name})[/] Uploading to {profile.name} "
                f"({fw.config.baseurl})"
            )
            add_gear(
                fw,
                profile,
                gear_doc["gear"]["custom"]["gear-builder"]["image"],
                gear_doc,
                debug=state.debug,
                progress=gear_p,
            )
            if not state.debug:
                total_p.update(total, advance=1)  # type: ignore
        return
