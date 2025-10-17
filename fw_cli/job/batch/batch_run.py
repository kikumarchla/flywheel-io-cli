"""Batch Run module."""

from enum import Enum
from typing import Any

from fw_client import FWClient
from fw_gear.manifest import Manifest
from fw_utils import AttrDict
from rich import print as rprint
from rich.prompt import Confirm

from ...exceptions import Error
from ...state import get_state
from ...gear.utils import (
    get_container_by_id,
    get_gear_doc_by_id,
)
from ..utils import get_gear_id, lookup, populate_config


class OptionalInputPolicy(Enum):
    """Policy for handling optional input files."""

    IGNORED = "ignored"
    FLEXIBLE = "flexible"
    REQUIRED = "required"


def batch_run(  # noqa: PLR0913
    gear_name: str,
    gear_version: str,
    containers: list[str],
    modify_config: bool,
    optional_policy: str,
    yes: bool,
) -> None:
    """Run a batch job with the specified gear and container."""
    state = get_state()

    gear_id = get_gear_id(gear_name, gear_version, state.fw)
    manifest = Manifest(get_gear_doc_by_id(gear_id, state.fw)["gear"])
    config = populate_config(manifest, modify_config, yes)

    has_input = False
    for input_ in manifest.inputs.values():
        if input_["base"] == "file":
            has_input = True

    def finder(c):
        return (
            lookup(c, state.fw)
            if c.startswith("fw")
            else get_container_by_id(c, state.fw)
        )

    results = [
        result for container in containers if (result := finder(container)) is not None
    ]
    targets = [
        target
        for result in results
        for target in get_target_list(result, state.fw, has_input)
    ]
    if not targets:
        raise Error(f"No target acquisitions found for {containers}")

    # Handle both enum and string for optional_policy
    policy_str = (
        optional_policy.value
        if isinstance(optional_policy, OptionalInputPolicy)
        else optional_policy
    )

    batch = {
        "gear_id": gear_id,
        "config": config.opts,
        "targets": targets,
        "optional_input_policy": policy_str,
    }

    proposal = state.fw.post("/api/batch", json=batch)

    ambiguous = proposal.get("ambiguous", [])
    matched = proposal.get("matched", [])

    conf_str = f"Jobs to be queued: {len(matched)}\nContainers skipped due to ambiguous file inputs: {len(ambiguous)}\nRun jobs?"
    if not yes and not Confirm.ask(conf_str, default=True):
        raise Error("Abandoned batch run. Exiting.")

    state.fw.post(f"/api/batch/{proposal['_id']}/run")

    rprint(f"Batch run started with ID: {proposal['_id']}")


def get_target_list(
    container: AttrDict, fw: FWClient, has_input: bool
) -> list[dict[str, Any]]:
    """Retrieve a list of target containers for a given parent container.

    Args:
        container (AttrDict): The parent container.
        fw (FWClient): The Flywheel client instance used to make API requests.
        has_input (bool): Whether the gear expects input files.

    Returns:
        list: A list of dictionaries, each containing the type and id of the containers.
    """
    filter_str = f"parents.{container.container_type}={container._id}"
    params = {"filter": filter_str}

    if has_input:
        if container.container_type == "acquisition":
            return [{"type": "acquisition", "id": container._id}]
        res = fw.get("/api/acquisitions", params=params)
        type_ = "acquisition"
    else:
        if container.container_type == "acquisition":
            raise Error("Cannot batch run on an acquisition without a gear input.")
        elif container.container_type == "session":
            return [{"type": "session", "id": container._id}]
        res = fw.get("/api/sessions", params=params)
        type_ = "session"
    target_list = []
    for cont in res:
        target_list.append({"type": type_, "id": cont._id})
    return target_list
