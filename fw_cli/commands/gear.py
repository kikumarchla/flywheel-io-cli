# ruff: noqa: PLC0415
"""Build and interact with FW gears."""

import logging
from pathlib import Path

from ..parser import OUTPUT_ARG, Command, bool_flag

log = logging.getLogger(__name__)


def cmd_gear_options(args):
    """Handle gear command options (--validate, --enable, --disable)."""
    # Count how many exclusive options were provided
    exclusive_options = [args.validate, args.enable, args.disable]
    provided = [
        opt for opt in exclusive_options if opt is not None and opt is not False
    ]

    # Check for mutually exclusive options
    if len(provided) > 1:
        from ..exceptions import Error

        raise Error(
            "Options --validate, --enable, and --disable are mutually exclusive",
            exit_code=2,
        )

    # These are mutually exclusive options handled at the gear command level
    if args.validate is not None:
        from ..gear.common import gear_validate_impl

        gear_validate_impl(args.validate)
        return True
    elif args.enable is not None:
        from ..gear.common import gear_enable_impl

        gear_enable_impl(args.enable)
        return True
    elif args.disable is not None:
        from ..gear.common import gear_disable_impl

        gear_disable_impl(args.disable)
        return True
    return False  # pragma: no cover


def cmd_gear_ls(args):
    """List installed gears with a simple or full filter.

    Examples:
    fw-beta gear list test
        Search for gears containing 'test' in the name

    fw-beta gear list --filter gear.name=test -a
        Search for all versions (but not disabled versions) of gear with name 'test'

    fw-beta gear list --filter gear.name=test -a -d
        Search for all versions (including disabled versions) of a gear with name 'test'

    fw-beta gear list --filter created>2021-10-01
        Search for gears uploaded in the last month

    fw-beta gear list --filter created>2021-10-01T00:00:00,gear.name=test
        Combine filters, search for gear name and created with time control
    """
    from ..gear.ls import list_gears

    list_gears(
        simple_filter=args.simple_filter,
        f_filter=args.filter,
        limit=args.limit,
        all_versions=args.all_versions,
        disabled=args.disabled,
        output=args.output,
    )


def cmd_gear_build(args):
    """Build a gear container in the specified directory.

    If no directory is specified, the current directory is used.

    By default 'gear build' will update the environment key in your manifest
    with the environment variables in the built image.

    Docker and Podman arguments can be passed through to the container by
    using '--' followed by the args. In this case, the 'directory' argument
    must be passed explicitly (e.g. "." for the current directory).

    Examples:
    fw-beta gear build
        Build the gear in the current directory.

    fw-beta gear build --env-ignore EDITOR
        Build gear image, update environment and also ignore the EDITOR variable.

    fw-beta gear build --env-dry-run
        Build gear image, don't update environment key in manifest, instead
        print out what would be updated.

    fw-beta gear build . -- --pull --no-cache
        Build the gear in the current directory with '--pull' and '--no-cache'
        options passed to the underlying container build command.
    """
    from ..gear.build import gear_build

    gear_build(
        directory=args.directory,
        update_env=args.update_env,
        env_ignore=args.env_ignore or [],
        dry_run=args.env_dry_run,
        pass_thru=args.pass_thru or [],
    )


def cmd_gear_config(args):
    """Build config.json for local gear running/testing.

    Examples:
    fw-beta gear config --new
        Create a new config from default options in manifest.

    fw-beta gear config --show
        Show possible configuration and input options

    fw-beta gear config -c debug=true -i input_file=/home/flywheel/nifti1.nii.gz
        Set the debug option to true and add a file input

    fw-beta gear config -i api_key=$my_api_key
        Set input api key from environment
    """
    from ..gear.config import gear_config

    gear_config(
        path=args.path,
        new=args.new,
        show=args.show,
        input_items=args.input,
        config_items=args.config,
        destination=args.destination,
    )


def cmd_gear_create(args):
    """Create a new gear for development.

    Create a new gear in the specified directory using the specified template,
    base docker image, and provided information.
    """
    from ..gear.create import gear_create

    gear_create(
        directory=args.directory,
        label=args.label,
        name=args.name,
        author=args.author,
        image=args.image,
        template=args.template,
        category=args.category,
        description=args.description,
        sdk_enabled=args.sdk,
        sdk_readonly=args.sdk_readonly,
        cite=args.cite,
        lic=args.license,
        url=args.url,
    )


