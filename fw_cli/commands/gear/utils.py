"""Utilities for gear commands."""
import logging
import typing as t
from pathlib import Path

from flywheel_gear_toolkit.utils.config import Config, ConfigValidationError
from flywheel_gear_toolkit.utils.manifest import Manifest, ManifestValidationError

from ...exceptions import Error

log = logging.getLogger(__name__)

# Ignore coverage for now
def validate_manifest(
    workdir: Path, err: bool = True
) -> t.Optional[Manifest]:  # pragma: no cover
    """Validate manifest.json return manifest object if successful, fail otherwise."""
    manifest_path = Path(workdir) / "manifest.json"
    if not manifest_path.is_file():
        if err:
            raise Error(f"A manifest is required in directory {workdir}")
        return None
    try:
        manifest = Manifest(manifest=manifest_path)
        manifest.validate()
    except ManifestValidationError as e:
        raise Error(str(e)) from e
    return manifest


def validate_config(
    workdir: Path, err: bool = True
) -> t.Optional[Config]:  # pragma: no cover
    """Validate config.json, return config object if successful fail otherwise."""
    config_path = Path(workdir) / "config.json"

    if not config_path.is_file():
        if err:
            raise Error(
                "A config must be present.  If you want to create a config for "
                "your gear, please run `gear config --create`"
            )
        return None
    try:
        conf = Config(path=config_path)
    except ConfigValidationError as e:
        raise Error(str(e)) from e
    return conf
