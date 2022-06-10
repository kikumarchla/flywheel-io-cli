"""Utilities for gear commands."""
import enum
import logging
import re
import time
import typing as t
from contextlib import ExitStack
from pathlib import Path

import docker
from docker.errors import ImageLoadError, ImageNotFound
from docker.models.containers import Container
from flywheel_gear_toolkit.utils.config import Config, ConfigValidationError
from flywheel_gear_toolkit.utils.manifest import Manifest, ManifestValidationError
from fw_core_client import ClientError, CoreClient, ServerError
from gears.generator import get_master_schema
from rich import print as rprint
from rich.live import Live
from rich.panel import Panel
from rich.progress import (
    BarColumn,
    DownloadColumn,
    Progress,
    Task,
    TaskID,
    TextColumn,
    TimeElapsedColumn,
    TimeRemainingColumn,
    TransferSpeedColumn,
)
from rich.table import Column, Table

from ...exceptions import Error
from ...state import State, get_state
from ...styles import yellow

log = logging.getLogger(__name__)

ID_REGEX = re.compile(r"^[0-9a-fA-F]{24}$")


class StrEnum(str, enum.Enum):
    """Class of helpers for enumerated strings."""

    @classmethod
    def keys(cls: t.Type["StrEnum"]) -> t.KeysView[str]:
        """Return class keys."""
        return cls.__members__.keys()


class GearCategory(StrEnum):
    """Enum of gear categories."""

    analysis = "analysis"
    converter = "converter"
    utility = "utility"
    classifier = "classifier"
    qa = "qa"


def get_docker_auth():
    """Get cached docker auth from state."""
    # State is already cached
    state = get_state()
    return {"username": state.profile.id, "password": state.profile.api_key}


def get_manifest(path: Path) -> t.Optional[Manifest]:
    """Get manifest at file ignoring validation."""
    manifest = None
    if path.exists() and path.is_file():
        manifest = Manifest(manifest=path)
    return manifest


# Ignore coverage for now
def validate_manifest(workdir: Path, err: bool = True) -> t.Optional[Manifest]:
    """Validate manifest.json return manifest object if successful, fail otherwise."""
    manifest_path = Path(workdir) / "manifest.json"
    manifest = get_manifest(manifest_path)
    if not manifest:
        if err:
            raise Error(f"A manifest is required in directory {workdir}")
        return None
    try:
        manifest = Manifest(manifest=manifest_path)
        manifest.validate()
    except ManifestValidationError as exc:  # pragma: no cover
        raise ValueError(str(exc)) from exc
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


def attempt_to_correct_manifest(gear: t.Dict):
    """Take in a manifest and attempt to correct.

    Uses default manifest types from jsonschema to correct null values.
    """
    # TODO: Remove when
    # [FLYW-9293](https://flywheelio.atlassian.net/browse/FLYW-9293) is fixed.
    schema = get_master_schema()
    keys = gear.keys()
    for k in list(keys):
        # Replace `None` with the default value for the specified type of the
        # property in the schema
        if gear[k] is None:
            type_ = schema["properties"].get(k, {}).get("type")
            if type_ == "object":
                gear[k] = {}
            elif type_ == "array":
                gear[k] = []
            elif type_ == "string":
                gear[k] = ""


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
        + (f"--entrypoint='{entrypoint}'\\\n" if entrypoint else "\\\n")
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


def gear_dict_from_names_or_ids(
    names_or_ids: t.List[str], fw: CoreClient, **kwargs
) -> t.Dict:
    """Helper to get gear dictionary from names or ids."""
    names, ids = parse_gear_name_or_id(names_or_ids)
    try:
        gear_dict = gears_dict(names, ids, fw, **kwargs)
    except (ClientError, ServerError) as exc:
        raise Error("Could not get list of gears") from exc
    return gear_dict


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


def gears_dict(
    names: t.List[str], ids: t.List[str], fw: CoreClient, **kwargs
) -> t.Dict:
    """Create a list of gear dictionaries from names or ids.

    Returns:
        A dictionary with indices as keys.  This is so that when the gears are
        rendered as a table, the indices chosen by a user can look up the
        specific gear, sort of like an OrderedDict but without need for
        re-ordering and with the ability to access like a list and retain
        references when an item is poped.
    """
    idx = 0
    gear_dict: t.Dict = {}
    for name in names:
        if ":" in name:
            n, v = name.split(":")
            filter_ = f"gear.name={n},gear.version={v}"
        else:
            filter_ = f"gear.name={name}"
        for g in get_gears_by_filter(filter_, fw, **kwargs):
            gear_dict[idx] = g
            idx += 1
    for id_ in ids:
        gear_dict[idx] = get_gear_by_id(id_, fw)
        idx += 1
    return gear_dict


def split_gear_dict(gear_dict: dict) -> t.Tuple[list, list]:
    """Split gear dictionary into unique gears and duplicates.

    Duplicates need to be rendered as a table for the user to choose, and
    unique ones can be automatically handled.

    Returns
        tuple:
            - Keys of unique gears in the input dictionary
            - Keys of duplicate gears (which need rendering) in the input
              dictionary
    """
    super_dict: dict = {}
    # Make a dictionary of {<gear_name>: [<ids>]}
    # If a gear-name is unique (i.e. only one version) then it will only have a
    # single index in it's value list.
    for idx, gear in gear_dict.items():
        if gear["name"] in super_dict:
            super_dict[gear["name"]].append(idx)
            continue
        super_dict[gear["name"]] = [idx]
    unique = []
    duplicate = []
    # Sort super dictionary into unique (1) and duplicate (>1)
    for gear, idxs in super_dict.items():
        if len(idxs) == 1:
            unique.append(idxs[0])
        else:
            duplicate.extend(idxs)
    return unique, duplicate


