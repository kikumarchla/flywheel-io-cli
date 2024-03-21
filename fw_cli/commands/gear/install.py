"""Gear Install module."""

from fw_client import ClientError, ServerError
from rich import print as rprint
from typer import Option, confirm, prompt

from ...exceptions import Error
from ...exchange.interface import ExchangeInterace
from ...state import get_state
from ...styles import yellow
from .utils import GearCategory, get_gears_by_filter


def gear_install(
    name: str = Option(
        None,
        "-n",
        "--name",
        prompt=True,
        help="The name of the gear to install.",
    ),
    version: str = Option(
        "latest",
        "-v",
        "--version",
        prompt=True,
        help=(
            "Version of the gear to install. " "Latest version pulled if unspecified."
        ),
    ),
    category: GearCategory = Option(
        None,
        "-c",
        "--category",
        help=(
            "Gear category. Overwrites value found in manifest "
            ".custom.gear-builder.category\n"
            f"One of ({'|'.join(GearCategory)})"
        ),
    ),
    yes: bool = Option(
        False,
        "--yes",
        help=("Skip confirmation for gear installation."),
    ),
) -> None:
    """Install a gear from the gear exchange."""
    state = get_state()

    filter_str = f"gear.name={name},gear.version={version}"

    if (version != "latest") and get_gears_by_filter(filter_str, state.fw):
        rprint(yellow(f"{name}:{version} is already installed. Exiting."))
        return

    exc = ExchangeInterace()

    manifest = exc.find_gear(name, version=version)

    if manifest:
        gear_name = manifest["gear"]["name"]
        gear_version = manifest["gear"]["version"]
        new_filter_str = f"gear.name={gear_name},gear.version={gear_version}"

        if category:
            gear_category = category
        else:
            try:
                gear_category = manifest["gear"]["custom"]["gear-builder"]["category"]
            except KeyError:
                gear_category = prompt(
                    "Could not determine category from manifest, "
                    f'please enter category (one of [{"|".join(GearCategory)}])',
                    type=GearCategory,
                )
        manifest["category"] = gear_category

        if (version == "latest") and get_gears_by_filter(new_filter_str, state.fw):
            rprint(yellow(f"Latest {gear_name} gear is already installed. Exiting."))
            return

        conf_str = f"Found {gear_name}:{gear_version} manifest. Upload to site?"
        if yes or confirm(conf_str):
            try:
                state.fw.post(f"/api/gears/{gear_name}", json=manifest)
                rprint(f"Upload of {gear_name}:{gear_version} succeeded.")
            except (ClientError, ServerError) as e:
                raise Error(f"{e}\nUpload of {gear_name}:{gear_version} failed.")
        else:
            raise Error("Abandoned gear upload to site. Exiting.")
    else:
        raise Error("Failed to find manifest. Exiting.")
