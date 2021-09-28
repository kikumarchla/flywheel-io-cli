"""Package version."""
# pylint: disable=unused-import
import importlib.metadata as importlib_metadata

from . import patch

__version__ = importlib_metadata.version(__name__)

ENV_PREFIX = "FW_CLI"

try:
    import flywheel_gear_toolkit
except ImportError:  # pragma: no cover
    flywheel_gear_toolkit = None
