"""Gear run module."""
import json
import logging
import shutil
import tempfile
import typing as t
from pathlib import Path

import docker
import dockerpty
from docker.errors import APIError
from flywheel_gear_toolkit.utils.config import Config
from flywheel_gear_toolkit.utils.manifest import Manifest
from rich import print as rprint
from rich.markup import escape
from typer import Argument, Option

from ...exceptions import Error
from ...styles import green, red, yellow
from .utils import (
    get_docker_container,
    mount_dirs,
    validate_config,
    validate_manifest,
    write_run_sh,
)

log = logging.getLogger(__name__)

tmpdir = Path(tempfile.gettempdir())


def run_gear(  # pylint: disable=too-many-arguments,too-many-locals
    location: Path = Argument(
        Path.cwd(),
        help=(
            "Location of the gear directory (optional).\nDirectory "
            "must contain at minimum manifest to determine docker image to use. \n"
            "Must also contain a config.json if the --prepare flag is specified.\n"
        ),
    ),
    prepare: bool = Option(
        False,
        "-p",
        "--prepare",
        help="Prepare gear run in <prepare-dir>",
    ),
    prepare_dir: t.Optional[Path] = Option(
        None,
        "-d",
        "--prepare-dir",
        show_default=False,
        help=(
            "Location where to prepare gear run directory\n"
            f"default={tmpdir}/<gear_name>_<gear_version>"
        ),
    ),
    rm: bool = Option(True, help="Remove container when done running."),
    interactive: bool = Option(
        False, "-i", "--interactive", help="Run the container interactively."
    ),
    entrypoint: str = Option(
        "", "-e", "--entrypoint", help="Override container entrypoint. e.g. /bin/bash"
    ),
    volumes: t.List[str] = Option(
        [],
        "-v",
        "--volume",
        help=(
            "Extra volume to attach in docker format. i.e.: \n"
            '--volume="~/config:/flywheel/v0/input" --volume='
            '"~/output:/flywheel/v0/output"'
        ),
        metavar="PATH:PATH",
    ),
):
    """Run a Flywheel gear locally.

    Summary:
        Allow running of Flywheel gears locally.

        Can either be used in conjunction with `job pull` to pull a job and run
        locally, or can be used with `gear config` to build up a config and run
        the gear.

    Details:
        Gears
            Flywheel gears run with the following directory structure.
            .
            ├── config.json             # Config file
            ├── manifest.json           # Gear manifest
            ├── input                   # Input directory
            │   ├── ...
            │   └── input1              # Input1
            │       └── input1.nii.gz   # File for Input1
            ├── output                  # Output directory
            └── work                    # Working directory
            Therefore to mimic a flywheel gear structure, this should be
            present locally and mounted into the container that runs the gear.

        Use cases
            From `job pull`
                The above structure will already be present, so you can run
                `gear run` directly from that directory

            From `gear config`
                After building the config, you first run `gear run --prepare`
                which will by default create a gear run directory. Subsequently
                you can run `gear run` by passing in the gear run directory.
    """
    location = location.resolve()
    vols = []
    gear_dir = None
    if not (location.exists() and location.is_dir()):
        raise Error(f"Cannot find gear location {location.resolve()}")
    if prepare:
        config, manifest, gear_dir = populate_target(location, prepare_dir)
    else:
        # Require valid manifest and config
        manifest = validate_manifest(location)
        config = validate_config(location)
        gear_dir = location
    assert manifest is not None
    assert config is not None
    image = manifest.get_docker_image_name_tag()
    vols = mount_dirs(gear_dir, volumes)
    env = manifest.environment
    populate_inputs(location, config, manifest, gear_dir)
    if prepare:
        rprint(green(f"Success! Prepared gear structure in {gear_dir}"))
        return
    rprint("Dumping run command in run.sh")
    write_run_sh(gear_dir, image, vols, rm, interactive, entrypoint, env)
    rprint(f"Creating container from {image}")
    client = docker.from_env()
    container = get_docker_container(image, interactive, entrypoint, vols, env)
    try:
        if interactive:
            rprint(green("Starting container in interactive mode."))
            dockerpty.start(client.api, container.id)
            rprint("Exited container")
        else:
            rprint(green("Running container."))
            container.start()
            rprint(f"{'-'*10} Docker output {'-'*10}")
            for line in container.logs(stream=True):
                # Replace unicode decode errors with U+FFFD
                #   https://docs.python.org/3/library/codecs.html#error-handlers
                rprint(escape(line.decode(errors="replace").strip("\r\n")))
            rprint(f"{'-'*10} End docker output {'-'*10}")
            container.stop()
        if rm:
            rprint("Removing container")
            container.remove()
    except APIError as exc:
        log.debug("Unhandled docker exception", exc_info=True)
        # TODO: change to str(exc) when fw-http-client is patched
        #   to accesc exx.request.method instead of exc.method
        raise Error(f"Could not run docker container {exc.explanation}") from exc


