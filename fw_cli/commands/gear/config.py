"""Gear config module."""
# pylint: disable=raise-missing-from,too-many-locals
import json
import logging
import shutil
import textwrap
import typing as t
from pathlib import Path

from flywheel_gear_toolkit.utils.config import Config
from rich import print as rprint
from typer import Argument, Exit, Option

from ...exceptions import Error
from ...styles import green, header, red, yellow
from .utils import validate_config, validate_manifest

log = logging.getLogger(__name__)


def gear_config(  # pylint:disable=too-many-branches,too-many-statements,protected-access
    path: Path = Argument(
        Path.cwd(),
        help="Path to folder with manifest",
    ),
    create: bool = Option(
        False, "-c", "--create", help="Create config from manifest in `directory`."
    ),
    show: bool = Option(
        False, "-s", "--show", help="Show all config and input options."
    ),
    input_items: t.Optional[t.List[str]] = Option(
        None,
        "-i",
        "--input",
        help=(
            "Key value pair of <input_name>=<value>.\n"
            "Try --show option to see available values.\n"
            "Can be chained together: ex. -i test=val -i test1=/tmp/dicom.zip"
        ),
        metavar="<KEY>=<VALUE>",
    ),
    config_items: t.Optional[t.List[str]] = Option(
        None,
        "-c",
        "--config",
        help=(
            "Key value pair of <config_name>=<value>. \n"
            "Try --show option to see available values."
            "Can be chained together: ex. -c debug=true -c test1=my_val"
        ),
        metavar="<KEY>=<VALUE>",
    ),
) -> None:  # pylint: disable=protected-access
    """Build config.json for local gear running/testing.

    Summary:
        The `gear config` command can be used to
            * Create an initial config from default values,
            * Show possible config and input options
            * Customize configuration options and add file/api-key input(s)

    Details:
        File Inputs
            When you add a file input with `gear config -i
            <file_input>=<path/to/file>`, the `gear config` command populates a
            file in your current directory called `.input_map.json` that stores
            a dictionary mapping the location of the file on your computer to
            where it should be mounted to the gear.  When you use `gear run
            --prepare`, this `.input_map.json` file is used to populate the
            gear run directory.

        Config option types
            The manifest in the current directory is used to apply types to
            passed in config options, meaning you can set config options that
            have various types, such as
                * boolean   `gear config -c my_bool=true`
                * string    `gear config -c my_str='my long string'`
                * numbers   `gear config -c my_int=2` OR `gear config -c
                my_float=2.45`
                * arrays    `gear config -c my_array=1,2,3`
                    NOTE arrays are parsed by splitting on commas

    Examples:
        `gear config --create`
            Create config from default options in manifest.

        `gear config -c debug=true -i input_file=/home/flywheel/nifti1.nii.gz`
            Set the debug option to true and add a file input

        `gear config -i api_key=$my_api_key`
            Set input api key from environment
    """
    # Gear config create or update
    config = None
    manifest = validate_manifest(path, err=False)
    if create:
        if not manifest:
            raise Error(f"A manifest is required in directory {path}")
        saved = save_backup(path / "config.json")
        if saved:
            rprint(f"Config already exists, saved backup config to {saved.name}")
        config = Config.default_config_from_manifest(manifest)
        rprint(green("Config generated"))

    if show:
        manifest = validate_manifest(path, err=False)
        if not manifest:
            raise Error(
                "Could not find manifest in directory. "
                "Cannot show available parameters."
            )
        header("Available options:", thickness=1)
        header("Inputs:")
        for name, val in manifest.inputs.items():
            rprint(format_val(name, val))
        header("Config: ")
        for name, val in manifest.config.items():
            rprint(format_val(name, val))
        raise Exit()

    # Try to load config if not just generated
    if not config:
        rprint("Loading config.json")
        config = validate_config(path)

    if input_items:
        for input_val in input_items:
            try:
                name, val = input_val.split("=")
            except ValueError:
                raise Error(
                    f"Could not parse input {input_val}. "
                    "Please use <key>=<value> syntax."
                )

            # Allow adding api-key without manifest.
            if name in ["api_key", "api-key"]:
                rprint(f"Setting api-key input in {config._path}")  # type: ignore
                config.add_input("api-key", val, type_="api-key")  # type: ignore
                continue
            # Need manifest to update other inputs
            if not manifest:
                msg = f"Need manifest in current dir to update input {name}. Skipping"
                rprint(yellow(msg))
                continue
            if name not in manifest.inputs:
                rprint(yellow(f"Input '{name}' not in manifest, skipping."))
                continue
            rprint(f"Adding input {name} at {str(val)}")
            base = manifest.inputs.get(name, {}).get("base", "file")
            try:
                rprint(f"Setting {name} input in {config._path}")  # type: ignore
                config.add_input(name, str(val), type_=base)  # type: ignore
            except ValueError as err:
                raise Error(str(err))
            populate_input_map(
                path, val, config.inputs[name]["location"]["path"]  # type: ignore
            )
    if config_items:
        conf_update = {}
        for config_val in config_items:
            try:
                name, _, val = config_val.partition("=")
                if not val:
                    raise ValueError
            except ValueError:
                raise Error(
                    f"Could not parse config {config_val}. "
                    "Please use <key>=<value> syntax."
                )
            if not manifest:
                msg = f"Need manifest in current dir to update config {name}. Skipping"
                rprint(yellow(msg))
                continue
            definition = manifest.config.get(name)  # type: ignore
            if not definition:
                msg = f"Config value {name} not present in manifest. Not setting."
                rprint(yellow(msg))
                continue
            val = handle_config_def(name, val, definition)
            msg = (
                f"Setting {name} config value in {config._path} "  # type: ignore
                f"to {val} ({type(val)})"
            )
            rprint(green(msg))
            conf_update[name] = val
        config.update_config(conf_update)  # type: ignore
    if config:
        write_path = (path / "config.json").resolve()
        config.to_json(write_path)
        rprint(green(f"Config written to {write_path}"))


