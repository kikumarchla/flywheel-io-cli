"""Build and interact with FW gears."""
from ...patch import FWTyper
from .validate_manifest import validate

gear = FWTyper(name="gear", help=__doc__)
gear.add_command(validate, name="validate-manifest")
