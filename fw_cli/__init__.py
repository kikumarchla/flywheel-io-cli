"""Package version."""
import importlib.metadata as importlib_metadata

from . import patch  # pylint: disable=unused-import

__version__ = importlib_metadata.version(__name__)

ENV_PREFIX = "FW_CLI"
