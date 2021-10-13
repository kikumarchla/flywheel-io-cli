"""Build and interact with FW gears."""
from ...patch import FWTyper
from . import build, config, run, update_env, upload, validate_manifest

gear = FWTyper(name="gear", help=__doc__)


gear.add_command(build.gear_build, name="build")
gear.add_command(config.gear_config, name="config")
gear.add_command(update_env.gear_update_env, name="update-env")
gear.add_command(upload.gear_upload, name="upload")
gear.add_command(run.run_gear, name="run")
gear.add_command(validate_manifest.validate, name="validate-manifest")
