"""Build and interact with FW gears.

Option details:

    Enable/Disable:
        Enable or disable gear version(s). Provide a gear name, gear name and
        version, or an id.  If one gear version is matched, that gear will be
        changed, if multiple are matched, you will be prompted to choose which
        one(s) to change.
"""
from ...patch import FWTyper
from . import build, common, config, create, export, gear_list, run, update_env, upload

gear = FWTyper(
    name="gear", callback=common.gear_options, help=__doc__, invoke_without_command=True
)


gear.add_command(gear_list.list_gears, name="list")
gear.add_command(create.gear_create, name="create")
gear.add_command(config.gear_config, name="config")
gear.add_command(build.gear_build, name="build")
gear.add_command(update_env.gear_update_env, name="update-env")
gear.add_command(run.run_gear, name="run")
gear.add_command(upload.gear_upload, name="upload")
gear.add_command(export.export_gear, name="export")
