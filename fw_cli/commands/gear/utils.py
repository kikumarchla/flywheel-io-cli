"""Utilities for gear commands."""
import logging
import typing as t
from pathlib import Path

from flywheel_gear_toolkit.utils.config import Config, ConfigValidationError
from flywheel_gear_toolkit.utils.manifest import Manifest, ManifestValidationError
from typer import echo

from ...exceptions import Error
from ...styles import yellow

log = logging.getLogger(__name__)

# Ignore coverage for now
def validate_manifest(
    workdir: Path, err: bool = True
) -> t.Optional[Manifest]:  # pragma: no cover
    """Validate manifest.json return manifest object if successful, fail otherwise."""
    manifest_path = Path(workdir) / "manifest.json"
    if not manifest_path.is_file():
        if err:
            raise Error(f"A manifest is required in directory {workdir}")
        return None
    try:
        manifest = Manifest(manifest=manifest_path)
        manifest.validate()
    except ManifestValidationError as e:
        raise Error(str(e)) from e
    return manifest


def validate_config(
    workdir: Path, err: bool = True
) -> t.Optional[Config]:  # pragma: no cover
    """Validate config.json, return config object if successful fail otherwise."""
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
    except ConfigValidationError as e:
        raise Error(str(e)) from e
    return conf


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
    # function will be tested in gear-run
    for (local_p, docker_p) in dirs_to_mount:  # pragma: no cover
        if not local_p.exists():
            echo(yellow(f"{local_p} does not exist, skipping."))
            continue
        dirs.append(f"{local_p}:{docker_p}")
    if volumes:  # pragma: no cover
        dirs.extend(volumes)
    return dirs


def get_docker_command(
    volumes: t.Optional[t.List[str]] = None,
    rm: bool = False,
    interactive: bool = False,
    entrypoint: str = "",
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
    if volumes:
        for vol in volumes:
            cmdline += f"\t-v {vol} \\\n"
    cmdline = cmdline + "\t$IMAGE"
    return cmdline


def write_run_sh(  # pylint: disable=too-many-arguments
    directory: Path,
    image: str,
    vols: t.Optional[t.List[str]] = None,
    rm: bool = False,
    interactive: bool = False,
    entrypoint: str = "",
) -> None:
    """Helper to write a run.sh script."""
    cmdline = get_docker_command(
        vols, rm=rm, interactive=interactive, entrypoint=entrypoint
    )
    run_script = directory / "run.sh"
    log.info("Writing run.sh script")
    with open(run_script, "w", encoding="utf-8") as fp:
        fp.write("#!/usr/bin/env bash \n\n")
        fp.write(f"IMAGE={image}\n\n")
        fp.write("# Command:\n")
        fp.write(cmdline)
        fp.write("\n")
