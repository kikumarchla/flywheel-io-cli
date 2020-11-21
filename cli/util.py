"""Utility functions."""
import functools
import inspect
import os
import re
import sys
import typing as t
from pathlib import Path

import orjson
import typer
from pydantic import BaseSettings

text_blue = functools.partial(typer.style, fg=typer.colors.BLUE)
text_green = functools.partial(typer.style, fg=typer.colors.GREEN)
text_red = functools.partial(typer.style, fg=typer.colors.RED)
text_yellow = functools.partial(typer.style, fg=typer.colors.YELLOW)


def validate_api_key(api_key: str) -> None:
    """Validate the format of the api key.

    Raise assertion error if the format is wrong.
    """
    match = re.match(r"(?P<host>[^:]+)(:(?P<port>\d+))?:(?P<key>)", api_key)
    assert match, "Invalid api key format, expected in '<host>:<key>' format."


def hrsize(size: int) -> t.Tuple[str, str]:
    """Return human-readable file size for given number of bytes."""
    decimals, unit = 0, "B"
    for unit in "BKMGTPEZY":
        decimals = 0 if unit == "B" or round(size) > 9 else 1
        if round(size) < 100 or unit == "Y":
            break
        size /= 1024  # type: ignore
    return f"{size:.{decimals}f}", unit


def user_data_dir(app_name: str) -> Path:
    """Return full path to the user-specific data dir for the given app name.

    unix: ~/.local/share/{app_name}
    darwin: ~/Library/Application Support/{app_name}

    Support $XDG_DATA_HOME for Unix.
    """
    if sys.platform == "darwin":
        path = Path("~/Library/Application Support/")
    else:
        path = Path(os.getenv("XDG_DATA_HOME", "~/.local/share"))

    return path.expanduser() / app_name


def user_config_dir(app_name: str) -> Path:
    """Return full path to the user-specific config dir for the given app name.

    unix: ~/.config/{app_name}
    darwin: user_data_dir

    Support $XDG_CONFIG_HOME for Unix.
    """
    if sys.platform == "darwin":
        path = user_data_dir(app_name)
    else:
        path = Path(os.getenv("XDG_CONFIG_HOME", "~/.config")).expanduser() / app_name

    return path


def load_json_file(file_path: t.Union[str, Path]) -> dict:
    """Load the given json file."""
    path = Path(file_path).expanduser()
    if not path.is_file():
        return {}
    return orjson.loads(path.read_text())  # pylint: disable=c-extension-no-member


def write_json_file(file_path: t.Union[str, Path], content: dict) -> None:
    """Dump the given dict and write into the given file."""
    path = Path(file_path).expanduser()
    if not path.is_file():
        path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(
        # pylint: disable=c-extension-no-member
        orjson.dumps(content, option=orjson.OPT_INDENT_2)
    )


def document_settings(settings_cls):
    """Extend function docstring decorator based on BaseSettings subclass.

    Adds available environment variables to the docstring by extracting
    field environment variables from the given pydantic BaseSettings subclass.
    """
    assert issubclass(settings_cls, BaseSettings)
    doc = ""

    for field in settings_cls.__fields__.values():
        field_info = field.field_info
        env_names = list(field_info.extra.get("env_names"))
        env_name = env_names[0].upper()
        doc += f"\n- {env_name}"
        if field_info.description:
            doc += f": {field_info.description}"
        if field.default:
            doc += f" [{field.default}]"

    if doc:
        doc = "\n\nEnvironment variables:" + doc

    def settings_(func):
        func.__doc__ = inspect.getdoc(func) + doc

        @functools.wraps(func)
        def wrapper(*args, **kwds):
            return func(*args, **kwds)

        return wrapper

    return settings_
