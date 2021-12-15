"""Gear update env command."""
import json
import logging
import typing as t
from pathlib import Path

import docker
from docker.types.daemon import CancellableStream
from flywheel_gear_toolkit.utils.manifest import Manifest
from rich import print as rprint
from typer import Argument, Option

from ...exceptions import Error
from ...styles import green, yellow
from .utils import validate_manifest

log = logging.getLogger(__name__)


# TODO: Add to blocklist?
BLOCKLIST: t.Set[str] = {"TERM", "HOSTNAME", "HOME"}


def gear_update_env(
    path: Path = Argument(Path.cwd(), help="Directory with gear manifest."),
    dry_run: bool = Option(
        False,
        "-d",
        "--dry-run",
        help="Don't update environment, only show what would be updated",
    ),
    block: t.List[str] = Option(
        [],
        help=(
            "<key>=<value> environmental variables to add to or override default"
            "block list where <value> is either 'yes' or 'no' ex. ... "
            "--block TERM=yes --block LSCOLORS=no, this example would exclude "
            "TERM but include LSCOLORS in the environment added to the manifest."
            f"Default blocklist: {','.join(BLOCKLIST)}\n"
            "Note: If an environmental variable is already set in the manifest,"
            "and you add it to the blocklist, it will NOT be removed. The "
            "blocklist just specifies which values will not be updated."
        ),
    ),
):
    """Update environment from a gear's docker image into the gear manifest."""
    manifest, manifest_file, blocklist = validate_args(path.resolve(), block)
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
    handle_env(env_gen, manifest, manifest_file, blocklist, dry_run)


def validate_args(
    path: Path, block: t.List[str]
) -> t.Tuple[Manifest, Path, t.Set[str]]:
    """Validate arguments."""
    blocklist = BLOCKLIST.copy()
    for item in block:
        if "=" not in item:
            blocklist.add(item)
        else:
            try:
                key, val = str(item).split("=")
                if val == "yes":
                    blocklist.add(key)
                elif val == "no":
                    if key in blocklist:
                        blocklist.remove(key)
                else:
                    raise ValueError()
            except ValueError as e:
                raise Error(
                    "Please enter blocklist in the format <key>=<value> where value"
                    " is either 'yes' or 'no' or just <key> to assume yes"
                ) from e
    manifest = validate_manifest(path)
    manifest_file = path / "manifest.json"
    return manifest, manifest_file, blocklist  # type: ignore


def handle_env(
    env_gen: CancellableStream,
    manifest: Manifest,
    manifest_file: Path,
    blocklist: t.Set[str],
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
            if key not in blocklist:
                docker_env[key] = val
        except (UnicodeDecodeError, ValueError):
            log.debug(f"Could not parse {env}", exc_info=True)
            rprint(yellow(f"Could not parse {env}, skipping."))

    # If manifest already has some environment keys in it, keep those
    existing_env = dict(manifest.environment)
    existing_env.update(docker_env)
    manifest.manifest["environment"] = existing_env
    if dry_run:
        res_str = "Would write to manifest.json env: "
        res_str += f"{json.dumps(manifest.manifest.get('environment'), indent=2)}"
    else:
        res_str = "Successfully wrote environment to Manifest: "
        manifest.to_json(str(manifest_file.resolve()))
    rprint(green(res_str))
