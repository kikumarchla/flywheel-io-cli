"""Gear build module."""
import logging
import re
import typing as t
from collections import deque
from pathlib import Path

import docker
import typer
from docker.errors import APIError
from rich import print as rprint
from rich.console import Group
from rich.live import Live
from rich.panel import Panel
from rich.progress import BarColumn, Progress

from ...exceptions import Error
from ...state import get_state
from ...styles import green
from .utils import validate_manifest

log = logging.getLogger(__name__)

DOCKER_STEP_RE = re.compile(r"^Step (\d+)\/(\d+)")


def gear_build(  # pylint: disable=too-many-arguments
    directory: Path = typer.Argument(
        Path.cwd(), help="Directory to mount (optional, default=$PWD"
    ),
    rm: bool = typer.Option(True, help="Remove intermediate containers."),
    pull: bool = typer.Option(True, help="Download updates for FROM in Dockerfile."),
    cache: bool = typer.Option(True, help="Cache layers."),
    build_arg: t.Optional[t.List[str]] = typer.Option(
        None, help="<key>=<value> argument to pass to the container"
    ),
    update_env: bool = typer.Option(
        False,
        "-u",
        "--update-env",
        help="Update docker env in manifest.",
    ),
) -> None:
    """Build a gear container in the specified directory.

    Examples:
        `gear build --no-pull`
            Build the gear in the current director, but don't pull updates for
            `FROM` in the Dockerfule.

        `gear build --build-arg cmd=/bin/bash`
            Pass in a build arg to the docker build command.
    """
    state = get_state()
    # Validate args
    image, mount_dir, build_args = validate_args(directory, build_arg)
    # Build image
    rprint("Building docker image")
    im_id = handle_docker(
        image, mount_dir, build_args, pull=pull, rm=rm, cache=cache, debug=state.debug
    )
    rprint(green(f"Built image with id: {im_id}"))
    if update_env:
        pass


def validate_args(
    directory: Path, build_args: t.Optional[t.List[str]] = None
) -> t.Tuple[str, Path, t.Dict[str, str]]:
    """Helper function to validate arguments."""
    # Manifest must exist
    manifest = validate_manifest(directory)
    docker_file = directory / "Dockerfile"

    # Dockerfile must exist
    if not docker_file.exists():
        raise Error(
            f"Could not find Dockerfile."
            f" Please make sure there is a Dockerfile in {directory.resolve()}"
        )
    image_tag = ""
    manifest.validate()  # type: ignore
    image_tag = manifest.get_docker_image_name_tag()  # type: ignore

    build_args_dict = {}
    if build_args:
        for arg in build_args:
            key, val = arg.split("=")
            build_args_dict[key] = val

    return image_tag, directory, build_args_dict  # type: ignore


def handle_docker(  # pylint: disable=too-many-arguments
    image_tag: str,
    mount_dir: Path,
    build_args: t.Dict[str, str],
    pull: bool = True,
    rm: bool = True,
    cache: bool = True,
    debug: bool = False,
) -> str:
    """Handle docker image building."""
    client = docker.from_env()
    image_id = None
    try:
        # Need to use api.build since containers.build blocks until building
        # is complete.  This streams logs in time.
        stream = client.api.build(  # type: ignore
            path=str(mount_dir.resolve()),
            tag=image_tag,
            rm=rm,
            pull=pull,
            nocache=not cache,
            buildargs=build_args,
            decode=True,
        )
        # Print full logs in debug mode.
        if debug:
            for line in stream:
                if "stream" in line:
                    log.debug(line["stream"])
                elif "aux" in line:
                    if "ID" in line["aux"]:
                        image_id = line["aux"]["ID"]
        else:
            image_id = render_docker_build(stream)  # pragma: no cover
    except APIError as e:
        log.debug("Docker error building image", exc_info=True)
        raise Error(f"Unhandled exception building gear image: {e.explanation}") from e

    return image_id  # type: ignore


def render_docker_build(
    stream: t.Iterable[dict],
) -> t.Optional[str]:  # pragma: no cover
    """Render docker build stream with Progress."""
    progress = Progress(
        "[progress.description]{task.description}",
        BarColumn(),
        "[progress.percentage]{task.percentage:>3.0f}%",
    )
    layers = progress.add_task("Layer")
    # Deque to keep last 20 log entries
    curr_layer = "Layer"
    cur, tot = 0, 0
    logs = deque([""] * 20, maxlen=20)

    def generate_group():
        p1 = Panel(progress, title="Progress")
        p2 = Panel("\n".join(logs), title=curr_layer)
        return Group(p1, p2)

    image_id = None
    with Live(Panel(generate_group())) as live:
        for line in stream:
            log.debug(line)
            if msg := line.get("stream", "").strip("\r\n"):
                if match := DOCKER_STEP_RE.match(msg):
                    cur, tot = [int(grp) for grp in match.groups()]
                    curr_layer = msg
                    progress.update(
                        layers,
                        description=f"Layer {cur or '?'}/{tot or '?'}",
                        completed=int(cur),
                        total=int(tot),
                    )
                logs.append(msg)
                live.update(generate_group())
            elif aux_id := line.get("aux", {}).get("ID"):
                image_id = aux_id
            elif err := (line.get("errorDetail") or line.get("error")):
                raise Error(err)

    return image_id