def populate_target(
    wdir: Path, target: t.Optional[Path]
) -> t.Tuple[Config, Manifest, Path]:
    """Populate target directory with gear structure."""
    workdir = Path(wdir).resolve()
    # Require valid manifest
    mani = validate_manifest(workdir)
    # Require valid config
    config = validate_config(workdir)
    # Populate directory structure
    if target is None:
        target = tmpdir / f"gear/{mani.name}_{mani.version}"  # type:ignore
    rprint(f"Building gear structure in {target}.")
    target.mkdir(parents=True, exist_ok=True)
    for path in ["input", "output", "work"]:
        new_dir = target / path
        new_dir.mkdir(exist_ok=True)
    # Copy over Config and Manifest.
    shutil.copy(workdir / "config.json", target / "config.json")
    shutil.copy(workdir / "manifest.json", target / "manifest.json")
    # Copy over input map if it exists
    input_map = (workdir / ".input_map.json").resolve()
    if input_map.exists() and input_map.is_file():
        shutil.copy(input_map, target / ".input_map.json")
    return config, mani, target  # type: ignore


def populate_inputs(  # pylint: disable=too-many-locals
    location: Path, config: Config, manifest: Manifest, target: Path
) -> None:
    """Perform setup actions."""
    rprint("Populating inputs.")
    input_map = {}
    input_map_f = (location / ".input_map.json").resolve()
    try:
        with open(input_map_f, "r", encoding="utf-8") as fp:
            input_map = json.load(fp)
    except FileNotFoundError:
        msg = (
            "Could not find input map, inputs won't be populated. If you want "
            "to use inputs, try adding them with `gear config`"
        )
        rprint(yellow(msg))
        return
    for key, val in manifest.inputs.items():  # type: ignore
        # Loop through manifest inputs, if defined in config should
        #   also be defined in input map.  Try to copy from source to
        #   destination as specified in input map.
        if val["base"] == "file" and key in config.inputs:
            input_item = target / f"input/{key}"
            input_item.mkdir(exist_ok=True)
            conf_val = config.inputs[key]
            docker_path = conf_val["location"]["path"]
            file_name = conf_val["location"]["name"]
            if docker_path in input_map:
                source = Path(input_map[docker_path]).expanduser().resolve()
                dest = target / f"input/{key}/{file_name}"
                msg = (
                    f"Found file input with source path: {source}, "
                    f"copying to destination: {dest}"
                )
                rprint(green(msg))
                try:
                    shutil.copy(source, dest)
                except shutil.SameFileError:  # pragma: no cover
                    # Ignore same file error that comes when file exists.
                    pass
                except:  # pylint: disable=bare-except
                    msg = (
                        f"Couldn't copy input {key}: {file_name}"
                        " please ensure it exists."
                    )
                    rprint(red(msg))
                    log.debug(msg, exc_info=True)
            else:
                msg = (
                    f"Local path for input {key} not found. "
                    f"Try adding with `gear config --{key} <path>"
                )
                rprint(yellow(msg))
