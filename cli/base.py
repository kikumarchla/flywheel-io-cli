"""Customize Typer/Click."""
import functools
import inspect
import re
import typing as t

import click
import typer
import typer.core
import typer.main

from . import __version__
from . import models as m

CONTEXT_SETTINGS = dict(max_content_width=100, help_option_names=["-h", "--help"])
DEPRECATED_HELP_NOTICE = " (DEPRECATED)"


class App(typer.Typer):
    """Customized Typer class.

    Add ability to register global exception handlers
    and also set default click context settings to
    customize how help text is displayed.
    """

    def __init__(self, *args: t.Any, **kwargs: t.Any) -> None:
        """Initialize App instance."""
        self.exception_handlers: t.Dict[t.Type[Exception], t.Callable] = {}
        kwargs["cls"] = functools.partial(
            Group, exception_handlers=self.exception_handlers
        )
        context_settings = CONTEXT_SETTINGS.copy()
        context_settings.update(kwargs.get("context_settings", {}))
        kwargs["context_settings"] = context_settings
        super().__init__(*args, **kwargs)

    def add_command(
        self, func: m.CommandFunctionType, *args: t.Any, **kwargs: t.Any
    ) -> m.CommandFunctionType:
        """Add command.

        Make easier to register commands without decorator.
        """
        kwargs["cls"] = Command
        context_settings = CONTEXT_SETTINGS.copy()
        context_settings.update(kwargs.get("context_settings", {}))
        kwargs["context_settings"] = context_settings
        return self.command(*args, **kwargs)(func)

    def add_exception_handler(
        self,
        exc_class: t.Union[t.Type[Exception]],
        handler: t.Callable,
    ) -> None:
        """Register an exception handler function."""
        assert issubclass(exc_class, Exception)
        self.exception_handlers[exc_class] = handler


class Formatter(click.HelpFormatter):
    """Custom help text formatter with colors."""

    def __init__(self, *args: t.Any, **kwargs: t.Any) -> None:
        """Initialize Formatter instance."""
        self.header_style = functools.partial(typer.style, bold=True)
        self.option_style = functools.partial(typer.style, fg=typer.colors.CYAN)
        super().__init__(*args, **kwargs)

    def write_usage(self, prog, args="", prefix="Usage"):
        """Write usage line into the buffer."""
        self.write_text(f"{prog} {args}")

    def write_heading(self, heading: str) -> None:
        """Override the original write_heading method with styling."""
        heading = self.header_style(heading.upper())
        self.write(f"{'':>{self.current_indent}}{heading}\n")

    def write_dl(
        self, rows: t.Iterable[t.Iterable[str]], col_max: int = 30, col_spacing: int = 2
    ) -> None:
        """Extend the original write_dl method with styling."""
        colorized_rows = []
        for row in rows:
            row = list(row)
            row[0] = self.option_style(row[0])
            colorized_rows.append(row)
        super().write_dl(colorized_rows, col_max=col_max, col_spacing=col_spacing)

    def write_text(self, text):
        """Writes re-indented text into the buffer."""
        text_width = max(self.width - self.current_indent, 11)
        indent = " " * self.current_indent
        text = text.replace("\n- ", "\n\n- ")
        wrapped_text = click.formatting.wrap_text(
            text,
            text_width,
            initial_indent=indent,
            subsequent_indent=indent,
            preserve_paragraphs=True,
        )
        self.write(re.sub(r"(\n\n)(\s*-)", r"\n\2", wrapped_text))
        self.write("\n")


class Context(click.core.Context):
    """Custom Click context manager.

    Use our custom Formatter.
    Help accessing easier the core client in the commands.
    """

    def make_formatter(self):
        """Override the original make_formatter to use our own Formatter class."""
        return Formatter(width=self.terminal_width, max_width=self.max_content_width)


class CommandMixin(click.Command):
    """Command mixin.

    Use our custom Context and customize help text
    formatting.
    """

    def make_context(
        self,
        info_name: str,
        args: t.List[str],
        parent: click.core.Context = None,
        **extra: t.Any,
    ) -> click.core.Context:
        """Custom context maker that uses our own Context class."""
        for key, value in self.context_settings.items():
            if key not in extra:
                extra[key] = value
        ctx = Context(self, info_name=info_name, parent=parent, **extra)
        with ctx.scope(cleanup=False):
            self.parse_args(ctx, args)
        return ctx

    def format_help(self, ctx, formatter):
        """Write the help into the formatter if it exists."""
        with formatter.section("Usage"):
            self.format_usage(ctx, formatter)
        self.format_help_text(ctx, formatter)
        self.format_options(ctx, formatter)
        self.format_epilog(ctx, formatter)
        formatter.write_paragraph()
        version = typer.style(__version__, fg=typer.colors.CYAN)
        formatter.write_text(f"Flywheel CLI {version}")

    def format_help_text(self, ctx, formatter):
        """Write the help text to the formatter if it exists."""
        if self.help:
            with formatter.section("Description"):
                help_text = self.help
                if self.deprecated:
                    help_text += DEPRECATED_HELP_NOTICE
                formatter.write_text(help_text)
        elif self.deprecated:
            with formatter.section("Description"):
                formatter.write_text(DEPRECATED_HELP_NOTICE)

    def format_options(
        self, ctx: click.Context, formatter: click.HelpFormatter
    ) -> None:
        """Write all the options into the formatter if they exist.

        Separate arguments and options.
        """
        args = []
        opts = []
        for param in self.get_params(ctx):
            help_rec = param.get_help_record(ctx)
            if help_rec is not None:
                if param.param_type_name == "argument":
                    args.append(help_rec)
                elif param.param_type_name == "option":
                    opts.append(help_rec)

        if args:
            with formatter.section("Arguments"):
                formatter.write_dl(args)
        if opts:
            with formatter.section("Options"):
                formatter.write_dl(opts)


class Command(CommandMixin, click.Command):
    """Custom Command class."""


class Group(CommandMixin, click.Group):
    """Custom Group class.

    Extended with exception handlers.
    """

    def __init__(self, *args, exception_handlers=None, **kwargs):
        """Initialize Group instance."""
        self.exception_handlers = exception_handlers or {}
        super().__init__(*args, **kwargs)

    def format_options(self, ctx, formatter):
        """Write all the options into the formatter if they exist."""
        Command.format_options(self, ctx, formatter)
        self.format_commands(ctx, formatter)

    def list_commands(self, ctx):
        """Override list commands to avoid sorting."""
        return self.commands

    def lookup_exception_handler(self, exc: Exception) -> t.Optional[t.Callable]:
        """Find registered exception handler for the given exception."""
        for cls in type(exc).__mro__:
            if cls in self.exception_handlers:
                return self.exception_handlers[cls]
        return None  # pragma: no cover

    def invoke(self, ctx):
        """Extend invoke with exception handlers."""
        try:
            return super().invoke(ctx)
        except Exception as exc:  # pylint: disable=broad-except
            handler = self.lookup_exception_handler(exc)

            if handler is None:
                raise  # pragma: no cover

            params = inspect.signature(handler).parameters
            kwargs = dict(ctx=ctx, exc=exc)
            return handler(**{k: v for k, v in kwargs.items() if k in params})


class Exit(typer.Exit):
    """Subclassing Typer's Exit error to enable passing message."""

    def __init__(self, code: int = 0, msg: t.Optional[str] = None) -> None:
        """Initialize Exit instance."""
        super().__init__(code=code)
        self.msg = msg
