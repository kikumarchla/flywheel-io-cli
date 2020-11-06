"""CLI update command."""
import typing as t

import typer

from cli import __version__
from cli.config import load_config
from cli.net import get_core_client
from cli.update import get_latest_compatible_version, update_cli


def command(
    version: t.Optional[str] = typer.Argument(
        None,
        show_default=False,
        help=(
            "The version to update to. "
            "Defaults to less than equal to Flyhweel Core MINOR.MAJOR."
        ),
    ),
) -> None:
    """Update CLI itself.

    Update to the latest version that compatible with Flywheel Core
    if no version specified or update to a specific version.

    IMPORTANT that specifying the version manually may result
    compatibility issues.
    """
    config = load_config()
    if not config.install_dir:
        typer.secho(
            "ERROR: CLI is not installed using its install script.",
            fg=typer.colors.RED,
        )
        raise typer.Exit(code=1)

    if not version:
        client = get_core_client()
        core_version = client.get("/version").release
        version = get_latest_compatible_version(core_version)
        if not version:
            typer.secho(
                f"ERROR: No matching version found for Flywheel Core {core_version}.",
                fg=typer.colors.RED,
            )
            raise typer.Exit(code=1)

    if version == __version__:
        typer.echo("Already up to date.")
        raise typer.Exit()

    update_cli(config.install_dir, version)

    typer.echo(f"Successfully updated CLI to {version}.")
