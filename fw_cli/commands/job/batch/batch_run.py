"""Batch Run module."""

from enum import Enum
from typing import Any, Dict, List

from fw_client import FWClient
from fw_gear.manifest import Manifest
from fw_utils import AttrDict
from rich import print as rprint
from typer import Argument, Option, confirm

from ....exceptions import Error
from ....state import get_state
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


def batch_run(
    gear_name: str = Argument(help="Name of the gear to run."),
    gear_version: str = Argument(help="Version of the gear to run."),
    containers: List[str] = Argument(
        ...,
        help="List of container paths or IDs. Paths must be in the format 'fw://<group>/<project>/<subject>/<session>/<acquisition>'.",
    ),
    modify_config: bool = Option(
        False,
        "-m",
        "--modify-config",
        help="Modify gear configuration before running. [default: False]",
    ),
    optional_policy: OptionalInputPolicy = Option(
        "ignored",
        "-o",
        "--optional-input-policy",
        help="Policy for handling optional input files. [default: 'ignored']",
    ),
    yes: bool = Option(
        False,
        "-y",
        "--yes",
        help="Automatically answer yes to all prompts. [default: False]",
    ),
) -> None:
    # ruff: noqa: PLR0913 (too many args)
    """Run a batch job with the specified gear and container.

    This command runs a batch job, executing a gear across multiple containers
    simultaneously.

    By default, the gear’s configuration values remain unchanged. However, you can use
    the `-m/--modify-config` option to modify them. When this option is used, you will be
    prompted to adjust each configuration value before execution. If a gear has a required
    configuration option for which no default value is provided, you will be prompted to
    enter a value.

    The `optional-input-policy` option determines how optional input files are handled during the batch run:
    - `ignored` (default): The gear runs without an optional input file.
    - `flexible`: The gear runs and populates the optional input if a matching file is
      found.
    - `required`: The gear only runs in containers where a matching file is found for
      the optional input.

    Containers may be specified in any of the following formats:
    * A Flywheel container ID
    * A Flywheel path (i.e. `fw://<group>/<project>/<subject>/<session>/<acquisition>`)
        * The "fw://" portion of the string may be omitted.

    Examples:
        `fw-beta job batch_run gear_name 1.0.0 'fw://path/to/container1' 'fw://container2'`
            Run a batch job with the specified gear and containers.

        `fw-beta job batch_run gear_name 1.0.0 'fw://path/to/container' -m`
            Modify the gear configuration before running.

        `fw-beta job batch_run gear_name 1.0.0 'fw://path/to/container' -o flexible`
            Handle optional input files flexibly.

        `fw-beta job batch_run gear_name 1.0.0 'fw://path/to/container' -y`
            Automatically answer yes to all prompts.
    """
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
    container: AttrDict, fw: FWClient, has_input: bool
) -> List[Dict[str, Any]]:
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
