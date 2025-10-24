# ruff: noqa: PLC0415
"""Argument parser for the fw CLI."""

import argparse
import re
import shutil
import sys
from typing import Any, Callable, final

import rich
from rich import print as rprint

from . import __version__
from .exceptions import Exit
from .styles import bold, cyan, to_ansi, underline

SubParser = argparse._SubParsersAction


@final
class Command:
    """A command definition."""

    def __init__(  # noqa: PLR0913
        self,
        name: str,
        func: Callable[..., Any] | None = None,
        help_text: str = "",
        description: str | None = None,
        arguments: list[dict[str, Any]] | None = None,
        aliases: list[str] | None = None,
    ):
        """Create a command."""
        self.name = name
        self.func = func
        self.description = description or (func.__doc__ if func else "")
        self.help_text = (help_text or self.description or "").split("\n")[0]
        self.arguments = arguments or []
        self.subcommands: list["Command"] = []
        self.aliases = aliases or []

    def add(  # noqa: PLR0913
        self,
        command_or_name: "Command | str",
        func: Callable[..., Any] | None = None,
        help_text: str | None = None,
        description: str | None = None,
        arguments: list[dict[str, Any]] | None = None,
        aliases: list[str] | None = None,
    ):
        """Add a subcommand."""
        if isinstance(command_or_name, Command):
            self.subcommands.append(command_or_name)
            return
        cmd = Command(
            name=command_or_name,
            func=func,
            help_text=help_text or "",
            description=description,
            arguments=arguments,
            aliases=aliases,
        )
        self.subcommands.append(cmd)


class FWArgumentParser(argparse.ArgumentParser):
    """Custom ArgumentParser with Typer-style error messages."""

    def error(self, message: str):
        """Override error method to provide Typer-style messages."""
        import re
        import sys

        if "the following arguments are required:" in message:
            parts = message.split("the following arguments are required:")
            if len(parts) == 2:
                arg_names = parts[1].strip()
                if "," in arg_names:
                    arg_list = [name.strip() for name in arg_names.split(",")]
                    message = f"Missing arguments: {', '.join(repr(name) for name in arg_list)}"
                else:
                    arg_name = arg_names
                    for action in self._actions:
                        if action.metavar == arg_name and not action.option_strings:
                            # Add '...' suffix if nargs indicates multiple values
                            if action.nargs in ("+", "*", argparse.REMAINDER):
                                arg_name = f"{arg_name}..."
                            break
                    message = f"Missing argument '{arg_name}'"

        elif "invalid choice:" in message:
            match = re.search(
                r"invalid choice: '([^']+)' \(choose from (.+)\)", message
            )
            if match:
                invalid_value = match.group(1)
                choices = match.group(2)
                choice_list = [c.strip() for c in choices.split(",")]
                formatted_choices = ", ".join(f"'{c}'" for c in choice_list)
                message = f"'{invalid_value}' is not one of {formatted_choices}"

        # Handle ArgumentTypeError messages from type validators
        elif match := re.match(r"argument (--?[\w-]+): (.+)", message):
            arg_name = match.group(1)
            error_msg = match.group(2)
            message = f"Invalid value for '{arg_name}': {error_msg}"

        # Format the error output in Typer style: "Error: {message}"
        self.print_usage(sys.stderr)
        sys.stderr.write(f"Error: {message}\n")
        self.exit(2)


@final
class CLI(FWArgumentParser):
    """Top-level CLI application."""

    def __init__(self, *args, **kwargs):
        """Initialize the CLI application."""
        # Extract parents to use for subcommands
        self.parent_parsers = kwargs.get("parents", [])
        kwargs.setdefault("formatter_class", FWHelpFormatter)
        kwargs.setdefault("add_help", False)
        super().__init__(*args, **kwargs)
        self.subparsers = self.add_subparsers(
            dest="command",
            title="commands",
            metavar="",
            help="",
            parser_class=FWArgumentParser,
        )

    def add(self, command: Command):
        """Add a command to the CLI."""
        add_command(self.subparsers, command, parents=self.parent_parsers)


