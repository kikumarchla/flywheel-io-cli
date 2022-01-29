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
from ...styles import green, header, yellow
from .utils import validate_config, validate_manifest

log = logging.getLogger(__name__)


JS_TYPES: dict[str, t.Tuple] = {
    "string": (str,),
    "number": (int, float),
    "boolean": (bool,),
}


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
    """Add main config entry."""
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
            val = get_typed(val, definition)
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


def get_typed(val_str: str, definition: dict) -> t.Any:
    """Helper to get properly typed config value from manifest spec."""
    type_def = definition.get("type")
    val = val_str
    # Default to str if no type is defined
    if not type_def:
        return val
    if type_def not in JS_TYPES:
        msg = f"JSON-schema type {type_def}, not handled. " "defaulting to string"
        rprint(yellow(msg))
        return val
    for type_ in JS_TYPES.get(type_def):  # type: ignore
        try:
            val = type_(val)
        except ValueError:
            log.debug(
                f"Error converting {val} into type {type_}",
                exc_info=True,
            )
            continue
    return val
