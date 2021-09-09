"""Flywheel CLI package metadata and import-time click patching."""
import importlib.metadata as importlib_metadata

import typer.main
from click import Command, Group, HelpFormatter, MultiCommand, formatting
from typer import Typer
from typer.core import TyperGroup, _typer_format_options

from .utils import bold, cyan

__version__ = importlib_metadata.version(__name__)

APP_NAME = "fw-cli"
APP_VERSION = __version__
ENV_PREFIX = "FW_CLI"
VERSION_BANNER = f"Flywheel CLI version {cyan(APP_VERSION)}"
CONTEXT_SETTINGS = dict(help_option_names=["-h", "--help"], max_content_width=100)

orig_get_group = typer.main.get_group
orig_get_help = Command.get_help
orig_write_dl = HelpFormatter.write_dl
orig_wrap = formatting.wrap_text


class FWTyper(Typer):
    """Customized Typer with ctx settings and helper methods."""

    def __init__(self, **kwargs):
        """Init with custom ctx settings."""
        kwargs.setdefault("context_settings", CONTEXT_SETTINGS)
        super().__init__(**kwargs)
        self.cmd_names = []

    def add_command(self, cmd, **kwargs):
        """Add a command (typer/func) with custom ctx settings."""
        kwargs.setdefault("context_settings", CONTEXT_SETTINGS)
        if isinstance(cmd, Typer):
            name = kwargs.setdefault("name", cmd.info.name)
            self.add_typer(cmd, **kwargs)
        else:
            name = kwargs.setdefault("name", typer.main.get_command_name(cmd.__name__))
            self.command(**kwargs)(cmd)
        assert name, f"Cannot get command name for {cmd}"
        self.cmd_names.append(name)


def get_group(typer_inst):
    """Return click group for typer instance with cmd_names list."""
    group = orig_get_group(typer_inst)
    group.cmd_names = typer_inst.cmd_names
    return group


def get_help(self, ctx):
    """Return the command help text after some customization."""
    help_text = orig_get_help(self, ctx)
    help_text = help_text.replace("Usage:", f"{bold('USAGE')}\n ")  # usage header
    help_text = help_text.replace("  Examples:", bold("EXAMPLES"))  # examples header
    help_text = help_text.replace("required", cyan("required"))  # required arg/opt
    return f"{help_text}\n"  # end with an empty line


def list_commands(self, ctx):  # pylint: disable=unused-argument
    """Return the commands in the order they were added."""
    return getattr(self, "cmd_names", self.commands)


def click_format_options(self, ctx, formatter):
    """Output commands first and options second."""
    self.format_commands(ctx, formatter)
    Command.format_options(self, ctx, formatter)


def typer_format_options(self, ctx, formatter):  # pragma: no cover
    """Output commands first and options second."""
    self.format_commands(ctx, formatter)
    _typer_format_options(self, ctx=ctx, formatter=formatter)


def write_heading(self, heading):
    """Write help section headers bold and capitalized."""
    heading = bold(heading.upper())
    self.write(f"{'':>{self.current_indent}}{heading}\n")


def write_dl(self, rows, col_max=30, col_spacing=2):
    """Write definition lines (cmd/arg/opt) with the left col colorized."""
    rows = [(cyan(arg.replace(",", "")), text.rstrip(".")) for arg, text in rows]
    return orig_write_dl(self, rows, col_max, col_spacing)


def wrap_text(text, *args, **kwargs):
    """Wrap text but don't re-wrap the examples paragraph."""
    text = text.replace("Examples:", "\b\nExamples:")
    return orig_wrap(text, *args, **kwargs)


# patch typer to track command registration order
typer.main.get_group = get_group  # type: ignore
TyperGroup.format_options = typer_format_options  # type: ignore

# patch click to improve help texts
Command.get_help = get_help  # type: ignore
Group.list_commands = list_commands  # type: ignore
MultiCommand.format_options = click_format_options  # type: ignore
HelpFormatter.write_heading = write_heading  # type: ignore
HelpFormatter.write_dl = write_dl  # type: ignore
formatting.wrap_text = wrap_text  # type: ignore