def add_command(subparsers, command: Command, parents=None):
    """Add a command to the CLI."""
    if parents is None:
        parents = []

    parser = subparsers.add_parser(
        command.name,
        aliases=command.aliases,
        help=command.help_text,
        description=command.description or command.help_text,
        formatter_class=FWHelpFormatter,
        add_help=False,
        parents=parents,
    )

    if command.arguments:
        for arg in command.arguments:
            add_argument(parser, arg)

    # DOCS_ARG and HELP_ARG are now inherited from parent parser
    # Only add them if no parents were provided (backwards compatibility)
    if not parents:
        add_argument(parser, DOCS_ARG)
        add_argument(parser, HELP_ARG)

    if command.subcommands:
        if command.func:
            parser.set_defaults(func=command.func)
        else:
            parser.set_defaults(func=lambda args: parser.print_help())

        sub_subparsers = parser.add_subparsers(
            dest=f"{command.name}_command",
            title="commands",
            metavar="",
            help="",
        )

        for sub_cmd in command.subcommands:
            add_command(sub_subparsers, sub_cmd, parents=parents)
    elif command.func:
        parser.set_defaults(func=command.func)


def add_argument(parser, arg_def: dict[str, Any]):
    """Add an argument to a parser from a definition dict."""
    names = arg_def.get("names", [])
    arg_def = {k: v for k, v in arg_def.items() if k not in ["names", "name"]}
    parser.add_argument(*names, **arg_def)


