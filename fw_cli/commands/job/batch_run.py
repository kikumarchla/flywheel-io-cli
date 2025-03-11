"""Batch Run module."""

import logging
from enum import Enum
from typing import Any, Dict, List

from fw_client import FWClient
from fw_gear.config import Config
from fw_gear.manifest import Manifest
from rich import print as rprint
from typer import Argument, Option, confirm, prompt

from ...exceptions import Error
from ...state import get_state
from ..gear.utils import get_container_by_id, get_gear_doc_by_id, get_gears_by_filter
from ..utils import Node, lookup

log = logging.getLogger(__name__)


class OptionalInputPolicy(Enum):
    """Policy for handling optional input files."""

    IGNORED = "ignored"
    FLEXIBLE = "flexible"
    REQUIRED = "required"


class SimpleNode:
    """Pared-down representation of a Flywheel node."""

    def __init__(self, obj: Node | dict):
        """Initialize the SimpleNode object."""
        self.id = obj.id if isinstance(obj, Node) else obj["_id"]
        self.type = obj.type if isinstance(obj, Node) else obj["container_type"]


def batch_run(
    gear_name: str = Argument(help="Name of the gear to run."),
    gear_version: str = Argument(help="Version of the gear to run."),
    containers: List[str] = Argument(
        ...,
        help="List of container paths or IDs. Paths must be in the format 'fw://<group>/<project>/<subject>/<session>/<acquisition>'.",
    ),
    modify_config: bool = Option(
        False, "-m", "--modify-config", help="Modify gear configuration before running."
    ),
    optional_policy: OptionalInputPolicy = Option(
        "ignored",
        "-o",
        "--optional-input-policy",
        help="Policy for handling optional input files.",
    ),
    yes: bool = Option(
        False, "-y", "--yes", help="Automatically answer yes to all prompts."
    ),
) -> None:
    # ruff: noqa: PLR0913 (too many args)
    """Run a batch job with the specified gear and container."""
    state = get_state()

    gear_list = get_gears_by_filter(
        f"gear.name={gear_name},gear.version={gear_version}", state.fw
    )
    if len(gear_list) != 1:
        raise Error(f"Gear {gear_name}:{gear_version} not found.")
    gear_id = gear_list[0]["id"]
    manifest = Manifest(get_gear_doc_by_id(gear_id, state.fw)["gear"])
    config = Config.default_config_from_manifest(manifest)

    has_input, optional_inputs = False, False
    for input_ in manifest.inputs.values():
        if input_["base"] == "file":
            has_input = True
            if input_["optional"]:
                optional_inputs = True

    def finder(c):
        return lookup(c) if c.startswith("fw") else get_container_by_id(c, state.fw)

    nodes = [SimpleNode(finder(container)) for container in containers]
    targets = [
        target
        for node in nodes
        for target in get_target_list(node, state.fw, has_input)
    ]
    if not targets:
        raise Error(f"No target acquisitions found for {containers}")

    if optional_inputs:
        if not yes and not optional_policy:
            optional_policy = prompt(
                "Optional input policy: [ignored, flexible, required]",
                default=OptionalInputPolicy.IGNORED,
            )
        try:
            optional_policy = OptionalInputPolicy(optional_policy)
        except ValueError:
            raise Error(
                f"Optional input policy must be one of {', '.join([p.value for p in OptionalInputPolicy])}"
            )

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
        "optional_input_policy": optional_policy,
    }

    proposal = state.fw.post("/api/batch", json=batch)

    ambiguous = proposal.get("ambiguous", [])
    matched = proposal.get("matched", [])

    conf_str = f"Jobs to be queued: {len(matched)}\nContainers skipped due to ambiguous file inputs: {len(ambiguous)}\nRun jobs?"
    if not yes and not confirm(conf_str, default=True):
        raise Error("Abandoned batch run. Exiting.")

    state.fw.post(f"/api/batch/{proposal['_id']}/run")

    rprint(f"Batch run started with ID: {proposal['_id']}")


def get_target_list(
    node: SimpleNode, fw: FWClient, has_input: bool
) -> List[Dict[str, Any]]:
    """Retrieve a list of target containers for a given node.

    Args:
        node (Node): The node object containing type and id attributes.
        fw (FWClient): The Flywheel client instance used to make API requests.
        has_input (bool): Whether the gear expects input files.

    Returns:
        list: A list of dictionaries, each containing the type and id of the containers.
    """
    filter_str = f"parents.{node.type}={node.id}"
    params = {"filter": filter_str}

    if has_input:
        if node.type == "acquisition":
            res = [{"type": "acquisition", "id": node.id}]
        res = fw.get("/api/acquisitions", params=params)
        type_ = "acquisition"
    else:
        if node.type == "acquisition":
            raise Error("Cannot batch run on an acquisition without a gear input.")
        elif node.type == "session":
            return [{"type": "session", "id": node.id}]
        res = fw.get("/api/sessions", params=params)
        type_ = "session"
    target_list = []
    for acq in res:
        target_list.append({"type": type_, "id": acq._id})
    return target_list
