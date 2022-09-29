"""Flywheel CLI."""
from importlib.metadata import version

from . import patch  # pylint: disable=unused-import

__version__ = version(__name__)
ENV_PREFIX = "FW_CLI"
