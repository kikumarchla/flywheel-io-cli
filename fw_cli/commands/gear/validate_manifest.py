"""Gear Validate Manifest module."""
import logging
from pathlib import Path

from rich import print as rprint
from typer import Argument

from .utils import validate_manifest

log = logging.getLogger(__name__)


def validate(path: Path = Argument(Path.cwd())):
    """Validate manifest in specified directory."""
    path = path.resolve()
    rprint(f"Validating manifest at {path / 'manifest.json'}")
    validate_manifest(path)
