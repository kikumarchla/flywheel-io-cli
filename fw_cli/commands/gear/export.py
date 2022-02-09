"""Command to export gear from Flywheel instance to another."""
import json
import logging
import tempfile
import typing as t
from contextlib import ExitStack
from pathlib import Path

import docker
from fw_core_client import CoreClient
from rich import print as rprint
from rich.console import Console
from rich.prompt import Prompt
from typer import Argument, Exit, Option

from ...exceptions import Error
from ...state import Profile, State, get_core_client, get_state
from .common import parse_to_handle
from .upload import add_gear
from .utils import (
    ProgressWithHeader,
    attempt_to_correct_manifest,
    gear_dict_from_names_or_ids,
    gear_download_renderable,
    gear_table,
    render_docker_stream,
    split_gear_dict,
)

log = logging.getLogger(__name__)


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
        "",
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
    path: Path = Option(
        Path(tempfile.gettempdir(), "gear/download"),
        "-p",
        "--path",
        help="Directory to download gears into",
    ),
) -> None:
    """Export gear(s) from Flywheel to another site or local.

    Specify a gear or list of gears and an optional profile name for the
    destination site (must be logged in).

    Examples:
        `gear export 619542005c0c1baeeb68981a test-1`
            This will download
                * The gear with ID 619542005c0c1baeeb68981a
                * The latest version of `test-1`

        `gear export -a test-1 -d my-other-site`

            This will present a list of `test-1` versions from which you can
            choose which version(s) to export to destination site with profile
            `my-other-site`.
    """
    state = get_state()
    export = True
    fw, profile = None, None
    if not dest:
        export = False
    else:
        for p in state.config.profiles:
            if p.name == dest:
                profile = p
        if not profile:
            raise Error(
                f"Could not find profile {dest}. "
                f"Please login using `--profile {dest}`"
            )
        fw = get_core_client(api_key=profile.api_key)
    gear_dict, idx_list, to_handle_export = get_and_render_gears(
        state, names_or_ids, all_versions
    )
    num_gears = len(idx_list)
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
            assert g, f"Could not get gear at idx {export_idx}"
            gear_name = f"{g['name']}:{g['version']}"
            rprint(f"[bold]{gear_name}[/]: Exporting")
            gear_doc = get_gear(
                state.fw, state.profile, g, progress=gear_p, debug=state.debug
            )
            attempt_to_correct_manifest(gear_doc["gear"])
            if export:
                assert profile and fw, "Could not get destination profile."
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
            else:
                gear = gear_doc["gear"]
                gear_unique = f"{gear['name']}_{gear['version']}"
                gear_dir = path / gear_unique
                gear_dir.mkdir(parents=True, exist_ok=True)
                with open(gear_dir / "manifest.json", "w", encoding="utf-8") as fp:
                    json.dump(gear_doc["gear"], fp, indent=2)  # type: ignore
                gear_tag = f"{g['name']}:{g['version']}"
                rprint(
                    f"[bold]{gear_tag}[/]: Gear downloaded to "
                    f"{gear_dir / 'manifest.json'}"
                )
            if not state.debug:
                total_p.update(total, advance=1)  # type: ignore
        return


def get_gear(
    fw: CoreClient,
    profile: Profile,
    gear: t.Dict,
    progress: t.Optional[ProgressWithHeader] = None,
    debug: bool = False,
) -> dict:
    """Download a gear doc and image from Flywheel site.

    This function doesn't handle any FW api exceptions, or any docker
    exceptions.
    """
    if progress:
        progress.reset_tasks()
    gear_tag = f"{gear['name']}:{gear['version']}"

    def _print(msg):
        rprint(f"[bold]({gear_tag})[/bold] {msg}")

    _print("Downloading manifest")
    domain = fw.config.baseurl.split("://")[1]  # type: ignore
    gear_doc = fw.get(f"/gears/{gear['id']}")
    d_client = docker.from_env()
    d_client.login(
        registry=f"{fw.config.baseurl}/v2",
        username=profile.id,
        password=profile.api_key,
    )
    _print("Downloading image")
    pull_stream = d_client.api.pull(
        f"{domain}/{gear['name']}:{gear['version']}", stream=True, decode=True
    )
    if debug:
        for msg in pull_stream:
            log.debug(msg)
    else:
        render_docker_stream(
            pull_stream, progress_bar=progress, image_version=gear["version"]
        )
    _print("Updating local tag")
    gear_doc.gear.setdefault("custom", {}).setdefault("gear-builder", {})[
        "image"
    ] = f"{domain}/{gear['name']}:{gear['version']}"
    return dict(gear_doc)


def get_and_render_gears(
    state: State, names_or_ids: t.List[str], all_versions: bool
) -> t.Tuple[dict, list, t.Optional[str]]:
    """Helper to get and render gear table if necessary."""
    gear_dict = gear_dict_from_names_or_ids(
        names_or_ids, state.fw, all_versions=all_versions, include_invalid=all_versions
    )
    if not gear_dict:
        rprint("No gears found. Exiting")
        raise Exit()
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
    return gear_dict, idx_list, to_handle
