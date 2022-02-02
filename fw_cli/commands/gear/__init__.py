"""Build and interact with FW gears."""
from ...patch import FWTyper
from . import (
    availability,
    build,
    config,
    common,
    create,
    download,
    export,
    gear_list,
    gears,
    run,
    update_env,
    upload,
    validate_manifest,
)

gear = FWTyper(
    name="gear",
    callback=common.gear_options,
    help=__doc__,
    invoke_without_command=True
)


gear.add_command(build.gear_build, name="build")
gear.add_command(config.gear_config, name="config")
gear.add_command(create.gear_create, name="create")
gear.add_command(availability.gear_disable, name="disable")
gear.add_command(download.download_gears, name="download")
gear.add_command(availability.gear_enable, name="enable")
gear.add_command(export.export_gear, name="export")
gear.add_command(gear_list.list_gears, name="list")
gear.add_command(update_env.gear_update_env, name="update-env")
gear.add_command(upload.gear_upload, name="upload")
gear.add_command(run.run_gear, name="run")
gear.add_command(validate_manifest.validate, name="validate-manifest")
