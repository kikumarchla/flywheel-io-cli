import logging
import typing as t
from pathlib import Path

from flywheel_gear_toolkit.utils.manifest import Manifest, ManifestValidationError
from rich import print as rprint
from typer import Option

from ...styles import red

log = logging.getLogger(__name__)


def gear_options(
    version: str = Option(
        "",
        "--version",
        is_flag=False,
        flag_value="show",
        help="Show or update gear version in current directory and exit",
    ),
    validate: bool = Option(
        False, "--validate", help="Validate gear manifest in current directory and exit"
    ),
) -> None:
    manifest_file = Path.cwd() / "manifest.json"
    manifest = None
    if manifest_file.exists() and manifest_file.is_file():
        try:
            manifest = Manifest(manifest=manifest_file)
        except ManifestValidationError:
            log.debug(f"Exception reading manifest at {manifest_file}", exc_info=True)
    if version:
        if not manifest:
            rprint(red(f"No gear manifest found in {Path.cwd()}. Exiting"))
            return
        if version == "show":
            rprint(f"Current version: {manifest.name}:{manifest.version}")
            return
        update_gear_version(manifest, version)
    if validate:
        if not manifest:
            rprint(red(f"No gear manifest found in {Path.cwd()}. Exiting"))
            return
        rprint(f"Validating manifest at {manifest_file}")
        manifest.validate()


# https://semver.org/#is-there-a-suggested-regular-expression-regex-to-check-a-semver-string
semver_re = (
    r"(?P<major>0|[1-9]\d*)\.(?P<minor>0|[1-9]\d*)\.(?P<patch>0|[1-9]\d*)"
    r"(?:-(?P<prerelease>(?:0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*)"
    r"(?:\.(?:0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*))*))?"
    r"(?:\+(?P<buildmetadata>[0-9a-zA-Z-]+(?:\.[0-9a-zA-Z-]+)*))?"
)

# Allow wrapped algorithms to be whatever
fw_semver_re = fr"^{semver_re}_.*$"


def update_gear_version(manifest: Manifest, version):
    pass