def cmd_gear_export(args):
    """Export gear(s) from Flywheel to another site or local.

    Specify a gear or list of gears and an optional profile name for the
    destination site. The destination profile specified must match an existing
    logged in profile, and the user must also be logged into a source site.

    Examples:
    fw-beta gear export 619542005c0c1baeeb68981a test-1 test-2:0.1.2
        This will download:
        * The gear with ID 619542005c0c1baeeb68981a
        * The latest version of 'test-1'
        * Version 0.1.2 of 'test-2'

    fw-beta --profile my-site gear export -a test-1 -d my-other-site
        This will present a list of 'test-1' versions from the site matching
        profile 'my-site' from which you can choose which version(s) to export
        to destination site with profile 'my-other-site'.
    """
    from ..gear.export import export_gear

    export_gear(
        names_or_ids=args.names_or_ids,
        dest=args.destination,
        all_versions=args.all_versions,
        path=args.path,
    )


def cmd_gear_install(args):
    """Install a gear from the gear exchange."""
    from ..gear.install import gear_install

    gear_install(
        name=args.name,
        version=args.version,
        category=args.category,
        yes=args.yes,
    )


def cmd_gear_permission(args):
    """Show or modify gear permissions."""
    from ..gear.permission import permission

    permission(
        gear_name=args.gear_name,
        add=args.add,
        delete=args.delete,
        reset=args.reset,
        project=args.project or [],
        user=args.user or [],
    )


def cmd_gear_run(args):
    """Run a Flywheel gear locally.

    Can either be used in conjunction with 'job pull' to pull a gear job that
    has already ran and mimic the run locally and run locally, or can be used
    with 'gear config' to build up a config.json from scratch and run a gear
    which has not been run on Flywheel yet.

    Docker and Podman arguments can be passed through to the container by
    using '--' followed by the args. In this case, the 'location' argument
    must be passed explicitly (e.g. "." for the current directory).

    Examples:
    fw-beta gear run . -- --entrypoint 'python run.py' --interactive
        Run the gear in the current directory (from 'job pull' or 'gear
        run --prepare') interactively, replacing the command in the
        manifest with python run.py.

    fw-beta gear run /var/testgear_0.0.1 -- --volume="$(pwd)/config:/flywheel/v0/input"
        Run the gear in the directory '/var/testgear_0.0.1' and additionally
        mount the folder '$(pwd)/config' to the container at '/flywheel/v0/input'.
    """
    from ..gear.run import run_gear

    run_gear(
        location=args.location,
        prepare=args.prepare,
        prepare_dir=args.prepare_dir,
        pass_thru=args.pass_thru or [],
    )


def cmd_gear_update(args):
    """Update gears from the gear exchange.

    Specify a gear name to update a single gear, or use --all to update all installed gears.

    Examples:
    fw-beta gear update --all
        Update all installed gears to their latest versions.

    fw-beta gear update my-gear
        Update a specific gear to its latest version.

    fw-beta gear update my-gear --yes
        Update a specific gear without confirmation.
    """
    from ..gear.update import gear_update

    gear_update(
        gear_name=args.gear_name,
        all_gears=args.all,
        yes=args.yes,
    )


def cmd_gear_upload(args):
    """Build, tag and upload a gear to the Flywheel registry.

    Docker build, tag and push to Flywheel instance registry with configuration
    extracted from manifest.json, register gear to Flywheel instance.
    """
    from ..gear.upload import gear_upload

    gear_upload(
        path=args.path,
        category=args.category,
    )


def cmd_gear_version(args):
    """Show or update the version of a gear in the specified directory.

    Examples:
    fw-beta gear version
        Print out current gear version

    fw-beta gear version 1.2.1 -d /tmp/gear/my-gear
        Update the gear at '/tmp/gear/my-gear' to version 1.2.1
    """
    from ..gear.version import gear_version

    gear_version(
        version=args.version,
        directory=args.directory,
    )


gear_command = Command(
    name="gear",
    aliases=["gears"],
    description="Build and interact with FW gears",
    func=cmd_gear_options,
    arguments=[
        {
            "names": ["--validate"],
            "type": Path,
            "default": None,
            "metavar": "PATH",
            "help": "Validate gear manifest at path",
        },
        {
            "names": ["--enable"],
            "type": str,
            "default": None,
            "metavar": "GEAR",
            "help": "Enable gears by ID or name and version",
        },
        {
            "names": ["--disable"],
            "type": str,
            "default": None,
            "metavar": "GEAR",
            "help": "Disable gears by ID or name and version",
        },
    ],
)