class FWHelpFormatter(argparse.HelpFormatter):
    """Custom formatter that matches the Typer CLI help output style."""

    _terminal_width = shutil.get_terminal_size(fallback=(100, 24)).columns

    def __init__(self, prog, indent_increment=2, max_help_position=30, width=None):
        """Initialize with custom settings."""
        if width is None:
            width = FWHelpFormatter._terminal_width
        super().__init__(prog, indent_increment, max_help_position, width)

    def _build_usage_line(self, actions):
        """Build usage line components from actions."""
        parts = [self._prog]
        has_subcommands = any(isinstance(action, SubParser) for action in actions)
        if has_subcommands:
            parts.append("COMMAND [ARGS]...")
        has_options = any(action.option_strings for action in actions)
        if has_options:
            parts.append("[OPTIONS]")
        positionals = [
            action
            for action in actions
            if not action.option_strings
            and not isinstance(action, argparse._SubParsersAction)
        ]
        for action in positionals:  # pragma: no cover
            if action.metavar:
                metavar = action.metavar
            elif action.dest and action.dest != "help":
                metavar = action.dest.upper()
            else:
                continue
            if action.nargs == "?":
                parts.append(f"[{metavar}]")
            elif action.nargs == "*":
                parts.append(f"[{metavar}...]")
            elif action.nargs == "+":
                parts.append(f"{metavar}...")
            else:
                parts.append(metavar)
        return " ".join(parts)

    def _get_subparser_commands(self, action):
        """Extract command data from a SubParsersAction."""
        commands_data = []
        seen_parsers = set()
        for name in action.choices:
            parser = action.choices[name]
            if id(parser) in seen_parsers:
                continue
            seen_parsers.add(id(parser))
            help_text = ""
            for choice_action in action._choices_actions:
                if choice_action.dest == name:
                    help_text = choice_action.help or ""
                    break
            if help_text != argparse.SUPPRESS:
                commands_data.append((name, help_text))
        return commands_data

    def _format_command_list(self, commands_data):
        """Format a list of commands with aligned help text."""
        if not commands_data:  # pragma: no cover
            return []

        max_cmd_len = max(len(name) for name, _ in commands_data)
        lines = []

        for name, help_text in commands_data:
            help_text = process_markup(help_text)
            name_colored = to_ansi(cyan(name))
            padding = max_cmd_len - len(name) + 2
            lines.append(f"  {name_colored}{' ' * padding}{help_text}")

        return lines

    def _format_option(self, action):
        """Format a single option with its help text."""
        if action.help == argparse.SUPPRESS:
            return []

        if isinstance(action, BoolFlagAction):  # pragma: no cover
            opt_string = " / ".join(action.option_strings)
        else:
            opt_parts = []
            for i, opt in enumerate(action.option_strings):  # pragma: no cover
                last = i == len(action.option_strings) - 1
                if last and action.metavar:
                    opt_parts.append(f"{opt} {action.metavar}")
                elif last and action.nargs != 0 and action.dest != "help":
                    opt_parts.append(f"{opt} {action.dest.upper()}")
                else:
                    opt_parts.append(opt)
            opt_string = ", ".join(opt_parts)

        opt_colored = to_ansi(cyan(opt_string))
        help_text = self._expand_help(action) if action.help else ""
        help_processed = process_markup(help_text)

        if action.required:  # pragma: no cover
            help_processed += "  [" + to_ansi(cyan("required")) + "]"

        help_position = 26
        if len(opt_string) < help_position - 2:
            padding = help_position - 2 - len(opt_string)
            return [f"  {opt_colored}{' ' * padding}{help_processed}"]
        else:  # pragma: no cover
            return [f"  {opt_colored}", f"{' ' * help_position}{help_processed}"]

    def format_help(self):  # pragma: no cover # noqa: PLR0915, PLR0912
        """Build help message in Typer-style format."""
        all_actions = []
        if self._root_section.items and isinstance(self._root_section.items[0], tuple):
            first_item = self._root_section.items[0]
            if len(first_item) >= 2 and len(first_item[1]) >= 2:
                all_actions = first_item[1][1]

        if len(self._root_section.items) <= 1:
            return self._build_usage_line(all_actions) + "\n"

        parts = []
        # Add banner at root level
        if "USAGE" not in self._prog and "Flywheel CLI" not in self._prog:
            parts.extend([f"Flywheel CLI (beta) {to_ansi(cyan(__version__))}", ""])

        # Categorize actions
        subparser_action = None
        option_actions = []
        global_option_actions = []
        positional_actions = []
        for action in all_actions:
            if isinstance(action, SubParser):
                subparser_action = action
            elif hasattr(action, "option_strings") and action.option_strings:
                # Check if this action belongs to the "global options" group
                if hasattr(action, "container") and hasattr(action.container, "title"):
                    if action.container.title == "global options":
                        global_option_actions.append(action)
                    else:
                        option_actions.append(action)
                else:
                    option_actions.append(action)
            elif action.dest not in ("help", None) and not action.option_strings:
                positional_actions.append(action)

        # USAGE section
        parts.append(to_ansi(bold("USAGE")))
        parts.append(f"  {self._build_usage_line(all_actions)}")
        parts.append("")

        if self._root_section.items:
            for item in self._root_section.items:
                if callable(item[0]) and item[0].__name__ != "_format_text":
                    continue
                text = item[1][0] if item[1] else ""
                if text:
                    formatted_text = process_markup(text)
                    formatted_text = re.sub(
                        r"(?m)^Examples:\s*$",
                        to_ansi(bold("EXAMPLES")),
                        formatted_text,
                    )
                    parts.append(f"  {formatted_text}")
                    parts.append("")
                break

        # ARGUMENTS section
        if positional_actions:
            parts.append(to_ansi(bold("ARGUMENTS")))
            max_arg_len = max(
                len(action.metavar or action.dest.upper())
                for action in positional_actions
            )
            help_position = max(26, max_arg_len + 4)

            for act in positional_actions:
                metavar = act.metavar or act.dest.upper()
                name_colored = to_ansi(cyan(metavar))
                help_text = self._expand_help(act) if act.help else ""
                help_processed = process_markup(help_text)

                if act.required or act.nargs not in ("?", "*", argparse.REMAINDER):
                    help_processed += "  [" + to_ansi(cyan("required")) + "]"

                padding = help_position - 2 - len(metavar)
                if padding > 0:
                    parts.append(f"  {name_colored}{' ' * padding}{help_processed}")
                else:
                    parts.append(f"  {name_colored}")
                    parts.append(f"{' ' * help_position}{help_processed}")
            parts.append("")

        # COMMANDS section
        if subparser_action:
            parts.append(to_ansi(bold("COMMANDS")))
            commands_data = self._get_subparser_commands(subparser_action)
            parts.extend(self._format_command_list(commands_data))
            parts.append("")

        # OPTIONS section
        if option_actions:
            parts.append(to_ansi(bold("OPTIONS")))
            for action in option_actions:
                parts.extend(self._format_option(action))
            parts.append("")

        # GLOBAL OPTIONS section
        if global_option_actions:
            parts.append(to_ansi(bold("GLOBAL OPTIONS")))
            for action in global_option_actions:
                parts.extend(self._format_option(action))
            parts.append("")

        return "\n".join(parts)


