"""Gear Update module."""

import typing as t

from fw_client import ClientError, ServerError
from rich import print as rprint
from typer import Argument, Option, confirm

from ..containers import ContainerException
from ..exceptions import Error
from ..exchange.interface import ExchangeInterace
from ..state import get_state
from ..styles import green, yellow
from .install import get_gear_category, pull_private_docker_img
from .utils import GearCategory, get_gears_by_filter, upload_gear


def gear_update(
    gear_name: t.Optional[str] = Argument(
        None,
        help="Name of the gear to update. Required unless --all is specified.",
    ),
    all_gears: bool = Option(
        False,
        "--all",
        help="Update all installed gears to their latest versions from the exchange.",
    ),
    yes: bool = Option(
        False,
        "--yes",
        help="Skip confirmation for gear updates.",
    ),
) -> None:
    # ruff: noqa: PLR0913, PLR0912 (too many args / branches)
    """Update gears from the gear exchange.

    Specify a gear name to update a single gear, or use --all to update all installed gears.

    Examples:
        `gear update --all`
            Update all installed gears to their latest versions.

        `gear update my-gear`
            Update a specific gear to its latest version.

        `gear update my-gear --yes`
            Update a specific gear without confirmation.
    """
    state = get_state()
    exc = ExchangeInterace()

    if all_gears:
        # Update all gears
        _update_all_gears(state, exc, yes)
    elif gear_name:
        # Update specific gear
        _update_specific_gear(state, exc, gear_name, yes)
    else:
        # No gear name and no --all flag provided
        raise Error("Please specify a gear name or use --all to update all gears.")


def _update_all_gears(state, exc: ExchangeInterace, yes: bool) -> None:
    """Update all installed gears to their latest versions."""
    # Get all installed gears
    installed_gears = get_gears_by_filter("", state.fw, all_versions=False)

    if not installed_gears:
        rprint(yellow("No gears installed. Nothing to update."))
        return

    rprint(f"Found {len(installed_gears)} installed gears. Checking for updates...")

    # Get all gears from exchange
    try:
        exchange_gears = exc.list_all_gears()
    except Exception as e:
        raise Error(f"Failed to fetch gears from exchange: {e}")

    # Create a map of gear names to their latest versions in exchange
    exchange_map = {}
    for gear in exchange_gears:
        name = gear.get("name")
        if name not in exchange_map or gear.get("latest"):
            exchange_map[name] = gear

    updated_count = 0
    skipped_count = 0

    for installed_gear in installed_gears:
        gear_name = installed_gear["name"]
        current_version = installed_gear["version"]

        if gear_name not in exchange_map:
            rprint(yellow(f"  {gear_name}: Not found in exchange. Skipping."))
            skipped_count += 1
            continue

        exchange_gear = exchange_map[gear_name]
        latest_version = exchange_gear.get("version")

        if current_version == latest_version:
            rprint(f"  {gear_name}: Already at latest version ({latest_version})")
            skipped_count += 1
            continue

        # Check if latest version is already installed (but not the current one)
        filter_str_all = f"gear.name={gear_name},gear.version={latest_version}"
        all_installed = get_gears_by_filter(filter_str_all, state.fw, all_versions=True)

        if all_installed:
            rprint(
                yellow(
                    f"  {gear_name}: Latest exchange version ({latest_version}) already installed."
                )
            )
            skipped_count += 1
            continue

        rprint(f"  {gear_name}: {current_version} → {latest_version}")

        try:
            _install_gear_from_exchange(state, exc, gear_name, "latest", None, yes)
            updated_count += 1
        except Exception as e:
            rprint(yellow(f"  {gear_name}: Failed to update - {e}"))
            skipped_count += 1

    rprint(
        green(
            f"\nUpdate complete: {updated_count} updated, {skipped_count} skipped/unchanged"
        )
    )


def _update_specific_gear(
    state, exc: ExchangeInterace, gear_name: str, yes: bool
) -> None:
    """Update a specific gear to its latest version."""
    # Check if gear is installed
    filter_str = f"gear.name={gear_name}"
    installed = get_gears_by_filter(filter_str, state.fw, all_versions=False)

    if not installed:
        raise Error(
            f"Gear '{gear_name}' is not installed. Use 'gear install' to install it."
        )

    current_gear = installed[0]
    current_version = current_gear["version"]

    # Find latest version in exchange
    manifest = exc.find_gear(gear_name, version="latest")

    if not manifest:
        raise Error(f"Gear '{gear_name}' not found in exchange.")

    latest_version = manifest["gear"]["version"]

    if current_version == latest_version:
        rprint(
            yellow(f"{gear_name} is already at the latest version ({latest_version})")
        )
        return

    # Check if latest version is already installed (but not the current one)
    filter_str_all = f"gear.name={gear_name},gear.version={latest_version}"
    all_installed = get_gears_by_filter(filter_str_all, state.fw, all_versions=True)

    if all_installed:
        rprint(
            yellow(f"Latest exchange version ({latest_version}) is already installed.")
        )
        return

    rprint(f"Updating {gear_name}: {current_version} → {latest_version}")

    try:
        _install_gear_from_exchange(state, exc, gear_name, "latest", None, yes)
        rprint(green(f"Successfully updated {gear_name} to {latest_version}"))
    except Exception as e:
        raise Error(f"Failed to update {gear_name}: {e}")


def _install_gear_from_exchange(
    state,
    exc: ExchangeInterace,
    name: str,
    version: str,
    category: t.Optional[str],
    yes: bool,
) -> None:
    """Install/update a gear from the exchange."""
    manifest = exc.find_gear(name, version=version)

    if not manifest:
        raise Error(f"Failed to find manifest for {name}:{version}")

    gear_name = manifest["gear"]["name"]
    gear_version = manifest["gear"]["version"]

    conf_str = f"Found {gear_name}:{gear_version} manifest. Upload to site?"
    if not (yes or confirm(conf_str, default=True)):
        raise Error("Abandoned gear update. Exiting.")

    manifest["category"] = category or get_gear_category(manifest)

    try:
        private = manifest["gear"]["custom"]["flywheel"]["private"]
    except KeyError:
        private = False

    if private:
        rprint(
            yellow(
                "Manifest indicates gear is private. Attempting to pull docker image."
            )
        )
        try:
            client, image = pull_private_docker_img(manifest)
        except ContainerException as e:
            if "docker login" in e.err:
                raise Error(
                    "Failed to pull private gear image. Login to private docker registry with 'docker login' and retry."
                )
            raise Error(f"{e}\nFailed to pull private gear image.")
        try:
            upload_gear(state.fw, client, image, manifest)
        except (ClientError, ServerError) as e:
            raise Error(f"{e}\nUpload of {gear_name}:{gear_version} failed.")
    else:
        try:
            state.fw.post(f"/api/gears/{gear_name}", json=manifest)
        except (ClientError, ServerError) as e:
            raise Error(f"{e}\nUpload of {gear_name}:{gear_version} failed.")