gear_command.add(
    "ls",
    func=cmd_gear_ls,
    aliases=["list"],
    arguments=[
        {
            "names": ["simple_filter"],
            "nargs": "?",
            "default": "",
            "metavar": "FILTER",
            "help": "Simple gear name filter, equivalent to '-f gear.name=~<value>'",
        },
        {
            "names": ["-f", "--filter"],
            "metavar": "EXPR",
            "default": "",
            "help": "Optional filter for gears, overrides 'simple_filter'",
        },
        {
            "names": ["-l", "--limit"],
            "type": int,
            "default": 100,
            "metavar": "N",
            "help": "Number of gears to return",
        },
        {
            "names": ["-a", "--all-versions"],
            "action": "store_true",
            "default": False,
            "help": "Return all gear versions",
        },
        {
            "names": ["-d", "--disabled"],
            "action": "store_true",
            "default": False,
            "help": "Include disabled gears as well",
        },
        OUTPUT_ARG,
    ],
)

gear_command.add(
    "build",
    func=cmd_gear_build,
    arguments=[
        {
            "names": ["directory"],
            "nargs": "?",
            "type": Path,
            "default": Path.cwd(),
            "metavar": "DIR",
            "help": "Directory to mount (optional, default=$PWD)",
        },
        *bool_flag(
            "update_env",
            dest="update_env",
            default=True,
            help_on="Update environment in manifest from built image",
            help_off="Don't update environment in manifest",
        ),
        {
            "names": ["-i", "--env-ignore"],
            "action": "append",
            "dest": "env_ignore",
            "metavar": "KEY",
            "help": "<key>=[YES/no] variables to customize the default ignore list",
        },
        {
            "names": ["--env-dry-run"],
            "dest": "env_dry_run",
            "action": "store_true",
            "default": False,
            "help": "Don't update environment, only show what would be updated",
        },
        {
            "names": ["pass_thru"],
            "nargs": "*",
            "metavar": "ARGS",
            "help": "Additional arguments to pass to docker/podman build",
        },
    ],
)

gear_command.add(
    "config",
    func=cmd_gear_config,
    arguments=[
        {
            "names": ["path"],
            "nargs": "?",
            "type": Path,
            "default": Path.cwd(),
            "metavar": "PATH",
            "help": "Path to folder with manifest",
        },
        {
            "names": ["-n", "--new"],
            "action": "store_true",
            "default": False,
            "help": "Create a new config from manifest in directory",
        },
        {
            "names": ["-s", "--show"],
            "action": "store_true",
            "default": False,
            "help": "Show all config and input options",
        },
        {
            "names": ["-i", "--input"],
            "action": "append",
            "dest": "input",
            "metavar": "KEY=VALUE",
            "help": "Key value pair of <input_name>=<value> (can be chained)",
        },
        {
            "names": ["-c", "--config"],
            "action": "append",
            "dest": "config",
            "metavar": "KEY=VALUE",
            "help": "Key value pair of <config_name>=<value> (can be chained)",
        },
        {
            "names": ["-d", "--destination"],
            "metavar": "DEST",
            "help": "Destination for gear run. FW path or ID",
        },
    ],
)

gear_command.add(
    "create",
    func=cmd_gear_create,
    arguments=[
        {
            "names": ["directory"],
            "nargs": "?",
            "type": Path,
            "default": Path.cwd(),
            "metavar": "DIR",
            "help": "Directory to create gear in (optional, default=$PWD)",
        },
        {
            "names": ["-l", "--label"],
            "default": "My new gear",
            "metavar": "LABEL",
            "help": "Human friendly label for your gear",
        },
        {
            "names": ["-n", "--name"],
            "default": "new-gear",
            "metavar": "NAME",
            "help": "Machine friendly name for your gear",
        },
        {
            "names": ["-a", "--author"],
            "metavar": "AUTHOR",
            "help": "Gear author, e.g. 'Firstname Lastname <name@email.com>'",
        },
        {
            "names": ["-i", "--image"],
            "default": "",
            "metavar": "IMAGE",
            "help": "Base image from choice or custom image",
        },
        {
            "names": ["-t", "--template"],
            "default": "",
            "metavar": "TEMPLATE",
            "help": "Template for building gear",
        },
        {
            "names": ["-c", "--category"],
            "default": "",
            "metavar": "CATEGORY",
            "help": "Gear category",
        },
        {
            "names": ["-d", "--description"],
            "default": "Awesome new gear",
            "metavar": "DESC",
            "help": "Gear description",
        },
        {
            "names": ["-s", "--sdk"],
            "action": "store_true",
            "default": False,
            "help": "Enable SDK usage in this gear",
        },
        {
            "names": ["--sdk-readonly"],
            "action": "store_true",
            "default": False,
            "help": "Make SDK read-only in this gear. Implies --sdk",
        },
        {
            "names": ["--cite"],
            "default": "",
            "metavar": "CITE",
            "help": "Gear citation information",
        },
        {
            "names": ["--license"],
            "default": "MIT",
            "metavar": "LICENSE",
            "help": "Gear license, defaults to MIT",
        },
        {
            "names": ["--url"],
            "default": "",
            "metavar": "URL",
            "help": "Project source URL",
        },
    ],
)

