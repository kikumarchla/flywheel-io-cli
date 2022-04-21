"""Gear build module."""
import json
import logging
import os
import re
import typing as t
from collections import deque
from pathlib import Path

import docker
import typer
from docker.errors import APIError
from docker.types.daemon import CancellableStream
from flywheel_gear_toolkit.utils.manifest import Manifest
from rich import print as rprint
from rich.console import Group
from rich.live import Live
from rich.panel import Panel
from rich.progress import BarColumn, Progress

from ...exceptions import Error
from ...state import State, get_state
from ...styles import green, yellow
from .utils import validate_manifest

log = logging.getLogger(__name__)

DOCKER_STEP_RE = re.compile(r"^Step (\d+)\/(\d+)")
IGNORE: t.Set[str] = {"TERM", "HOSTNAME", "HOME", "LSCOLORS"}


def gear_build(  # pylint: disable=too-many-arguments,too-many-locals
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
        True, help="Update environment in manifest from built image"
    ),
    env_ignore: t.List[str] = typer.Option(
        [],
        "-i",
        "--env-ignore",
        help="<key>=[YES/no] variables to customize the default ignore list",
    ),
    dry_run: bool = typer.Option(
        False,
        "--env-dry-run",
        help="Don't update environment, only show what would be updated",
    ),
) -> None:
    """Build a gear container in the specified directory.

    By default `gear build` will update the environment key in your manifest
    with the environment variables in the built image.

    Examples:
        `gear build --no-pull`
            Build the gear in the current directory, but don't pull updates for
            `FROM` in the Dockerfule.

        `gear build --build-arg cmd=/bin/bash`
            Pass in a build arg to the docker build command.

        `gear build --env-ignore EDITOR`
            Build gear image, update environment and also ignore the
            `EDITOR` variable.

        `gear build --env-dry-run`
            Build gear image, don't update environment key in manifest, instead
            print out what would be updated.
    """
    state = get_state()
    # Validate args
    image, mount_dir, build_args, manifest = validate_args(directory, build_arg)
    # Build image
    rprint("Building docker image")
    im_id = handle_docker(
        image, mount_dir, build_args, pull=pull, rm=rm, cache=cache, debug=state.debug
    )
    rprint(green(f"Built image with id: {im_id}"))
    if update_env:
        ignorelist = parse_ignore(state, env_ignore)
        # Docker client
        client = docker.from_env()
        rprint("Running command `printenv` inside container")
        env_gen: CancellableStream = client.containers.run(  # type: ignore
            image=manifest.get_docker_image_name_tag(),
            entrypoint="printenv",
            remove=True,
            stderr=False,
            stream=True,
        )
        rprint("Handling environment variables")
        handle_env(env_gen, manifest, directory / "manifest.json", ignorelist, dry_run)


def validate_args(
    directory: Path, build_args: t.Optional[t.List[str]] = None
) -> t.Tuple[str, Path, t.Dict[str, str], Manifest]:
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

    return image_tag, directory, build_args_dict, manifest  # type: ignore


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


def parse_ignore(state: State, block: t.List[str]) -> t.Set[str]:
    """Parse cmdline ignorelist."""
    ignorelist = IGNORE.copy()
    for var_name in state.env.get("FW_ENV_IGNORE", "").split(","):
        ignorelist.add(var_name)
    for item in block:
        if "=" not in item:
            ignorelist.add(item)
        else:
            try:
                key, val = str(item).split("=")
                if val.lower() == "yes":
                    ignorelist.add(key)
                elif val.lower() == "no":
                    if key in ignorelist:
                        ignorelist.remove(key)
                else:
                    raise ValueError()
            except ValueError as e:
                raise Error(
                    "Please enter `ignore` in the format <key>=<value> where value"
                    " is either 'yes' or 'no' or just <key> to assume yes"
                ) from e
    return ignorelist


def handle_env(
    env_gen: CancellableStream,
    manifest: Manifest,
    manifest_file: Path,
    ignorelist: t.Set[str],
    dry_run: bool,
) -> None:
    """Handle environment variables."""
    docker_env = {}

    for env in env_gen:
        try:
            env = env.decode("utf-8").strip("\r\n")
            key, _, val = env.partition("=")
            if not val:
                raise ValueError(f"Not a valid env variable {key}")
            if key not in ignorelist:
                docker_env[key] = val
        except (UnicodeDecodeError, ValueError):
            log.debug(f"Could not parse {env}", exc_info=True)
            rprint(yellow(f"Could not parse {env}, skipping."))

    # If manifest already has some environment keys in it, keep those
    existing_env = dict(manifest.environment or {})
    existing_env.update(docker_env)
    manifest.manifest["environment"] = existing_env
    if dry_run:
        res_str = "Would write to manifest.json env: "
        res_str += f"{json.dumps(manifest.manifest.get('environment'), indent=2)}"
    else:
        res_str = "Successfully wrote environment to Manifest: "
        manifest.to_json(str(manifest_file.resolve()))
    rprint(green(res_str))
