"""Flywheel CLI package metadata and import-time click patching."""
import importlib.metadata as importlib_metadata
import re

import typer.main
from click import Command, Group, HelpFormatter, MultiCommand, formatting
from typer import Typer
from typer.core import TyperGroup, _typer_format_options

from .utils import bold, cyan, under

__version__ = importlib_metadata.version(__name__)

APP_NAME = "fw-cli"
APP_VERSION = __version__
ENV_PREFIX = "FW_CLI"
VERSION_BANNER = f"Flywheel CLI version {cyan(APP_VERSION)}"
CONTEXT_SETTINGS = dict(help_option_names=["-h", "--help"], obj={})

orig_get_group = typer.main.get_group
orig_get_help = Command.get_help
orig_write_dl = HelpFormatter.write_dl

header_re = re.compile(r"\n  ([^\n]+):\n")
header_repl = lambda m: f"\n{bold(m.group(1).upper())}\n"
under_re = re.compile(r"(\W)_([^_]+)_(\W)")
under_repl = lambda m: fr"{m.group(1)}{under(m.group(2))}  {m.group(3)}"


class FWTyper(Typer):
    """Customized Typer with ctx settings and helper methods."""

    def __init__(self, **kwargs):
        """Init with custom ctx settings."""
        ctx = kwargs.get("context_settings", {})
        kwargs["context_settings"] = {**CONTEXT_SETTINGS, **ctx}
        super().__init__(**kwargs)
        self.cmd_names = []

    def add_command(self, cmd, **kwargs):
        """Add a command (typer/func) with custom ctx settings."""
        ctx = kwargs.get("context_settings", {})
        kwargs["context_settings"] = {**CONTEXT_SETTINGS, **ctx}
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
    help_text = header_re.sub(header_repl, help_text)  # custom headers
    help_text = under_re.sub(under_repl, help_text)  # underlines
    help_text = help_text.replace("Usage:", f"{bold('USAGE')}\n ")  # usage header
    help_text = help_text.replace("required", cyan("required"))  # required arg/opt
    help_text = re.sub(r"([\W])_([^_]+)_([\W])", under(r"\1"), help_text)  # underline
    for regex, repl in ctx.obj.get("help_repl", {}).items():
        help_text = re.sub(regex, repl, help_text)  # pragma: no cover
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


def wrap_text(  # pylint: disable=unused-argument
    text: str,
    width: int = 78,
    initial_indent: str = "",
    subsequent_indent: str = "",
    preserve_paragraphs: bool = False,
):
    """Disable text wrapping to preserve the formatting within docstings."""
    # TODO add test to ensure every help text line's length fits 80 chars
    # NOTE still need to indent - doing that with a simple regex here
    return initial_indent + re.sub(r"\n(\S)", fr"\n{subsequent_indent}\1", text)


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
