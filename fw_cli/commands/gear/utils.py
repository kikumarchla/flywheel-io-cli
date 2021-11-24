"""Utilities for gear commands."""
import logging
import re
import typing as t
from pathlib import Path

import docker
from docker.errors import ImageLoadError, ImageNotFound
from docker.models.containers import Container
from flywheel_gear_toolkit.utils.config import Config, ConfigValidationError
from flywheel_gear_toolkit.utils.manifest import Manifest, ManifestValidationError
from fw_core_client import CoreClient
from rich import print as rprint
from rich.table import Table

from ...exceptions import Error
from ...styles import yellow

log = logging.getLogger(__name__)

ID_REGEX = re.compile(r"^[0-9a-fA-F]{24}$")


# Ignore coverage for now
def validate_manifest(workdir: Path, err: bool = True) -> t.Optional[Manifest]:
    """Validate manifest.json return manifest object if successful, fail otherwise."""
    manifest_path = Path(workdir) / "manifest.json"
    if not manifest_path.is_file():
        if err:
            raise Error(f"A manifest is required in directory {workdir}")
        return None
    try:
        manifest = Manifest(manifest=manifest_path)
        manifest.validate()
    except ManifestValidationError as exc:
        raise Error(str(exc)) from exc
    return manifest


def validate_config(
    workdir: Path, err: bool = True
) -> t.Optional[Config]:  # pragma: no cover
    """Validate config.json return config object if successful, fail otherwise."""
    config_path = Path(workdir) / "config.json"
    if not config_path.is_file():
        if err:
            raise Error(
                "A config must be present.  If you want to create a config for "
                "your gear, please run `gear config --create`"
            )
        return None
    try:
        conf = Config(path=config_path)
    except ConfigValidationError as exc:
        raise Error(str(exc)) from exc
    return conf


def get_docker_container(
    image: str,
    interactive: bool,
    entrypoint: t.Optional[str] = None,
    vols: t.Optional[t.List[str]] = None,
    environment: t.Dict[str, t.Any] = None,
) -> Container:
    """Helper to build a docker container."""
    rprint("Building docker container")
    client = docker.from_env()
    # Handle bind mounts
    binds = {}
    if vols:
        for vol in vols:
            conf = vol.split(":")
            try:
                host = conf[0]
                bind = conf[1]
                binds[host] = {"bind": bind, "mode": "rw"}
                if len(conf) > 2:
                    mode = conf[2]
                    binds[host]["mode"] = mode
            except IndexError as e:
                raise Error(f"Volume not in proper format: {vol}") from e
    kwargs = {
        "image": image,
        "stdin_open": interactive,
        "tty": interactive,
        "volumes": binds,
    }
    if entrypoint:
        kwargs["entrypoint"] = entrypoint
    if environment:
        kwargs["environment"] = environment
    try:
        container = client.containers.create(**kwargs)
        return container  # type: ignore
    except (ImageNotFound, ImageLoadError) as e:
        log.debug("Couldn't find or load image", exc_info=True)
        raise Error(f"Could not find image {image}") from e


def mount_dirs(directory: Path, volumes: t.List[str]) -> t.List[str]:
    """Return list of directories to mount in docker format."""
    dirs = []
    dirs_to_mount = [
        (directory / "input", "/flywheel/v0/input"),
        (directory / "output", "/flywheel/v0/output"),
        (directory / "work", "/flywheel/v0/work"),
        (directory / "config.json", "/flywheel/v0/config.json"),
        (directory / "manifest.json", "/flywheel/v0/manifest.json"),
    ]
    for (local_p, docker_p) in dirs_to_mount:
        if not local_p.exists():
            rprint(yellow(f"{local_p} does not exist, skipping."))
            continue
        dirs.append(f"{local_p}:{docker_p}")
    if volumes:
        dirs.extend(volumes)
    return dirs