def format_val(name: str, val: t.Dict[str, str]) -> str:
    """Helper function pretty format manifest input/config options."""
    title = f"* Name: {name}\n"
    if "base" in val:
        details = f"- Type: {val.get('base')}\n"
        if val.get("base") == "file":
            details += f"- Allowed File Types: {val.get('type')}\n"
    else:
        details = f"- Type: {val.get('type')}\n"
    if "description" in val:
        details += "- Description: "
        details += "\n\t".join(textwrap.wrap(val.get("description", ""), width=70))
        details += "\n"
    if "optional" in val:
        details += f"- Optional: {val.get('optional')}\n"
    if "default" in val:
        details += f"- Default: {val.get('default')}\n"
    return title + textwrap.indent(details, prefix="  ")


def populate_input_map(path, local_path, docker_path):
    """Populate a map of local inputs to gear inputs."""
    input_map_f = (path / ".input_map.json").resolve()
    input_map = {}
    try:
        with open(input_map_f, "r", encoding="utf-8") as obj:
            input_map = json.load(obj)
    except FileNotFoundError:
        input_map_f.parents[0].mkdir(parents=True, exist_ok=True)
        input_map_f.touch()
    except json.JSONDecodeError:  # pragma: no cover
        log.debug(f"Can't decode input map at {input_map_f}")
    input_map.update({docker_path: local_path})

    with open(input_map_f, "w", encoding="utf-8") as obj:
        json.dump(input_map, obj)


def save_backup(conf):
    """Helper function to save backup config.json."""
    if conf.exists() and conf.is_file():
        check_path = conf.parents[0] / "config.json.back"
        shutil.move(str(conf), str(check_path))
        return check_path
    return None


def handle_config_def(name: str, val_str: str, definition: dict) -> t.Any:
    """Helper to handle definition of config option in the manifest.

    Tries to check whether value is allowed, and return properly typed value

    Raises:
        ValueError: Only if an option _can_ be typed, and is explicitely not
        allowed by an enum value.
    """
    # NOTE: Alot of this could probably done by just validating the input
    # against the jsonschema def in the manifest, but type conversion from
    # string needs to happen first, and I don't see a straightforward way to
    # decouple checking validity and type checking... - Nate
    type_def = definition.get("type")
    enum_def = definition.get("enum")
    val: t.Any = val_str
    # Check if given value is allowed in enum options.
    def _check_enum(x):
        if not enum_def:
            return
        if x not in enum_def:
            raise ValueError(
                f"Config option {name}: given value {val_str} not in "
                f"allowed values {enum_def}"
            )

    # Default to str if no type is defined
    if not type_def:
        _check_enum(val_str)
        return val
    # Simple types
    if type_def == "string":
        val = str(val_str)
    elif type_def == "boolean":
        val = bool(val_str)
    # Number can be float or int in python, try converting as int first, then
    # fallback to float, finally to string.
    elif type_def == "number":
        try:
            val = int(val)
        except ValueError:
            try:
                val = float(val)
            except ValueError:
                msg = (
                    f"Cannot convert '{name}' with value '{val_str}' to "
                    "number, leaving as string."
                )
                rprint(red(msg))
    # Convert/validate every value in array recursively
    elif type_def == "array":
        item_def = definition.get("items", {})
        val = [
            handle_config_def(f"{name}[{i}]", it, item_def)
            for i, it in enumerate(val_str.split(","))
        ]
        return val
    else:
        msg = f"JSON-schema type {type_def}, not handled. " "defaulting to string"
        rprint(red(msg))
    # After type inference check enum options again
    _check_enum(val)
    return val
