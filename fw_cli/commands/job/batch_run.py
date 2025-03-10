"""Batch Run module."""

import logging

from fw_client import FWClient
from fw_gear.config import Config
from fw_gear.manifest import Manifest
from rich import print as rprint
from typer import Option, confirm, prompt

from ...exceptions import Error
from ...state import get_state
from ..gear.utils import get_gear_doc_by_id, get_gears_by_filter
from ..utils import Node, lookup

log = logging.getLogger(__name__)


def batch_run(
    gear_name: str = Option(
        None, "-n", "--name", prompt=True, help="Name of the gear to run."
    ),
    gear_version: str = Option(
        None, "-v", "--version", prompt=True, help="Version of the gear to run."
    ),
    container_path: str = Option(
        None,
        "-p",
        "--path",
        help="Path to the Flywheel container. Provide either a container path or id, not both.",
    ),
    container_id: str = Option(
        None,
        "-c",
        "--container",
        help="ID of the Flywheel container. Provide either a container path or id, not both.",
    ),
    modify_config: bool = Option(
        False, "-m", "--modify-config", help="Modify gear configuration before running."
    ),
    yes: bool = Option(
        False, "--yes", "-y", help="Automatically answer yes to all prompts."
    ),
) -> None:
    # ruff: noqa: PLR0913 (too many args)
    """Run a batch job with the specified gear and container."""
    state = get_state()

    if container_path and container_id:
        raise Error("Provide either a container path or id, not both.")

    if not container_path and not container_id:
        raise Error("Provide either a container path or id.")

    path = container_path if container_path else f"id:{container_id}"
    node = lookup(path)  # Lookup handles errors
    targets = get_target_list(node, state.fw)
    if not targets:
        raise Error(f"No target acquisitions found for {node.type} {node.id}")

    gear_list = get_gears_by_filter(
        f"gear.name={gear_name},gear.version={gear_version}", state.fw
    )
    if len(gear_list) != 1:
        raise Error(f"Gear {gear_name}:{gear_version} not found.")
    gear_id = gear_list[0]["id"]
    manifest = Manifest(get_gear_doc_by_id(gear_id, state.fw)["gear"])
    config = Config.default_config_from_manifest(manifest)

    if (
        not yes
        and modify_config
        and confirm("Modify default gear configuration?", default=True)
    ):
        for opt_name, opt_val in config.opts.items():
            new_val = prompt(f"New value for '{opt_name}'", default=opt_val)
            config.opts[opt_name] = new_val

    batch = {
        "gear_id": gear_id,
        "config": config.opts,
        "targets": targets,
        "optional_input_policy": "ignored",
        "priority": "medium",
    }

    proposal = state.fw.post("/api/batch", json=batch)

    ambiguous = proposal.get("ambiguous", [])
    matched = proposal.get("matched", [])

    conf_str = f"Jobs to be queued: {len(matched)}\nContainers skipped due to ambiguous file inputs: {len(ambiguous)}\nRun jobs?"
    if not yes and not confirm(conf_str, default=True):
        raise Error("Abandoned batch run. Exiting.")

    run_res = state.fw.post(f"/api/batch/{proposal['_id']}/run")

    rprint(f"Batch run started with ID {run_res['_id']}")


def get_target_list(node: Node, fw: FWClient):
    """Retrieve a list of target acquisitions for a given node.

    Args:
        node (Node): The node object containing type and id attributes.
        fw (FWClient): The Flywheel client instance used to make API requests.

    Returns:
        list: A list of dictionaries, each containing the type and id of the acquisition.
    """
    filter_str = f"parents.{node.type}={node.id}"
    params = {"filter": filter_str}
    res = fw.get("/api/acquisitions", params=params)
    target_list = []
    for acq in res:
        target_list.append({"type": "acquisition", "id": acq._id})
    return target_list
