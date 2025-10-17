import argparse
import re
from typing import Any, Callable, final

from . import __version__
from .styles import to_ansi, cyan, bold


@final
class Command:
    """A command definition."""

    def __init__(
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

    def add(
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
                            arg_name = action.dest.upper()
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
                transformed = f"'{invalid_value}' is not one of {formatted_choices}"

                if "argument -" in message or "argument --" in message:
                    prefix_match = re.match(r"(argument [^:]+): ", message)
                    if prefix_match:
                        message = f"{prefix_match.group(1)}: {transformed}"
                    else:
                        message = transformed
                else:
                    message = transformed

        super().error(message)


@final
class CLI(FWArgumentParser):
    """Top-level CLI application."""

    def __init__(self, *args, **kwargs):
        """Initialize the CLI application."""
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

    def argument(self, *args, **kwargs):
        """Add an argument to the main parser."""
        return self.add_argument(*args, **kwargs)

    def add(self, command: Command):
        """Add a command to the CLI."""
        add_command(self.subparsers, command)


def add_command(subparsers, command: Command):
    """Add a command to the CLI."""
    parser = subparsers.add_parser(
        command.name,
        aliases=command.aliases,
        help=command.help_text,
        description=command.description or command.help_text,
        formatter_class=FWHelpFormatter,
        add_help=False,
    )

    # Add --docs flag to every command
    parser.add_argument(
        "--docs",
        action="store_true",
        help=argparse.SUPPRESS,
    )

    if command.arguments:
        for arg in command.arguments:
            add_argument(parser, arg)

    parser.add_argument(
        "-h",
        "--help",
        action="help",
        help="show this help message and exit",
    )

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
            add_command(sub_subparsers, sub_cmd)
    elif command.func:
        parser.set_defaults(func=command.func)


def add_argument(parser, arg_def: dict[str, Any]):
    """Add an argument to a parser from a definition dict."""
    names = arg_def.get("names", [])
    if not names:
        names = [arg_def.pop("name", None)]

    names = [n for n in names if n]
    arg_def = {k: v for k, v in arg_def.items() if k not in ["names", "name"]}
    parser.add_argument(*names, **arg_def)


class FWHelpFormatter(argparse.HelpFormatter):
    """Custom formatter that matches the Typer CLI help output style."""

    def __init__(self, prog, indent_increment=2, max_help_position=30, width=None):
        """Initialize with custom settings."""
        if width is None:
            import shutil

            width = shutil.get_terminal_size(fallback=(100, 24)).columns
        super().__init__(prog, indent_increment, max_help_position, width)

    def _format_usage(self, usage, actions, groups, prefix):
        """Format usage line with bold USAGE header for help, plain for errors."""
        if usage is not None:
            usage_str = usage % dict(prog=self._prog)
        elif not actions:
            usage_str = f"{self._prog}"
        else:
            prog = self._prog
            parts = [prog]

            has_subcommands = any(
                isinstance(action, argparse._SubParsersAction) for action in actions
            )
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
            for action in positionals:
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

            usage_str = " ".join(parts)

        if prefix is None:
            prefix = "usage: "

        if prefix == "":
            return f"{usage_str}\n"
        else:
            return f"{prefix}{usage_str}\n"

    def start_section(self, heading):
        """Start a section with bold, uppercase heading."""
        from .styles import bold, to_ansi

        if heading:
            heading_map = {
                "optional arguments": "options",
                "options": "options",
            }
            heading_lower = heading.lower()
            if heading_lower == "positional arguments":
                heading = "commands" if self._has_subparsers else "arguments"
            else:
                heading = heading_map.get(heading_lower, heading_lower)
            heading = to_ansi(bold(heading.upper()))

        super().start_section(heading)

    @property
    def _has_subparsers(self):
        """Check if the current action group contains subparsers."""
        if hasattr(self, "_root_section"):
            for item in self._root_section.items:
                if hasattr(item, "__self__") and isinstance(
                    item.__self__, argparse._SubParsersAction
                ):
                    return True
        return False

    def _format_action(self, action):
        """Format an action with proper indentation and coloring."""
        from .styles import cyan, to_ansi

        if isinstance(action, argparse._SubParsersAction):
            parts = []
            seen_parsers = set()
            commands_data = []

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

                if help_text == argparse.SUPPRESS:
                    continue

                commands_data.append((name, help_text))

            max_cmd_len = max((len(name) for name, _ in commands_data), default=0)
            command_width = max_cmd_len + 2

            for name, help_text in commands_data:
                help_text = process_markup(help_text)
                name_colored = to_ansi(cyan(name))
                padding = max(1, command_width - len(name))
                help_start_pos = 2 + command_width  # indent + command + padding
                available_width = self._width - help_start_pos

                if len(help_text) > available_width:
                    import textwrap

                    wrapped_lines = textwrap.wrap(help_text, width=available_width)
                    formatted_help = wrapped_lines[0] if wrapped_lines else ""
                    line = f"  {name_colored}{' ' * padding}{formatted_help}"
                    parts.append(line)
                    for wrapped_line in wrapped_lines[1:]:
                        parts.append(f"{' ' * help_start_pos}{wrapped_line}")
                else:
                    parts.append(f"  {name_colored}{' ' * padding}{help_text}")

            return "\n".join(parts) + "\n" if parts else ""

        help_text = self._expand_help(action) if action.help else ""
        help_text = process_markup(help_text)

        if action.option_strings:
            opt_string = ", ".join(action.option_strings)
            if action.metavar:
                opt_string += f" {action.metavar}"
            elif action.nargs != 0 and action.dest != "help":
                opt_string += f" {action.dest.upper()}"
            opt_string = to_ansi(cyan(opt_string))
        elif action.metavar:
            opt_string = to_ansi(cyan(action.metavar))
        else:
            opt_string = to_ansi(cyan(action.dest.upper()))

        indent = "  "
        help_position = 28
        # Calculate plain length without ANSI codes
        opt_string_plain = re.sub(r"\x1b\[[0-9;]*m", "", opt_string)

        if len(opt_string_plain) > help_position - len(indent):
            return f"{indent}{opt_string}\n{' ' * help_position}{help_text}\n"
        else:
            padding = help_position - len(indent) - len(opt_string_plain)
            return f"{indent}{opt_string}{' ' * padding}{help_text}\n"

    def format_help(self):
        """Build help message in Typer-style format: Description, USAGE, COMMANDS, OPTIONS."""
        from .styles import bold, cyan, to_ansi

        # If we only have usage (len <= 1), this is being called for error message usage
        # or subparser prog generation. Use parent's formatting (which calls our _format_usage)
        if len(self._root_section.items) <= 1:
            return super().format_help()

        parts = []

        # Add banner only at the root level
        if "USAGE" not in self._prog and "Flywheel CLI" not in self._prog:
            banner = f"Flywheel CLI (beta) {to_ansi(cyan(__version__))}"
            parts.append(banner)
            parts.append("")

        # Extract actions from _root_section
        # First tuple is the usage formatter with all actions in args[1]
        all_actions = []
        if self._root_section.items and isinstance(self._root_section.items[0], tuple):
            first_item = self._root_section.items[0]
            if len(first_item) >= 2 and len(first_item[1]) >= 2:
                all_actions = first_item[1][1]

        # Separate subparser actions from option actions
        subparser_action = None
        option_actions = []

        for action in all_actions:
            if isinstance(action, argparse._SubParsersAction):
                subparser_action = action
            elif hasattr(action, "option_strings") and action.option_strings:
                option_actions.append(action)

        parts.append(to_ansi(bold("USAGE")))
        usage_line = f"  {self._prog}"
        if subparser_action:
            usage_line += " COMMAND [ARGS]..."
        if option_actions:
            usage_line += " [OPTIONS]"

        parts.append(usage_line)
        parts.append("")

        if subparser_action:
            parts.append(to_ansi(bold("COMMANDS")))
            commands_data = []
            seen_parsers = set()

            for name in subparser_action.choices:
                parser = subparser_action.choices[name]
                if id(parser) in seen_parsers:
                    continue
                seen_parsers.add(id(parser))
                help_text = ""
                for choice_action in subparser_action._choices_actions:
                    if choice_action.dest == name:
                        help_text = choice_action.help or ""
                        break

                if help_text == argparse.SUPPRESS:
                    continue

                commands_data.append((name, help_text))

            if commands_data:
                max_cmd_len = max(len(name) for name, _ in commands_data)
                for name, help_text in commands_data:
                    name_colored = to_ansi(cyan(name))
                    padding = max_cmd_len - len(name) + 2
                    help_processed = process_markup(help_text)
                    parts.append(f"  {name_colored}{' ' * padding}{help_processed}")

            parts.append("")

        if option_actions:
            parts.append(to_ansi(bold("OPTIONS")))

            for action in option_actions:
                if action.help == argparse.SUPPRESS:
                    continue

                opt_parts = []
                for opt in action.option_strings:
                    if action.metavar:
                        opt_parts.append(f"{opt} {action.metavar}")
                    elif action.nargs != 0 and action.dest != "help":
                        opt_parts.append(f"{opt} {action.dest.upper()}")
                    else:
                        opt_parts.append(opt)
                opt_string = ", ".join(opt_parts)
                opt_colored = to_ansi(cyan(opt_string))
                help_text = self._expand_help(action) if action.help else ""
                help_processed = process_markup(help_text)
                opt_plain = re.sub(r"\x1b\[[0-9;]*m", "", opt_string)
                help_position = 26

                if len(opt_plain) < help_position - 2:
                    padding = help_position - 2 - len(opt_plain)
                    parts.append(f"  {opt_colored}{' ' * padding}{help_processed}")
                else:
                    parts.append(f"  {opt_colored}")
                    parts.append(f"{' ' * help_position}{help_processed}")

            parts.append("")

        return "\n".join(parts)

    def _format_action_invocation(self, action):
        """Format action invocation for subparsers."""
        if isinstance(action, argparse._SubParsersAction):
            return ""
        return super()._format_action_invocation(action)

    def add_text(self, text):
        """Add text with proper formatting."""
        if text is not None and text != argparse.SUPPRESS:
            self._add_item(self._format_text, [text])

    def _format_text(self, text):
        """Format description text."""
        if "%(prog)" in text:
            text = text % dict(prog=self._prog)
        text = process_markup(text)
        return f"{text}\n\n" if text.strip() else ""


def process_markup(text):
    """Process rich markup in help text (e.g., _text_ for underline, [cyan]text[/] for colors)."""

    under_re = re.compile(r"(^|\W)_([^_]+)_($|\W)", re.MULTILINE)

    def under_repl(match):
        """Replacement function to apply underline and convert to ANSI."""
        prefix = match.group(1)
        text_to_underline = match.group(2)
        suffix = match.group(3)
        underlined = to_ansi(f"[underline]{text_to_underline}[/]")
        return f"{prefix}{underlined}{suffix}"

    text = under_re.sub(under_repl, text)
    text = to_ansi(text)
    return text


def boolean_flag(
    name: str,
    dest: str | None = None,
    default: bool | None = None,
    help_on: str | None = None,
    help_off: str | None = None,
) -> list[dict[str, Any]]:
    """Create a boolean flag pair (--flag/--no-flag)."""
    dest = dest or name
    return [
        {
            "names": [f"--{name}"],
            "dest": dest,
            "action": "store_true",
            "default": default,
            "help": help_on or f"Enable {name}",
        },
        {
            "names": [f"--no-{name}"],
            "dest": dest,
            "action": "store_false",
            "help": help_off or f"Disable {name}",
        },
    ]


OUTPUT_ARG = {
    "names": ["-o", "--output"],
    "choices": ["text", "json", "yaml"],
    "default": "text",
    "help": "Output format",
}

SCAN_ARG = {
    "names": ["--scan"],
    "dest": "scan",
    "action": "store_true",
    "default": None,
    "help": "Scan files for malware when importing from the storage",
}

NO_SCAN_ARG = {
    "names": ["--no-scan"],
    "dest": "scan",
    "action": "store_false",
    "help": "Don't scan files for malware when importing from the storage",
}

WAIT_ARG = {
    "names": ["--wait"],
    "dest": "wait",
    "action": "store_true",
    "default": True,
    "help": "Wait for the status check to finish before exit",
}

NO_WAIT_ARG = {
    "names": ["--no-wait"],
    "dest": "wait",
    "action": "store_false",
    "help": "Don't wait for the status check to finish before exit",
}