def get_docker_command(
    volumes: t.Optional[t.List[str]] = None,
    rm: bool = False,
    interactive: bool = False,
    entrypoint: str = "",
    environment: t.Dict[str, t.Any] = None,
) -> str:
    """Return docker command with mount volumes and image.

    Args:
        volumes (list): List of volumes to mount
        mount_cwd (bool): Where or not to mount the current working directory
        rm (bool): If True, remove container when done. Default True
        interactive (bool): If True, run the container interactively.
            Default False,
        entrypoint (str, None): If present, override the default entrypoint.

    Returns:
        (str): The docker command
    """
    cmdline = (
        "docker run "
        + ("--rm " if rm else "")
        + ("-it " if interactive else "")
        + (f"--entrypoint={entrypoint} \\\n " if entrypoint else "\\\n")
    )
    if environment:
        for key, val in environment.items():
            cmdline += f"\t-e {key}={val}\\\n"
    if volumes:
        for vol in volumes:
            cmdline += f"\t-v {vol}\\\n"
    cmdline = cmdline + "\t$IMAGE"
    return cmdline


def write_run_sh(  # pylint: disable=too-many-arguments
    directory: Path,
    image: str,
    vols: t.Optional[t.List[str]] = None,
    rm: bool = False,
    interactive: bool = False,
    entrypoint: str = "",
    environment: t.Dict[str, t.Any] = None,
) -> None:
    """Helper to write a run.sh script."""
    cmdline = get_docker_command(
        vols,
        rm=rm,
        interactive=interactive,
        entrypoint=entrypoint,
        environment=environment,
    )
    run_script = directory / "run.sh"
    log.info("Writing run.sh script")
    with open(run_script, "w", encoding="utf-8") as fp:
        fp.write("#!/usr/bin/env bash \n\n")
        fp.write(f"IMAGE={image}\n\n")
        fp.write("# Command:\n")
        fp.write(cmdline)
        fp.write("\n")


def parse_gear_name_or_id(
    names_or_ids: t.List[str],
) -> t.Tuple[t.List[str], t.List[str]]:
    """Parse names or ids from a list of possibly both by regex.."""
    names = []
    ids = []
    for name_or_id in names_or_ids:
        if ID_REGEX.match(name_or_id):
            ids.append(name_or_id)
        else:
            names.append(name_or_id)

    return names, ids


def get_gears_by_filter(filter_: str, fw: CoreClient, **kwargs):
    """Get all gears matching a name and optional version."""
    params: t.Dict[str, t.Any] = dict(
        all_versions=True,
        include_invalid=True,
    )
    params.update(kwargs)
    if filter_:
        params["filter"] = filter_
    res = fw.get("/gears", params=params)
    gear_dict = []
    for g in res:
        enabled = not g.gear.get("custom", {}).get("flywheel", {}).get("invalid", False)
        gear_dict.append(
            {
                "id": g._id,  # pylint: disable=protected-access
                "name": g.gear.name,
                "label": g.gear.label,
                "version": g.gear.version,
                "enabled": enabled,
            }
        )
    return gear_dict


def get_gear_by_id(id_: str, fw: CoreClient):
    """Get a single gear by id."""
    res = fw.get(f"/gears/{id_}")
    enabled = not res.gear.get("custom", {}).get("flywheel", {}).get("invalid", False)
    return {
        "id": res._id,  # pylint: disable=protected-access
        "name": res.gear.name,
        "label": res.gear.label,
        "version": res.gear.version,
        "enabled": enabled,
    }


def gears_dict(names: t.List[str], ids: t.List[str], fw: CoreClient) -> t.Dict:
    """Create a list of gear dictionaries from names or ids."""
    idx = 0
    gear_dict: t.Dict = {}
    for name in names:
        if ":" in name:
            n, v = name.split(":")
            filter_ = f"gear.name={n},gear.version={v}"
        else:
            filter_ = f"gear.name={name}"
        for g in get_gears_by_filter(filter_, fw):
            gear_dict[idx] = g
            idx += 1
    for id_ in ids:
        gear_dict[idx] = get_gear_by_id(id_, fw)
        idx += 1
    return gear_dict


def gear_table(gear_dict: t.Dict) -> Table:  # pragma: no cover
    """Get table of gears."""
    table = Table("", "id", "name", "label", "version", "enabled", show_lines=True)
    for idx, g in gear_dict.items():
        table.add_row(
            str(idx),
            g["id"],
            g["name"],
            g["label"],
            g["version"],
            ":white_check_mark:" if g["enabled"] else ":x:",
        )
    return table
