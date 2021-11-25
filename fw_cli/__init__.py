"""Flywheel CLI."""
try:
    from importlib.metadata import version
except ImportError:  # pragma: no cover
    from importlib_metadata import version  # type: ignore

from . import patch  # pylint: disable=unused-import

__version__ = version(__name__)
ENV_PREFIX = "FW_CLI"