def show_docs():
    """Show documentation in the browser."""
    import subprocess
    import webbrowser
    from functools import partial

    # Build command path from sys.argv
    cmd_parts = ["fw-beta"]
    for arg in sys.argv[1:]:
        if arg.startswith("-"):
            break  # Stop at first flag
        cmd_parts.append(arg)

    docs_url = "https://flywheel-io.gitlab.io/tools/app/cli"
    url = f"{docs_url}/{'/'.join(cmd_parts)}"
    rprint(f"Opening docs in your browser: {url}")

    # Hide browser logs in the terminal
    popen, devnull = subprocess.Popen, subprocess.DEVNULL
    subprocess.Popen = partial(popen, stdout=devnull, stderr=devnull)
    webbrowser.open(url)


under_re = re.compile(r"(\W)_([^_]+)_(\W)")
under_repl = r"\1" + underline(r"\2") + r"  \3"


def process_markup(text):
    """Process rich markup in help text (e.g., _text_ for underline, [cyan]text[/] for colors)."""
    text = under_re.sub(under_repl, text)
    text = to_ansi(text)
    return text


def eager_action(func: Callable) -> type[argparse.Action]:
    """Create an eager action class from a function that can exit early."""

    class CustomAction(argparse.Action):
        """Dynamic action class."""

        __doc__ = func.__doc__

        def __call__(self, parser, namespace, value, option_string=None):
            import inspect

            # Disable required validation for all other arguments in this parser
            # This allows parsing to complete without requiring --project, --storage, etc.
            for action in parser._actions:
                if action.required:
                    action.required = False

            def wrapper(args):
                # TODO potentially make this smarter
                if not (arg_num := len(inspect.signature(func).parameters)):
                    func()
                elif arg_num == 1:  # pragma: no cover
                    func(value)
                else:
                    func(args, value)
                raise Exit()

            # Set the wrapper as the function to be called from main()
            namespace.func = wrapper

    return CustomAction


class BoolFlagAction(argparse.Action):
    """Custom action for boolean flags that handles both --flag and --no-flag."""

    def __init__(self, option_strings, dest, default=None, help=None, **kwargs):
        """Initialize the boolean flag action."""
        self.help_text = help
        kwargs["nargs"] = 0
        super().__init__(option_strings, dest, default=default, help=help, **kwargs)

    def __call__(self, parser, namespace, values, option_string=None):
        """Set the attribute based on which flag was used."""
        if option_string and option_string.startswith("--no-"):
            setattr(namespace, self.dest, False)
        else:
            setattr(namespace, self.dest, True)


def bool_flag(
    name: str,
    dest: str | None = None,
    default: bool | None = None,
    help: str | None = None,
) -> dict[str, Any]:
    """Create a boolean flag pair (--flag/--no-flag)."""
    dest = dest or name.replace("-", "_")
    help_text = help or f"Enable/disable {name}"

    return {
        "names": [f"--{name}", f"--no-{name}"],
        "dest": dest,
        "action": BoolFlagAction,
        "default": default,
        "help": help_text,
    }


DOCS_ARG = {
    "names": ["--docs"],
    "action": eager_action(show_docs),
    "nargs": 0,
    "help": "Show HTML docs for command",
}

HELP_ARG = {
    "names": ["-h", "--help"],
    "action": "help",
    "help": "Show this help message and exit",
}

OUTPUT_ARG = {
    "names": ["-o", "--output"],
    "choices": ["text", "json", "yaml"],
    "default": "text",
    "help": "Output format",
}

rich.reconfigure(highlighter=None, soft_wrap=True)