def gear_table(gear_dict: t.Dict) -> Table:  # pragma: no cover
    """Get table of gears."""
    table = Table("", "id", "name", "label", "version", "enabled")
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


class ProgressWithHeader(Progress):  # pragma: no cover
    """Override progress class to show headers."""

    def reset_tasks(self) -> None:
        """Remove all tasks from self."""
        self._tasks = {}

    def make_tasks_table(self, tasks: t.Iterable[Task]) -> Table:
        """Get a table to render the Progress display."""
        table_columns = (
            (
                Column(no_wrap=True)
                if isinstance(_column, str)
                else _column.get_table_column().copy()
            )
            for _column in self.columns
        )
        table = Table(
            *table_columns,
            padding=(0, 1),
            expand=self.expand,
            box=None,
            show_header=True,
            show_footer=False,
            show_edge=False,
        )

        for task in tasks:
            if not task.visible:
                continue
            cols = (
                (
                    column.format(task=task)  # pylint: disable=no-member
                    if isinstance(column, str)
                    else column(task)
                )
                for column in self.columns
            )
            table.add_row(*cols)
        return table


download_columns = (
    TextColumn(
        "[progress.description]{task.description}",
        table_column=Column(no_wrap=True, header="Status"),
    ),
    BarColumn(table_column=Column(header="Progress")),
    TextColumn(
        "[progress.percentage]{task.percentage:>3.0f}%",
        table_column=Column(no_wrap=True, header="Percentage"),
    ),
    DownloadColumn(table_column=Column(header="Downloaded")),
    TransferSpeedColumn(table_column=Column(header="Speed")),
    TimeElapsedColumn(table_column=Column(header="Elapsed")),
    TimeRemainingColumn(table_column=Column(header="Remaining")),
)
default_progress_bar = ProgressWithHeader(*download_columns, refresh_per_second=10)


def gear_download_renderable(
    state: State, stack: ExitStack, num_gears: int
) -> t.Tuple[t.Optional[Progress], t.Optional[ProgressWithHeader], t.Optional[TaskID]]:
    """Basic gear download renderable table."""
    table, total_p, gear_p, total = None, None, None, None
    if not state.debug:
        total_p = Progress(expand=True)
        gear_p = default_progress_bar
        gear_p.expand = True
        table = Table.grid()
        # without type ignore:
        # Argument 1 to "fit" of "Panel" has incompatible type "Progress";
        # expected "Union[ConsoleRenderable, RichCast, str]"
        # Following member(s) of "Progress" have conflicts:
        # Expected:
        #     def __rich__(self) -> Union[ConsoleRenderable, str]
        # Got:
        #     def __rich__(self) -> Union[ConsoleRenderable, RichCast, str]
        table.add_row(Panel.fit(total_p, title="Overall Progress"))  # type: ignore
        table.add_row(Panel.fit(gear_p, title="Gear Progress"))  # type: ignore
        stack.enter_context(Live(table))
        total = total_p.add_task("Total: ", total=num_gears)

    return total_p, gear_p, total


def render_docker_stream(  # pylint: disable=too-many-branches, too-many-locals
    stream: t.Iterable,
    progress_bar: t.Optional[Progress] = None,
    image_version: str = "",
    report: bool = False,
) -> t.Optional[str]:
    """Render docker push stream with Progress, return Digest."""
    finished_statuses = [
        "Layer already exists",
        "Already exists",
        "Pushed",
        "Mounted from",
        "Pull complete",
    ]
    pending_statuses = ["Waiting", "Preparing", "Pulling fs layer"]
    layers: t.Dict[str, TaskID] = {}
    with ExitStack() as stack:
        # Neat little way to conditionally enter a context.
        # If a progress bar is passed in, we're already in
        # a rich.Live context, otherwise, we'll create one
        # by entering a context.
        if not progress_bar:
            progress_bar = default_progress_bar
            stack.enter_context(default_progress_bar)
        for msg in stream:
            # Return digest if in message
            digest = msg.get("aux", {}).get("Digest")
            if digest:
                if report:
                    progress_bar.console.log(f"Digest: {digest}")
                return digest
            # If message is associated with a layer
            layer = msg.get("id")
            if layer:
                if "progressDetail" not in msg:  # pragma: no cover
                    continue
                progress = msg["progressDetail"]
                if image_version and layer == image_version:
                    # Pull starts with ID being the image version
                    #   We don't want to add this to the layers.
                    continue  # pragma: no cover
                if layer not in layers:
                    layers[layer] = progress_bar.add_task(
                        f"{msg['status']}: {layer}", start=False, total=1
                    )
                # Don't start task if status is preparing or waiting
                elif msg["status"] in pending_statuses:
                    continue
                else:
                    task_id = layers[layer]
                    task = progress_bar._tasks[  # pylint: disable=protected-access
                        task_id
                    ]
                    if not task.started:
                        progress_bar.start_task(layers[layer])
                    # Manually set status to finished for these states.
                    if msg["status"] in finished_statuses:
                        kw: dict = {"description": f"{msg['status']}: {layer}"}
                        if not task.completed:
                            # Set total if not already set, mostly for
                            # Layer already exists, etc.
                            kw["completed"] = 1
                        progress_bar.update(layers[layer], **kw)
                        continue
                    to_update_kwargs = {
                        "description": f"{msg['status']}: {layer}",
                        "completed": int(progress.get("current", 0)),
                    }
                    if task.total == 1:
                        to_update_kwargs["total"] = int(progress.get("total", 0))
                    progress_bar.update(task_id, **to_update_kwargs)  # type: ignore
            elif msg.get("status"):
                if report:
                    progress_bar.console.log(msg["status"])
            time.sleep(0.05)
    return None  # pragma: no cover
