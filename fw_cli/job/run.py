"""Batch Run module."""

import re
from datetime import datetime
from typing import Any, Dict, Optional

from fw_client import FWClient
from fw_gear.manifest import Manifest
from rich import print as rprint
from rich.prompt import Prompt

from ..exceptions import Error
from ..gear.utils import (
    get_container_by_id,
    get_gear_doc_by_id,
)
from ..state import get_state
from .utils import get_gear_id, lookup, populate_config


def job_run(
    gear_name: str,
    gear_version: str,
    modify_config: bool,
    destination_param: str,
    yes: bool,
) -> None:
    """Run a job with the specified gear."""
    state = get_state()

    gear_id = get_gear_id(gear_name, gear_version, state.fw)
    manifest = Manifest(get_gear_doc_by_id(gear_id, state.fw)["gear"])
    config = populate_config(manifest, modify_config, yes)
    analysis = manifest.get_value("custom.gear-builder.category") == "analysis"

    inputs = {}
    first_input = None
    for input_name, input_details in manifest.inputs.items():
        if input_details.get("base") == "api-key":
            continue
        optional = input_details.get("optional", False)
        input_id = to_uid(
            Prompt.ask(
                f"Value for '{input_name}' input ({'optional' if optional else 'required'})",
                default="" if optional else "",
                show_default=False,
            ),
            state.fw,
        )
        if input_id:  # Skip empty optional inputs
            inputs[input_name] = get_input_file(input_id, state.fw)
            if not first_input:
                first_input = input_name

    destination = resolve_destination(
        state.fw,
        destination_param,
        inputs=inputs,
        first_input=first_input,
        analysis=analysis,
    )

    job_input = {
        "gear_id": gear_id,
        "config": config.opts,
        "inputs": inputs,
        "tags": [],
        "priority": "medium",
    }

    if analysis:
        current_time = datetime.now().strftime("%m/%d/%Y %H:%M:%S")
        label = f"{manifest.get_value('name')} {current_time}"
        job = state.fw.post(
            f"/api/containers/{destination.get('id')}/analyses",
            params={"job": True},
            json={"job": job_input, "label": label},
        )
    else:
        job_input["destination"] = destination
        job = state.fw.post("/api/jobs/add", json=job_input)

    rprint(f"Job run started with ID: {job['_id']}")


def resolve_destination(
    fw: FWClient,
    destination_param: Optional[str],
    inputs: Dict,
    first_input: Optional[str],
    analysis: bool,
) -> Dict:
    """Resolve the destination container for a job.

    Args:
        fw: Flywheel client
        destination_param: User-provided destination parameter
        inputs: Dictionary of input files
        first_input: Name of the first input (if any)
        analysis: Whether this is an analysis job

    Returns:
        A dictionary to use as destination
    """
    if destination_param:
        dest_id = to_uid(destination_param, fw)
        return build_destination(get_container_by_id(dest_id, fw))

    if not inputs or not first_input:
        dest_id = to_uid(
            Prompt.ask(
                "No inputs provided. Please specify destination container",
                default="",
                show_default=False,
            ),
            fw,
        )
        return build_destination(get_container_by_id(dest_id, fw))

    if analysis:
        session_id = inputs[first_input].get("parents", {}).get("session")
        if not session_id:
            raise Error(
                f"Could not determine session for input '{first_input}'. Please specify a destination."
            )
        return build_destination(get_container_by_id(session_id, fw))

    parent_ref = inputs[first_input].get("parent_ref", {})
    if not parent_ref:
        raise Error(
            f"Could not determine parent for input '{first_input}'. Please specify a destination."
        )
    return parent_ref


def get_input_file(file_id: str, fw: FWClient) -> Any:
    """Get the value for a given ."""
    if not file_id:  # Handle empty inputs
        return None

    file_ = fw.get(f"/api/files/{file_id}")
    if not file_.file_id:
        raise Error(f"{file_id} is not a file.")
    return file_


def is_uid(uid: str) -> bool:
    """Check if a string is a valid UID."""
    return bool(re.match(r"^[a-f0-9]{24}$", uid))


def to_uid(name: str, fw: FWClient) -> str:
    """Convert a name to a UID."""
    if not name:  # Handle empty input
        return None

    if is_uid(name):
        return name
    else:
        try:
            found = lookup(name, fw)
            return found._id if not found.container_type == "file" else found.file_id
        except Exception:
            raise Error(f"Could not find container/file '{name}'.")


def build_destination(destination: dict):
    """Build the destination dictionary for a job."""
    return {
        "id": destination.get("_id"),
        "type": destination.get("container_type"),
    }
