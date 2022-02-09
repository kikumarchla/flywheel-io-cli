"""Build and interact with FW gears."""
from ...patch import FWGroup, FWTyper
from . import (
    build,
    common,
    config,
    create,
    export,
    gear_list,
    run,
    update_env,
    upload,
    version,
)

gear = FWTyper(
    name="gear",
    cls=FWGroup,
    callback=common.gear_options,
    help=__doc__,
    invoke_without_command=True,
)


gear.add_command(create.gear_create, name="create")
gear.add_command(config.gear_config, name="config")
gear.add_command(build.gear_build, name="build")
gear.add_command(update_env.gear_update_env, name="update-env")
gear.add_command(run.run_gear, name="run")
gear.add_command(upload.gear_upload, name="upload")
gear.add_command(gear_list.list_gears, name="list")
gear.add_command(export.export_gear, name="export")
gear.add_command(version.gear_version, name="version")
