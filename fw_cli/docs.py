"""Mkdocs plugin for Flywheel CLI."""

import argparse
import base64
import io
import json
import multiprocessing
import re
import sys
import typing as t
from functools import partial
from pathlib import Path
from sys import platform

import mkdocs.plugins
import mkdocs.utils
import rich
from fw_utils import inflate_dotdict
from jinja2 import FileSystemLoader, Template

DIR = Path("docs")


class FWCliPlugin(mkdocs.plugins.BasePlugin):
    """Mkdocs plugin to generate and template CLI docs."""

    def __init__(self, *args, **kwargs):
        """Initialize the plugin."""
        super().__init__(*args, **kwargs)
        self.usages = {}
        self.template_loader = FileSystemLoader(f"{DIR}/templates")

    def on_serve(self, server, config, builder):
        """Watch CLI source dir to enable live reload on code changes."""
        # TODO can remove this once new mkdocs released where it can be
        # configured from config file
        server.watch(f"{DIR.parent}/fw_cli", builder)
        return server

    def on_pre_build(self, config) -> None:
        """Generate base MD files and collect usage help texts."""
        if platform == "darwin":
            # Needed for Mac OS
            multiprocessing.set_start_method("fork")

        def target(manager):
            # force colors
            rich.reconfigure(highlighter=None, soft_wrap=True, force_terminal=True)
            nav_dict = {}
            usages = {}

            # Import argparse main to get parser
            from fw_cli.main import create_parser

            parser = create_parser()

            for cmd in walk_commands_argparse(parser):
                # create base markdown file for command if not exists
                md_path = cmd["md_path"]
                md_path.parent.mkdir(exist_ok=True)
                short_cmd_name = cmd["command"]
                if cmd["command"] != "fw-beta":
                    short_cmd_name = cmd["command"].replace("fw-beta", "").strip()
                if not md_path.exists():
                    md_path.write_text(f"# `{short_cmd_name}`\n\n{{{{usage}}}}\n")
                # create templated markdowns
                usages[short_cmd_name] = get_usage(cmd["help"])
                # exclude from navigation if hidden
                if cmd["hidden"]:
                    continue
                nav_key = cmd["command"].replace(" ", ".")
                if cmd["type"] == "group":
                    nav_key = f"{nav_key}.{cmd['name']}"
                nav_dict[nav_key] = md_path.relative_to(DIR).as_posix()
            manager["nav_dict"], manager["usages"] = nav_dict, usages

        manager = multiprocessing.Manager()
        results = manager.dict()  # type: ignore
        process = multiprocessing.Process(target=target, args=[results])  # type: ignore
        process.start()
        process.join()
        config["nav"] = nav_dict_to_nav_list(inflate_dotdict(results["nav_dict"]))
        self.usages = results["usages"]

    def on_page_markdown(self, markdown, page, config, files) -> str:
        """Template the loaded markdown using Jinja."""
        template = Template(markdown)
        template.environment.loader = self.template_loader
        match = re.match("# `(?P<command>.*)`", markdown)
        cmd_name = match.group("command") if match else None
        page.meta.setdefault("title", cmd_name)
        usage = self.usages.get(cmd_name)
        base_url = mkdocs.utils.get_relative_url(".", page.url)
        asciinema_ = partial(asciinema, base_url=base_url)
        return template.render(usage=usage, asciinema=asciinema_, versions=VERSIONS)


def nav_dict_to_nav_list(nav_dict: dict):
    """Convert navigation dict to list for mkdocs."""
    nav = []
    for cmd, val in nav_dict.items():
        if isinstance(val, dict):
            nav.append({f"<pre>{cmd}</pre>": nav_dict_to_nav_list(val)})
        else:
            nav.append({f"<pre>{cmd}</pre>": val})
    return nav


def get_usage(help_text: str) -> str:
    """Get usage of command."""
    encoded = base64.b64encode(help_text.encode()).decode()
    usage = "## Usage\n\n"
    usage += f'<x-console src="{encoded}"></x-console>\n\n'
    return usage


def walk_commands_argparse(
    parser: argparse.ArgumentParser, prefix: str = "", hidden: bool = False
) -> t.Iterable[dict]:
    """Walk through argparse commands and subparsers.

    This replaces the Typer/Click-based walk_commands function.
    """
    # Get the command name
    cmd_name = parser.prog
    full_cmd_name = cmd_name if not prefix else f"{prefix} {cmd_name.split()[-1]}"

    # Determine if this is a group (has subparsers) or a command
    has_subparsers = False
    subparsers_action = None

    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            has_subparsers = True
            subparsers_action = action
            break

    # Build path for markdown file
    path = Path(DIR)
    if has_subparsers:
        # For groups (commands with subcommands), create subdir with index.md
        path = path / Path(*full_cmd_name.split())
        md_path = path / "index.md"
    else:
        # For leaf commands, create file in parent dir without creating subdir
        if prefix:
            # Place the file in the parent command's directory
            path = path / Path(*prefix.split())
        md_path = path / f"{cmd_name.split()[-1]}.md"

    # Get help text
    help_text = get_parser_help(parser)

    yield {
        "type": "group" if has_subparsers else "command",
        "name": cmd_name.split()[-1],
        "command": full_cmd_name,
        "md_path": md_path,
        "hidden": hidden,
        "help": help_text,
    }

    # Recursively process subparsers
    if has_subparsers and subparsers_action:
        for sub_cmd_name, sub_parser in subparsers_action.choices.items():
            # Check if command is hidden
            is_hidden = False
            for choice_action in subparsers_action._choices_actions:
                if choice_action.dest == sub_cmd_name:
                    if choice_action.help == argparse.SUPPRESS:
                        is_hidden = True
                    break

            yield from walk_commands_argparse(
                sub_parser, prefix=full_cmd_name, hidden=hidden or is_hidden
            )


def get_parser_help(parser: argparse.ArgumentParser) -> str:
    """Get formatted help text from an argparse parser.

    This captures the help output including colors/formatting.
    """
    # Capture help output
    old_stdout = sys.stdout
    sys.stdout = io.StringIO()

    try:
        parser.print_help()
        help_text = sys.stdout.getvalue()
    finally:
        sys.stdout = old_stdout

    return help_text


def asciinema(path, poster="npt:0:0.1", theme="fw", rows="25", base_url=""):
    """Return ascciinema HTML tag."""
    return (
        f'<asciinema-player src="{base_url}/assets/asciinema/{path}" '
        f'poster="{poster}" rows="{rows}" theme="{theme}" />'
    )


def get_versions() -> str:
    """Get version compatibility matrix."""
    versions = json.loads((DIR.parent / "versions.json").read_text())
    markdown = "| Flywheel | fw-beta |\n"
    markdown += "|----------|---------|\n"
    for fw_ver, cli_ver in versions.items():
        markdown += f"|{fw_ver:>10}|{', '.join(cli_ver):>10}|\n"
    return markdown


VERSIONS = get_versions()
