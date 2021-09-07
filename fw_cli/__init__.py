"""Flywheel CLI package metadata and import-time click patching."""
import importlib.metadata as importlib_metadata

from click import Command, Group, HelpFormatter, formatting

from .utils import bold, cyan

__version__ = importlib_metadata.version(__name__)

APP_NAME = "fw-cli"
APP_VERSION = __version__
ENV_PREFIX = "FW_CLI"
VERSION_BANNER = f"Flywheel CLI version {cyan(APP_VERSION)}"

orig_get_help = Command.get_help
orig_write_dl = HelpFormatter.write_dl
orig_wrap = formatting.wrap_text


def get_help(self, ctx):
    """Return the command help text after some customization."""
    help_text = orig_get_help(self, ctx)
    help_text = help_text.replace("Usage:", f"{bold('USAGE')}\n ")  # usage header
    help_text = help_text.replace("  Examples:", bold("EXAMPLES"))  # examples header
    help_text = help_text.replace("required", cyan("required"))  # arg/opt required
    return f"{help_text}\n"  # end with an empty line


def list_commands(self, ctx):  # pylint: disable=unused-argument
    """Return the commands in the order they were added."""
    return self.commands


def format_options(self, ctx, formatter):
    """Output commands first and options second."""
    self.format_commands(ctx, formatter)
    Command.format_options(self, ctx, formatter)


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


# patch click to improve help texts
Command.get_help = get_help  # type: ignore
Group.list_commands = list_commands  # type: ignore
Group.format_options = format_options  # type: ignore
HelpFormatter.write_heading = write_heading  # type: ignore
HelpFormatter.write_dl = write_dl  # type: ignore
formatting.wrap_text = wrap_text  # type: ignore
