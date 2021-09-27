"""Utilities for gear commands."""
import logging
from pathlib import Path

from flywheel_gear_toolkit.utils.manifest import Manifest, ManifestValidationError

from ...exceptions import Error

log = logging.getLogger(__name__)


def validate_manifest(workdir: Path) -> Manifest:
    """Validate manifest.json return manifest object if successful, fail otherwise."""
    manifest_path = Path(workdir) / "manifest.json"
    if not manifest_path.is_file():
        raise Error(f"A manifest is required in directory {workdir}")
    try:
        manifest = Manifest(manifest=manifest_path)
        manifest.validate()
    except ManifestValidationError as e:
        raise Error(e) from e

    return manifest
