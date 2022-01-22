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
from rich.markup import escape
from typer import Argument, CallbackParam, Context, Exit, Option
from typer.main import get_click_param
from typer.models import ParamMeta

from ...exceptions import Error
from ...styles import green, header, yellow
from .utils import validate_config, validate_manifest

log = logging.getLogger(__name__)

JSON_MAPPING = {
    "string": str,
    "boolean": bool,
    "number": float,
    "integer": int,
}


def format_help(text: str) -> str:
    """Helper to format help text."""
    return escape("\n".join(textwrap.wrap(text, width=80)))


def load_options(ctx: Context, param: CallbackParam, path: Path):
    err = f"Manifest in {path} is invalid. Won't render config/input options"
    try:
        manifest = validate_manifest(path, err=False)
    except ValueError as exc:
        rprint(yellow(err))
        return path
    if not manifest:
        rprint(yellow(err))
        return path
    for name, val in manifest.inputs.items():
        base = val.get("base", "")
        opt = Option(
            None,
            help=format_help(val.get("description", "")),
        )
        param_raw = ParamMeta(
            name=name, default=opt, annotation=(Path if base == "file" else str)
        )
        param, _ = get_click_param(param_raw)
        ctx.command.params.append(param)
    for name, val in manifest.config.items():
        base = val.get("base", "")
        default = val.get("default", None)
        if isinstance(default, str):
            default = escape(default)
            default = default.replace("[", r"\[")
        opt = Option(
            default,
            # help=format_help(val.get('description','')),
        )
        param_raw = ParamMeta(
            name=name, default=opt, annotation=JSON_MAPPING.get(val.get("type"), str)
        )
        param, _ = get_click_param(param_raw)
        ctx.command.params.append(param)
    return path


def gear_config(  # pylint:disable=too-many-branches,too-many-statements,protected-access
    ctx: Context,
    path: Path = Argument(
        Path.cwd(),
        callback=load_options,
        is_eager=True,
        help="Path to folder with manifest",
    ),
    name: str = Option("test", "-n", metavar="test", help="name", show_default=True),
    create: bool = Option(False, help="Create config from manifest in `directory`."),
    show: bool = Option(False, help="Show all config and input options."),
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
        term_width, _ = shutil.get_terminal_size()
        header("Available options:", thickness=1)
        header("Inputs:")
        for name, val in manifest.inputs.items():
            rprint(format_val(name, val, term_width))
        header("Config: ")
        for name, val in manifest.config.items():
            rprint(format_val(name, val, term_width))
        raise Exit()

    # Try to load config if not just generated
    if not config:
        rprint("Loading config.json")
        config = validate_config(path)

    if ctx.args:
        print(ctx.args)


#        for input_val in input_items:
#            try:
#                name, val = input_val.split("=")
#            except ValueError:
#                raise Error(
#                    f"Could not parse input {input_val}. "
#                    "Please use <key>=<value> syntax."
#                )
#
#            # Allow adding api-key without manifest.
#            if name in ["api_key", "api-key"]:
#                rprint(f"Setting api-key input in {config._path}")  # type: ignore
#                config.add_input("api-key", val, type_="api-key")  # type: ignore
#                continue
#            # Need manifest to update other inputs
#            if not manifest:
#                msg = f"Need manifest in current dir to update input {name}. Skipping"
#                rprint(yellow(msg))
#                continue
#            if name not in manifest.inputs:
#                rprint(yellow(f"Input '{name}' not in manifest, skipping."))
#                continue
#            rprint(f"Adding input {name} at {str(val)}")
#            base = manifest.inputs.get(name, {}).get("base", "file")
#            try:
#                rprint(f"Setting {name} input in {config._path}")  # type: ignore
#                config.add_input(name, str(val), type_=base)  # type: ignore
#            except ValueError as err:
#                raise Error(str(err))
#            populate_input_map(
#                path, val, config.inputs[name]["location"]["path"]  # type: ignore
#            )
#    if config_items:
#        conf_update = {}
#        for config_val in config_items:
#            try:
#                name, val = config_val.split("=")
#            except ValueError:
#                raise Error(
#                    f"Could not parse config {config_val}. "
#                    "Please use <key>=<value> syntax."
#                )
#            if not manifest:
#                msg = f"Need manifest in current dir to update config {name}. Skipping"
#                rprint(yellow(msg))
#                continue
#            if not manifest.config.get(name):
#                msg = f"Config value {name} not present in manifest. Not setting."
#                rprint(yellow(msg))
#                continue
#            msg = f"Setting {name} config value in {config._path}"  # type: ignore
#            rprint(green(msg))
#            conf_update[name] = val
#        config.update_config(conf_update)  # type: ignore
#    if config:
#        write_path = (path / "config.json").resolve()
#        config.to_json(write_path)
#        rprint(green(f"Config written to {write_path}"))


def format_val(name: str, val: t.Dict[str, str], term_width: int) -> str:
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
        details += "\n\t".join(
            textwrap.wrap(val.get("description", ""), width=(term_width - 4))
        )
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
