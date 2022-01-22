"""Build and interact with FW gears."""
from ...patch import FWTyper
from . import (
    availability,
    build,
    config,
    download,
    export,
    gear_list,
    run,
    update_env,
    upload,
    validate_manifest,
)

gear = FWTyper(name="gear", help=__doc__)


gear.add_command(build.gear_build, name="build")
gear.add_command(
    config.gear_config,
    name="config",
    context_settings={"allow_extra_args": True, "ignore_unknown_options": True},
)
gear.add_command(availability.gear_disable, name="disable")
gear.add_command(download.download_gears, name="download")
gear.add_command(availability.gear_enable, name="enable")
gear.add_command(export.export_gear, name="export")
gear.add_command(gear_list.list_gears, name="list")
gear.add_command(update_env.gear_update_env, name="update-env")
gear.add_command(upload.gear_upload, name="upload")
gear.add_command(run.run_gear, name="run")
gear.add_command(validate_manifest.validate, name="validate-manifest")
