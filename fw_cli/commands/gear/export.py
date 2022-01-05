"""Command to export gear from Flywheel instance to another."""
import typing as t
from contextlib import ExitStack
from pprint import pformat

from rich import print as rprint
from rich.console import Console
from rich.live import Live
from rich.prompt import Prompt
from typer import Argument, Option, prompt

from ...exceptions import Error
from ...state import get_core_client, get_state
from .availability import parse_to_handle
from .download import get_gear
from .upload import add_gear
from .utils import (
    attempt_to_correct_manifest,
    gear_dict_from_names_or_ids,
    gear_download_renderable,
    gear_table,
    split_gear_dict,
)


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

        Gear selection:
            You may specify gears by a single value, or a space separated list
            of any combination of <id> (gear id), <name> (gear name), or
            <name>:<version> (gear name and a specific version).

            For example, the command:

            `gear export 619542005c0c1baeeb68981a test-1 test-gear:0.1.0`

            Will export:
                * The gear with ID 619542005c0c1baeeb68981a
                * The gear with name `test-gear` @ version 0.1.0
                * Will present a list of `test-gear-1` versions from
                which the user can choose which version(s) to export as well.

            For each value in the list, if it's an <id> or a <name>:<version>
            only that gear will be downloaded.

            If only a <name> is specified, by default the most recent ENABLED
            version of that gear will be exported. If you want to export a
            different version pass in the flag `--all-versions` and a list of
            gears will be presented from which you can choose which to
            download.
    """
    state = get_state()
    gear_dict = gear_dict_from_names_or_ids(
        names_or_ids, state.fw, all_versions=all_versions, include_invalid=all_versions
    )
    if not gear_dict:
        rprint("No gears found. Exiting")
        return
    idx_list, needs_rendering = split_gear_dict(gear_dict)
    to_handle = None
    if needs_rendering:
        console = Console()
        to_render = {k: v for k, v in gear_dict.items() if k in needs_rendering}
        console.print(gear_table(to_render))
        to_handle = Prompt.ask(
            "Multiple versions found, please select which one(s) to export.",
            console=console,
        )
        idx_list.extend(parse_to_handle(to_handle))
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
    with ExitStack() as stack:
        progress_table, total_progress, gear_progress = None, None, None
        total = None
        if not state.debug:
            progress_table, total_progress, gear_progress = gear_download_renderable()
            stack.enter_context(Live(progress_table))
            total = total_progress.add_task("Total: ", total=num_gears)
        for idx in idx_list:
            g = gear_dict.get(idx)
            if not g:
                msg = f"Invalid gear number {idx}."
                if to_handle:
                    msg = f" Could not parse user input: {to_handle}"
                raise Error(msg)
            gear_doc = get_gear(
                state.fw, state.profile, g, progress=gear_progress, debug=state.debug
            )
            attempt_to_correct_manifest(gear_doc["gear"])
            gear_name = gear_doc["gear"]["name"] + ":" + gear_doc["gear"]["version"]
            rprint(
                f"[bold]({gear_name})[/] Uploading to {profile.name} "
                f"({fw.config.baseurl})"
            )
            add_gear(
                fw,
                profile,
                gear_doc["gear"]["custom"]["gear-builder"]["image"],
                gear_doc,
                report=False,
                debug=state.debug,
                progress=gear_progress,
            )
            if not state.debug:
                gear_progress.reset_tasks()  # type: ignore
                total_progress.update(total, advance=1)  # type: ignore
        return
