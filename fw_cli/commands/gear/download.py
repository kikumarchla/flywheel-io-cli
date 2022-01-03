"""Gear download module."""
import json
import logging
import typing as t
from pathlib import Path
from tempfile import gettempdir

import docker
from fw_core_client import CoreClient
from rich import print as rprint
from rich.console import Console
from rich.live import Live
from rich.progress import Progress
from rich.prompt import Prompt
from typer import Argument, Option

from ...exceptions import Error
from ...state import Profile, get_state
from .availability import parse_to_handle
from .utils import (
    attempt_to_correct_manifest,
    gear_dict_from_names_or_ids,
    gear_download_renderable,
    gear_table,
    render_docker_stream,
)

log = logging.getLogger(__name__)


def download_gears(
    names_or_ids: t.List[str] = Argument(
        ...,
        help=(
            "Space-separated list of gear(s) to download by name or id\n"
            "May also specify a specific gear version by including a `:` and\n"
            "version number, i.e. `my-gear:0.2.0`"
        ),
    ),
    destination: Path = Option(
        Path(gettempdir(), "gear/download"),
        "-d",
        "--destination",
        help="Directory to download gears into",
    ),
) -> None:
    """Download a gear or gears from a Flywheel instance by name or id."""
    # pylint: disable=too-many-locals
    state = get_state()
    gear_dict = gear_dict_from_names_or_ids(names_or_ids, state.fw)
    console = Console()
    console.print(gear_table(gear_dict))
    to_handle = Prompt.ask("Enter the gear number(s) to download", console=console)
    if not to_handle:
        rprint("Exiting")
        return
    idx_list = parse_to_handle(to_handle)
    num_gears = len(idx_list)
    progress_table, total_progress, gear_progress = gear_download_renderable()
    with Live(progress_table):
        total = total_progress.add_task("Total: ", total=num_gears)
        for idx in idx_list:
            gear_progress.reset_tasks()
            g = gear_dict.get(idx)
            if not g:
                raise Error(f"Could not parse {to_handle}")
            gear_doc = get_gear(state.fw, state.profile, g, gear_progress)
            attempt_to_correct_manifest(gear_doc["gear"])  # type: ignore
            gear_unique = f"{g['name']}_{g['version']}"
            gear_dir = destination / gear_unique
            gear_dir.mkdir(parents=True, exist_ok=True)
            with open(gear_dir / "manifest.json", "w", encoding="utf-8") as fp:
                json.dump(gear_doc["gear"], fp, indent=2)  # type: ignore
            total_progress.console.log(
                f"{gear_unique}: Gear downloaded to {gear_dir / 'manifest.json'}"
            )
            total_progress.update(total, advance=1)


def get_gear(
    fw: CoreClient,
    profile: Profile,
    gear: t.Dict,
    progress: Progress,
) -> dict:
    """Download a gear doc and image from Flywheel site."""
    gear_unique = f"{gear['name']}_{gear['version']}"
    progress.console.log(f"[bold]{gear_unique}[/]: Downloading manifest")
    domain = fw.config.baseurl.split("://")[1]  # type: ignore
    # Just let raise
    gear_doc = fw.get(f"/gears/{gear['id']}")
    d_client = docker.from_env()
    d_client.login(
        registry=f"{fw.config.baseurl}/v2",
        username=profile.id,
        password=profile.api_key,
    )
    progress.console.log(f"[bold]{gear_unique}[/]: Downloading image")
    pull_stream = d_client.api.pull(
        f"{domain}/{gear['name']}:{gear['version']}", stream=True, decode=True
    )
    render_docker_stream(
        pull_stream, progress_bar=progress, image_version=gear["version"]
    )
    progress.console.log(f"[bold]{gear_unique}[/]: Updating local tag")
    gear_doc.gear.setdefault("custom", {}).setdefault("gear-builder", {})[
        "image"
    ] = f"{domain}/{gear['name']}:{gear['version']}"
    return dict(gear_doc)
