"""Gear Upload module."""
import logging
import typing as t
from enum import Enum
from pathlib import Path

import docker
from fw_core_client import ClientError, ServerError
from rich import print as rprint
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
from typer import Argument, Option, prompt

from ...exceptions import Error
from ...state import State, get_state
from ...styles import green
from .utils import validate_manifest

log = logging.getLogger(__name__)


class Category(str, Enum):
    """Currently supported categories."""

    analysis = "analysis"
    converter = "converter"
    utility = "utility"
    classifier = "classifier"
    qa = "qa"


def gear_upload(
    path: Path = Argument(Path.cwd(), help="Directory of docker build context."),
    # key: t.List[str] = Option([], help="Additional api key"),
    category: Category = Option(
        None,
        "-c",
        "--category",
        help=(
            "Gear category. Overwrites value found in manifest "
            ".custom.gear-builder.category"
        ),
        metavar=fr"\[{'|'.join(Category.__members__)}]",
    ),
) -> None:
    """Upload gear.

    Docker build, tag and push to Flywheel intance registry with configuration
    extracted from manifest.json, register gear to Flywheel instance.
    """
    state = get_state()
    manifest = validate_manifest(path)

    # GearDoc
    gear_category = manifest.get_value(  # type:ignore
        "custom.gear-builder.category"
    )
    if category:
        gear_category = category
    if gear_category not in Category.__members__:
        gear_category = prompt(
            "Could not determine category from manifest, "
            f'please enter category (one of [{"|".join(Category.__members__)}])'
        )
        if gear_category not in Category.__members__:
            raise Error(f"Gear category {gear_category} not allowed.")
    gear_doc = {
        "category": gear_category,
        "gear": manifest.manifest.to_dict(),  # type: ignore
    }

    # gear-doc.custom.gear-builder.image
    src_image = manifest.get_docker_image_name_tag()  # type: ignore
    if not src_image:
        raise Error("Could not find docker image in manifest")
    add_gear(state, src_image, gear_doc)
    # TODO: Add mechanism to upload to multiple sites.
    # for api_key in key:
    #    fw = get_core_client(api_key)
    #    add_gear(state, src_image, gear_doc)


def add_gear(state: State, src_image: str, gear_doc: t.Dict) -> None:
    """Handle adding gear to server.

    1. Prepare gear image
    2. Prepare gear doc
    3. Call `/api/gears/prepare-add` to get ticket to push to docker repo.
    4. Log into docker
    5. Push image to registry and write output to console
    6. Confirm gear uploaded via `/api/gears/save`
    """
    # 1: Prepare image
    domain = state.fw.config.baseurl.split("://")[1]
    d_client = docker.from_env()
    gear_name = gear_doc["gear"]["name"]
    version = gear_doc["gear"]["version"]
    dst_gear = f"{domain}/{gear_name}"
    rprint(f"Tagging image locally as {dst_gear}:{version}")
    image = d_client.images.get(src_image)
    image.tag(dst_gear, tag=version)
    image.reload()
    # 2: Prepare gear doc
    gear_doc.update(
        {
            "exchange": {
                "rootfs-url": f"docker://{dst_gear}:{version}",
                "rootfs-hash": image.id,
            }
        }
    )
    # 3: Get permission to push
    rprint("Getting permission to push image...")
    try:
        ticket = state.fw.post("/gears/prepare-add", json=gear_doc)
    except (ServerError, ClientError) as exc:
        if exc.response.status_code == 409:
            raise Error("Gear already exists") from exc
        raise Error(f"Unhandled error: {exc}") from exc
    # 4: Log into docker
    rprint(f"Logging into docker registry {state.fw.config.baseurl}/v2")
    d_client.login(
        registry=f"{state.fw.config.baseurl}/v2",
        username=state.profile.id,
        password=state.profile.api_key,
    )
    # 5: Push image
    rprint(f"Uploading {dst_gear}:{version} to Docker registry...")
    try:
        stream = d_client.images.push(dst_gear, tag=version, stream=True, decode=True)
        digest = render_docker_push(stream)
        if not digest:
            raise Error("Could not get Digest from docker push.")
    except docker.errors.APIError as exc:
        raise Error(f"Unhandled error pushing image {exc}") from exc
    # 6: Register gear
    rprint(f"Registering {dst_gear}:{version} on server...")
    try:
        res = state.fw.post(
            "/gears/save",
            json={
                "ticket": ticket["ticket"],  # type: ignore
                "repo": gear_name,
                "pointer": digest,
            },
        )
        msg = (
            f"Uploaded gear with id {res._id} "  # pylint: disable=protected-access
            "You should now see your gear in "
            "the Flywheel web interface or find it with `job list-gears`"
        )
        rprint(green(msg))
    except (ClientError, ServerError) as exc:
        raise Error(f"Unhandled error occured saving gear {exc}") from exc


finished_statuses = ["Layer already exists", "Pushed", "Mounted from"]
pending_statuses = ["Waiting", "Preparing"]


class ProgressWithHeader(Progress):  # pragma: no cover
    """Override progress class to show headers."""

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


progress_bar = ProgressWithHeader(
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


def render_docker_push(  # pylint: disable=too-many-branches
    stream: t.Iterable[dict],
) -> t.Optional[str]:
    """Render docker push stream with Progress, return Digest."""
    layers: t.Dict[str, TaskID] = {}
    with progress_bar:
        for msg in stream:
            # Return digest if in message
            if digest := msg.get("aux", {}).get("Digest"):
                progress_bar.console.log(f"Digest: {digest}")
                return digest
            # If message is associated with a layer
            if layer := msg.get("id"):
                if "progressDetail" not in msg:  # pragma: no cover
                    continue
                progress = msg["progressDetail"]
                if layer not in layers:
                    layers[layer] = progress_bar.add_task(
                        f"{msg['status']}: {layer}", start=False, total=1
                    )
                # Don't start task if status is preparing or waiting
                elif any(pending in msg["status"] for pending in pending_statuses):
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
            elif status := msg.get("status"):
                progress_bar.console.log(status)
    return None  # pragma: no cover
