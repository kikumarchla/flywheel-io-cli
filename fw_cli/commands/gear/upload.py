"""Gear Upload module."""
import logging
import typing as t
from enum import Enum
from pathlib import Path

import docker
from fw_core_client import ClientError, CoreClient, ServerError
from rich import print as rprint
from rich.progress import Progress
from typer import Argument, Exit, Option, prompt

from ...exceptions import Error
from ...state import Profile, get_state
from ...styles import green
from .utils import render_docker_stream, validate_manifest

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
    add_gear(state.fw, state.profile, src_image, gear_doc, debug=state.debug)
    # TODO: Add mechanism to upload to multiple sites.
    # for api_key in key:
    #    fw = get_core_client(api_key)
    #    add_gear(fw, profile, src_image, gear_doc)


def add_gear(  # pylint: disable=too-many-arguments,too-many-locals
    fw: CoreClient,
    profile: Profile,
    src_image: str,
    gear_doc: t.Dict,
    report: bool = True,
    debug: bool = False,
    progress: t.Optional[Progress] = None,
) -> None:

    """Handle adding gear to server.

    1. Prepare gear image
    2. Prepare gear doc
    3. Call `/api/gears/prepare-add` to get ticket to push to docker repo.
    4. Log into docker
    5. Push image to registry and write output to console
    6. Confirm gear uploaded via `/api/gears/save`
    """
    # 1: Prepare image
    domain = fw.config.baseurl.split("://")[1]
    d_client = docker.from_env()
    gear_name = gear_doc["gear"]["name"]
    version = gear_doc["gear"]["version"]
    dst_gear = f"{domain}/{gear_name}"
    gear_tag = f"{dst_gear}:{version}"

    def _print(msg, force=False):
        # Don't log to debug if we're already printing to stdout
        if report or force:
            rprint(f"[bold]({gear_tag})[/bold] {msg}")
        else:
            log.debug(f"({gear_tag}) {msg}")

    _print(f"Tagging image locally as {gear_tag}")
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
    _print("Getting permission to push image...")
    try:
        ticket = fw.post("/gears/prepare-add", json=gear_doc)
    except (ServerError, ClientError) as exc:
        if exc.response.status_code == 409:
            _print("Gear already exists", force=True)
            raise Exit(0)
        raise Error(f"Unhandled error: {exc}") from exc
    # 4: Log into docker
    _print(f"Logging into docker registry {fw.config.baseurl}/v2")
    d_client.login(
        registry=f"{fw.config.baseurl}/v2",
        username=profile.id,
        password=profile.api_key,
    )
    # 5: Push image
    _print(f"Uploading to Docker registry...")
    stream = d_client.images.push(dst_gear, tag=version, stream=True, decode=True)
    digest = None
    # If we're in debug, simply print the stream instead of rendering it.
    if debug:
        for msg in stream:
            log.debug(msg)
            if d := msg.get("aux", {}).get("Digest"):
                digest = d
    else:
        digest = render_docker_stream(stream, progress_bar=progress, report=report)
    if not digest:
        raise Error("Could not get Digest from docker push.")
    # 6: Register gear
    _print(f"Registering gear on server...")
    res = fw.post(
        "/gears/save",
        json={
            "ticket": ticket["ticket"],  # type: ignore
            "repo": gear_name,
            "pointer": digest,
        },
    )
    gear_id = None
    gear_id = getattr(res, "_id", None)
    if not gear_id:
        gear_id = getattr(res, "gear", None)
    if not gear_id:
        log.debug(f"Could not find gear ID in response {res}")
        gear_id = "Not Found"
    msg = (
        f"Uploaded gear with id {gear_id} "
        "You should now see your gear in "
        "the Flywheel web interface or find it with `gear list`"
    )
    _print(msg)
