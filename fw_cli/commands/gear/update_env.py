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


# TODO: Add to ignorelist?
IGNORE: t.Set[str] = {"TERM", "HOSTNAME", "HOME", "LSCOLORS"}


def gear_update_env(
    path: Path = Argument(Path.cwd(), help="Directory with gear manifest."),
    dry_run: bool = Option(
        False,
        "-d",
        "--dry-run",
        help="Don't update environment, only show what would be updated",
    ),
    ignore: t.List[str] = Option(
        [],
        "-i",
        "--ignore",
        help="<key>=[YES/no] variables to customize the default ignore list",
    ),
):
    """Update environment from a gear's docker image into the gear manifest.

    Run the gear image with the entrypoint `printenv`, parse the resulting
    environment and populate the manifest `environment` section witht the
    result.

    Examples:
        `gear update-env --ignore EDITOR`
            Update gear environment and also ignore the `EDITOR` variable.

        `gear update-env --ignore HOME=no`
            Update environment, but invlude the `HOME` variable.

    """
    manifest, manifest_file, ignorelist = validate_args(path.resolve(), ignore)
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
    handle_env(env_gen, manifest, manifest_file, ignorelist, dry_run)


def validate_args(
    path: Path, block: t.List[str]
) -> t.Tuple[Manifest, Path, t.Set[str]]:
    """Validate arguments."""
    ignorelist = IGNORE.copy()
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
    manifest = validate_manifest(path)
    manifest_file = path / "manifest.json"
    return manifest, manifest_file, ignorelist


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
