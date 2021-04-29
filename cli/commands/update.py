"""CLI update command."""
import typing as t

import typer

from .. import __version__
from ..base import Exit
from ..net import get_core_client
from ..state import state
from ..update import get_latest_compatible_version, update_cli


def command(
    version: t.Optional[str] = typer.Argument(
        None,
        show_default=False,
        help=(
            "The version to update to. "
            "Defaults to less than equal to Flywheel Core MINOR.MAJOR."
        ),
    ),
) -> None:
    """Update CLI itself.

    Update to the latest version that compatible with Flywheel Core
    if no version specified or update to a specific version.

    IMPORTANT that specifying the version manually may result
    compatibility issues.
    """
    if not state.install_dir:
        msg = "CLI is not installed using its install script."
        raise Exit(code=1, msg=msg)

    if not version:
        client = get_core_client()
        core_version = client.api_version
        if core_version is None:
            raise Exit(code=1, msg="Could not determine Flywheel Core version.")
        version = get_latest_compatible_version(core_version)
        if not version:
            msg = f"No matching version found for Flywheel Core {core_version}."
            raise Exit(code=1, msg=msg)

    if version == __version__:
        raise Exit(msg="Already up to date.")

    update_cli(state.install_dir, version)

    typer.echo(f"Successfully updated CLI to {version}.")
