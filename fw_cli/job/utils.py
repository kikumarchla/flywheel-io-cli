"""Utilities for job commands."""

from http import HTTPStatus

from fw_client import ClientError, FWClient
from fw_gear.config import Config
from fw_gear.manifest import Manifest
from rich.prompt import Confirm, Prompt

from ..utils import split_path
from ..exceptions import Error
from ..gear.utils import (
    get_gears_by_name_or_label,
)


def populate_config(manifest: Manifest, modify: bool, yes: bool) -> Config:
    """Populate the gear configuration based on the manifest."""
    config = Config.default_config_from_manifest(manifest)
    if modify:
        if yes or Confirm.ask("Modify gear configuration?", default=True):
            for opt_name, opt_details in manifest.config.items():
                current_val = config.opts.get(opt_name)
                new_val = Prompt.ask(
                    f"New value for '{opt_name}'",
                    default=str(current_val) if current_val is not None else "",
                )
                config.opts[opt_name] = new_val
    else:
        for opt_name, opt_details in manifest.config.items():
            if (
                not opt_details.get("optional", True)
                or config.opts.get(opt_name) is None
            ):
                config.opts[opt_name] = Prompt.ask(
                    f"Value for required option '{opt_name}'"
                )
    return config


def get_gear_id(gear_name: str, gear_version: str, fw: FWClient) -> str:
    """Get the gear ID for a given gear name and version."""
    gear_list = get_gears_by_name_or_label(
        gear_name, f"gear.version={gear_version}", fw
    )
    if len(gear_list) != 1:
        raise Error(f"Gear {gear_name}:{gear_version} not found.")
    return gear_list[0]["id"]


def lookup(path: str, fw: FWClient) -> dict:
    """Lookup a container or file by name."""
    path = split_path(path) if isinstance(path, str) else path  # type: ignore
    try:
        response = fw.post("/api/lookup", json={"path": path})
    except ClientError as exc:  # pragma: no cover
        if exc.status_code in [HTTPStatus.NOT_FOUND, HTTPStatus.FORBIDDEN]:
            return None
        raise
    return response
