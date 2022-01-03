"""Command to export gear from Flywheel instance to another."""
import typing as t

from rich import print as rprint
from rich.live import Live
from typer import Argument, Option, prompt

from ...exceptions import Error
from ...state import get_core_client, get_state
from .download import get_gear
from .upload import add_gear
from .utils import (
    attempt_to_correct_manifest,
    gear_download_renderable,
    gears_dict,
    parse_gear_name_or_id,
)


def export_gear(  # pylint: disable=too-many-locals
    names_or_ids: t.List[str] = Argument(
        ...,
        help=(
            "Space-separated list of gear(s) to export by <name>:<version> id.\n"
            "You may also specify a gear name, and the most recent version \n"
            "of that gear will be selected unless --all-versions \n"
            "is specified"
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
        help="Export all versions of a gear.  Will ask for confirmation.",
    ),
) -> None:
    """Export gear(s) from one Flywheel site to another.

    Summary:

    Specify a gear or list of gears by id, or <name>:<version> (can also
    specify by <name> only), and a profile name for the destination site (
    must be logged in).

    Details:

    This command will download the docker image, and json manifest for each
    gear from a source site. Then it will modify the
    `.custom.gear-builder.image` tag in the manifest, retag the image, and
    upload to the destination site.
    """
    state = get_state()
    names, ids = parse_gear_name_or_id(names_or_ids)
    if all_versions:
        confirm = prompt("Really include all gear versions (y/N)?")
        confirm = confirm.lower().strip() if confirm else ""
        if confirm != "y" or confirm != "yes":
            rprint("Exiting")
            return
    profile = None
    for p in state.config.profiles:
        if p.name == dest:
            profile = p
    if not profile:
        raise Error(
            f"Could not find profile {dest}. " f"Please login using `--profile {dest}`"
        )
    gear_dict = gears_dict(
        names, ids, state.fw, **{"include_invalid": False, "all_versions": False}
    )
    num_gears = len(gear_dict)
    fw = get_core_client(api_key=profile.api_key)
    progress_table, total_progress, gear_progress = gear_download_renderable()
    with Live(progress_table):
        total = total_progress.add_task("Total: ", total=num_gears)
        for _, gear in gear_dict.items():
            gear_doc = get_gear(state.fw, state.profile, gear, gear_progress)
            gear_progress.reset_tasks()
            attempt_to_correct_manifest(gear_doc["gear"])
            add_gear(
                fw,
                profile,
                gear_doc["gear"]["custom"]["gear-builder"]["image"],
                gear_doc,
                report=False,
                progress=gear_progress,
            )
            gear_progress.reset_tasks()
            total_progress.update(total, advance=1)
