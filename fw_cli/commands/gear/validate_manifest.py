"""Gear Validate Manifest module."""
import logging
from pathlib import Path

from typer import Argument, echo

from .utils import validate_manifest

log = logging.getLogger(__name__)


def validate(path: Path = Argument(Path.cwd())):
    """Validate manifest in specified directory."""
    path = path.resolve()
    echo(f"Validating manifest at {path / 'manifest.json'}")
    validate_manifest(path)
