"""Flywheel CLI models."""
import typing as t

CommandFunctionType = t.TypeVar("CommandFunctionType", bound=t.Callable[..., t.Any])
