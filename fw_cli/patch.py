"""Patch Click and Typer for customized help texts."""
import re
import webbrowser
from typing import List

import rich
import typer
import typer.main
from click import Command, Context, Group, HelpFormatter, Option, Parameter, formatting
from typer.completion import completion_init
from typer.core import TyperGroup, _typer_format_options

from .styles import bold, cyan, to_ansi, underline

completion_init()


class FWTyper(typer.Typer):
    """Customized Typer with ctx settings and helper methods."""

    fw_ctx = dict(help_option_names=["-h", "--help"], obj={})

    def __init__(self, **kwargs):
        """Init with custom ctx settings."""
        ctx = kwargs.get("context_settings", {})
        kwargs["context_settings"] = {**self.fw_ctx, **ctx}
        kwargs.setdefault("no_args_is_help", True)
        super().__init__(**kwargs)
        self.cmd_names = []

    def add_command(self, cmd, **kwargs):
        """Add a command (typer/func) with custom ctx settings."""
        ctx = kwargs.get("context_settings", {})
        kwargs["context_settings"] = {**self.fw_ctx, **ctx}
        if isinstance(cmd, typer.Typer):
            name = kwargs.setdefault("name", cmd.info.name)
            self.add_typer(cmd, **kwargs)
        else:
            name = kwargs.setdefault("name", typer.main.get_command_name(cmd.__name__))
            self.command(**kwargs)(cmd)
        assert name, f"Cannot get command name for {cmd}"
        self.cmd_names.append(name)


DOCS = "https://flywheel-io.gitlab.io/tools/app/cli"


def get_docs(ctx: Context, _param: Parameter, value: bool) -> None:
    """Callback to open docs link for a specific command."""
    if value:
        raw_command_path = ctx.command_path.split(" ")
        command_path = ""
        if len(raw_command_path) == 1:
            command_path = ""
        else:
            command_path = "/".join(raw_command_path)
        URL = f"{DOCS}/{command_path}"
        rich.print(f"Opening docs in your browser: {URL}")
        webbrowser.open(URL)
        raise typer.Exit()


class FWGroup(TyperGroup):
    """Command group with custom help formatting and error handling."""

    def get_params(self, ctx: Context) -> List[Parameter]:
        """Add --docs option to commands of this class."""
        rv = super().get_params(ctx)

        doc_opt = Option(
            ["--docs"],
            is_flag=True,
            is_eager=True,
            expose_value=False,
            callback=get_docs,
            help="Open HTML docs for command",
        )
        rv = [*rv, doc_opt]
        return rv


orig_get_group = typer.main.get_group
orig_get_help = Command.get_help
orig_write_dl = HelpFormatter.write_dl

header_re = re.compile(r"\n  ([^\n]+):\n")
header_repl = lambda m: f"\n{bold(m.group(1).upper())}\n"
under_re = re.compile(r"(\W)_([^_]+)_(\W)")
under_repl = r"\1" + underline(r"\2") + r"  \3"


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
    help_text = help_text.replace("[default: ", r"\[default: ")  # Escape default
    for regex, repl in ctx.obj.get("help_repl", {}).items():
        help_text = re.sub(regex, repl, help_text)  # pragma: no cover
    return to_ansi(f"{help_text}\n")  # end with an empty line


def list_commands(self, ctx):  # pylint: disable=unused-argument
    """Return the commands in the order they were added."""
    return getattr(self, "cmd_names", self.commands)


def typer_format_options(self, ctx, formatter):  # pragma: no cover
    """Output commands first and options second."""
    self.format_commands(ctx, formatter)
    _typer_format_options(self, ctx=ctx, formatter=formatter)


def write_heading(self, heading):
    """Write help section headers bold and capitalized."""
    self.write(f"{'':>{self.current_indent}}{bold(heading.upper())}\n")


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
    """Disable text wrapping but keep indentation to preserve docsting format."""
    # TODO add test to ensure every help text line's length fits 80 chars
    return initial_indent + re.sub(r"\n(\S)", rf"\n{subsequent_indent}\1", text)


Command.get_help = get_help  # type: ignore
Group.list_commands = list_commands  # type: ignore
HelpFormatter.write_heading = write_heading  # type: ignore
HelpFormatter.write_dl = write_dl  # type: ignore
formatting.wrap_text = wrap_text  # type: ignore
typer.main.get_group = get_group  # type: ignore
TyperGroup.format_options = typer_format_options  # type: ignore

rich.reconfigure(highlighter=None, soft_wrap=True)