gear_command.add(
    "export",
    func=cmd_gear_export,
    arguments=[
        {
            "names": ["names_or_ids"],
            "nargs": "+",
            "metavar": "GEAR",
            "help": "List of gear(s) to export by name (+ version) or id",
        },
        {
            "names": ["-d", "--destination"],
            "default": "",
            "metavar": "PROFILE",
            "help": "Destination profile for sites to which to export the gear(s)",
        },
        {
            "names": ["-a", "--all-versions"],
            "action": "store_true",
            "default": False,
            "help": "Show all versions of gears specified with just a <name>",
        },
        {
            "names": ["-p", "--path"],
            "type": Path,
            "default": Path("/tmp/gear/download"),
            "metavar": "PATH",
            "help": "Directory to download gears into",
        },
    ],
)

gear_command.add(
    "install",
    func=cmd_gear_install,
    arguments=[
        {
            "names": ["-n", "--name"],
            "required": True,
            "metavar": "NAME",
            "help": "The name of the gear to install",
        },
        {
            "names": ["-v", "--version"],
            "default": "latest",
            "metavar": "VERSION",
            "help": "Version of the gear to install. Latest version pulled if unspecified",
        },
        {
            "names": ["-c", "--category"],
            "metavar": "CATEGORY",
            "help": "Gear category. Overwrites value found in manifest",
        },
        {
            "names": ["--yes"],
            "action": "store_true",
            "default": False,
            "help": "Skip confirmation for gear installation",
        },
    ],
)

gear_command.add(
    "permission",
    func=cmd_gear_permission,
    arguments=[
        {
            "names": ["gear_name"],
            "metavar": "GEAR",
            "help": "Gear name",
        },
        {
            "names": ["-a", "--add"],
            "action": "store_true",
            "default": False,
            "help": "Add the provided permissions",
        },
        {
            "names": ["-d", "--delete"],
            "action": "store_true",
            "default": False,
            "help": "Delete the provided permissions",
        },
        {
            "names": ["-r", "--reset"],
            "action": "store_true",
            "default": False,
            "help": "Reset permissions to default",
        },
        {
            "names": ["-p", "--project"],
            "action": "append",
            "dest": "project",
            "metavar": "ID",
            "help": "Project ID(s) to add or remove",
        },
        {
            "names": ["-u", "--user"],
            "action": "append",
            "dest": "user",
            "metavar": "ID",
            "help": "User ID(s) to add or remove",
        },
    ],
)

gear_command.add(
    "run",
    func=cmd_gear_run,
    arguments=[
        {
            "names": ["location"],
            "nargs": "?",
            "type": Path,
            "default": Path.cwd(),
            "metavar": "PATH",
            "help": "Location of the gear directory, defaults to current directory",
        },
        {
            "names": ["-p", "--prepare"],
            "action": "store_true",
            "default": False,
            "help": "Prepare gear run in <prepare-dir>",
        },
        {
            "names": ["-d", "--prepare-dir"],
            "type": Path,
            "metavar": "DIR",
            "help": "Location where to prepare gear run directory",
        },
        {
            "names": ["pass_thru"],
            "nargs": "*",
            "metavar": "ARGS",
            "help": "Additional arguments to pass to docker/podman run",
        },
    ],
)

gear_command.add(
    "update",
    func=cmd_gear_update,
    arguments=[
        {
            "names": ["gear_name"],
            "nargs": "?",
            "default": None,
            "metavar": "GEAR",
            "help": "Name of the gear to update (optional if --all is specified)",
        },
        {
            "names": ["--all"],
            "action": "store_true",
            "default": False,
            "help": "Update all installed gears to their latest versions",
        },
        {
            "names": ["--yes"],
            "action": "store_true",
            "default": False,
            "help": "Skip confirmation for gear updates",
        },
    ],
)

gear_command.add(
    "upload",
    func=cmd_gear_upload,
    arguments=[
        {
            "names": ["path"],
            "nargs": "?",
            "type": Path,
            "default": Path.cwd(),
            "metavar": "PATH",
            "help": "Directory containing gear to upload",
        },
        {
            "names": ["-c", "--category"],
            "metavar": "CATEGORY",
            "help": "Gear category. Overwrites value found in manifest",
        },
    ],
)

gear_command.add(
    "version",
    func=cmd_gear_version,
    arguments=[
        {
            "names": ["version"],
            "nargs": "?",
            "default": "",
            "metavar": "VERSION",
            "help": "New version for gear (optional)",
        },
        {
            "names": ["-d", "--directory"],
            "type": Path,
            "default": Path.cwd(),
            "metavar": "DIR",
            "help": "Directory containing gear (optional)",
        },
    ],
)
