"""Build and interact with FW gears."""
from ...patch import FWTyper
from .config import gear_config
from .validate_manifest import validate

gear = FWTyper(name="gear", help=__doc__)

gear.add_command(gear_config, name="config")
gear.add_command(validate, name="validate-manifest")
