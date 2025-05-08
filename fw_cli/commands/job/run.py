"""Batch Run module."""

import re
from datetime import datetime
from typing import Any, Dict, Optional

from fw_client import FWClient
from fw_gear.manifest import Manifest
from rich import print as rprint
from typer import Argument, Option, prompt

from ...exceptions import Error
from ...state import get_state
from ..gear.utils import (
    get_container_by_id,
    get_gear_doc_by_id,
)
from .utils import get_gear_id, lookup, populate_config


def job_run(
    gear_name: str = Argument(help="Name of the gear to run."),
    gear_version: str = Argument(help="Version of the gear to run."),
    modify_config: bool = Option(
        False,
        "-m",
        "--modify-config",
        help="Modify gear configuration before running. [default: False]",
    ),
    destination_param: str = Option(
        None,
        "-d",
        "--destination",
        help="Destination for the job. [default: None]",
    ),
    yes: bool = Option(
        False,
        "-y",
        "--yes",
        help="Automatically answer yes to all prompts. [default: False]",
    ),
) -> None:
    """Run a job with the specified gear.

    This command runs a job on a Flywheel site using the specified gear and version.
    The user will be prompted to provide input files and configuration values.

    By default, the gear's configuration values remain unchanged. However, you can use
    the `-m/--modify-config` option to modify them. When this option is used, you will be
    prompted to adjust each configuration value before execution. If a gear has a required
    configuration option for which no default value is provided, you will be prompted to
    enter a value.

    A destination container can be specified using the `-d/--destination` option. If not provided,
    the destination will be determined based on the input files. For an analysis job, the destination
    by default will be the session of the first input file. For a non-analysis job, the destination
    will be the parent of the first input file.

    Note that input files and destination containers may be specified in any of the following formats:
      * A Flywheel container / file ID
      * A Flywheel path (i.e. `fw://<group>/<project>/<subject>/<session>/<acquisition>`)
        * The "fw://" portion of the string may be omitted.

    Examples:
      fw-beta job run gear_name 1.0.0
          Run a job with the specified gear.

      fw-beta job run gear_name 1.0.0 -m
          Modify the gear configuration before running.

      fw-beta job run gear_name 1.0.0 -d fw://path/to/container
          Specify the destination container for the job.

      fw-beta job run gear_name 1.0.0 -y
          Automatically answer yes to all prompts.
    """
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
            prompt(
                f"Value for '{input_name}' input ({'optional' if optional else 'required'})",
                default="" if optional else None,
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
            prompt(
                "No inputs provided. Please specify destination container",
                default=None,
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
