# ruff: noqa: PLC0415
"""Interact with and control FW jobs."""

import logging
from pathlib import Path

from .. import styles as s
from ..parser import OUTPUT_ARG, Command, boolean_flag

log = logging.getLogger(__name__)


def cmd_job_ls(args):
    """List jobs on Flywheel.

    Examples:
    fw-beta job ls -g my-gear
        List jobs for gear 'my-gear'

    fw-beta job ls -u <email> -s pending
        List my current pending jobs
    """
    from ..job.ls import job_ls

    job_ls(
        gear_name=args.gear or [],
        user=args.user or [],
        gear_state=args.state or [],
        project=args.project or [],
        f_filter=args.filter,
        limit=args.limit,
        ascending=args.ascending,
        output=args.output,
    )


def cmd_job_pull(args):
    """Pull job assets and generate docker command to run job locally."""
    from ..job.pull import job_pull

    job_pull(
        job_id=args.job_id,
        output_dir=args.output_dir,
        image=args.image,
    )


def cmd_job_retry(args):
    """Retry a job, creating a new job if it has already been retried."""
    from ..job.retry import job_retry

    job_retry(
        job_id=args.job_id,
        force=args.force,
    )


def cmd_job_run(args):
    """Run a job with the specified gear.

    This command runs a job on a Flywheel site using the specified gear and version.
    The user will be prompted to provide input files and configuration values.

    By default, the gear's configuration values remain unchanged. However, you can use
    the -m/--modify-config option to modify them. When this option is used, you will be
    prompted to adjust each configuration value before execution. If a gear has a required
    configuration option for which no default value is provided, you will be prompted to
    enter a value.

    A destination container can be specified using the -d/--destination option. If not provided,
    the destination will be determined based on the input files. For an analysis job, the destination
    by default will be the session of the first input file. For a non-analysis job, the destination
    will be the parent of the first input file.

    Note that input files and destination containers may be specified in any of the following formats:
      * A Flywheel container / file ID
      * A Flywheel path (i.e. fw://<group>/<project>/<subject>/<session>/<acquisition>)
        * The "fw://" portion of the string may be omitted.

    Examples:
    fw-beta job run gear_name 1.0.0
        Run a job with the specified gear.

    fw-beta job run gear_name 1.0.0 -m
        Modify the gear configuration before running.

    fw-beta job run gear_name 1.0.0 -d fw://path/to/container
        Specify the destination container for the job.

    fw-beta job run gear_name 1.0.0 -y
        Automatically answer yes to all prompts.
    """
    from ..job.run import job_run

    job_run(
        gear_name=args.gear_name,
        gear_version=args.gear_version,
        modify_config=args.modify_config,
        destination_param=args.destination,
        yes=args.yes,
    )


def cmd_job_batch_run(args):
    """Run a batch job with the specified gear and container.

    This command runs a batch job, executing a gear across multiple containers
    simultaneously.

    By default, the gear's configuration values remain unchanged. However, you can use
    the -m/--modify-config option to modify them. When this option is used, you will be
    prompted to adjust each configuration value before execution. If a gear has a required
    configuration option for which no default value is provided, you will be prompted to
    enter a value.

    The optional-input-policy option determines how optional input files are handled during the batch run:
    - ignored (default): The gear runs without an optional input file.
    - flexible: The gear runs and populates the optional input if a matching file is
      found.
    - required: The gear only runs in containers where a matching file is found for
      the optional input.

    Containers may be specified in any of the following formats:
    * A Flywheel container ID
    * A Flywheel path (i.e. fw://<group>/<project>/<subject>/<session>/<acquisition>)
        * The "fw://" portion of the string may be omitted.

    Examples:
    fw-beta job batch run gear_name 1.0.0 'fw://path/to/container1' 'fw://container2'
        Run a batch job with the specified gear and containers.

    fw-beta job batch run gear_name 1.0.0 'fw://path/to/container' -m
        Modify the gear configuration before running.

    fw-beta job batch run gear_name 1.0.0 'fw://path/to/container' -o flexible
        Handle optional input files flexibly.

    fw-beta job batch run gear_name 1.0.0 'fw://path/to/container' -y
        Automatically answer yes to all prompts.
    """
    from ..job.batch.batch_run import batch_run

    batch_run(
        gear_name=args.gear_name,
        gear_version=args.gear_version,
        containers=args.containers,
        modify_config=args.modify_config,
        optional_policy=args.optional_input_policy,
        yes=args.yes,
    )


job_command = Command(
    name="job",
    aliases=["jobs"],
    description="Interact with and control FW jobs",
)

job_command.add(
    "ls",
    func=cmd_job_ls,
    aliases=["list"],
    arguments=[
        {
            "names": ["-g", "--gear"],
            "action": "append",
            "dest": "gear",
            "metavar": "NAME",
            "help": "Filter by name of gear",
        },
        {
            "names": ["-u", "--user"],
            "action": "append",
            "dest": "user",
            "metavar": "EMAIL",
            "help": "Filter by user",
        },
        {
            "names": ["-s", "--state"],
            "action": "append",
            "dest": "state",
            "metavar": "STATE",
            "help": "Filter by job state",
        },
        {
            "names": ["-p", "--project"],
            "action": "append",
            "dest": "project",
            "metavar": "PRJ",
            "help": "Filter by project ID or path",
        },
        {
            "names": ["-f", "--filter"],
            "metavar": "FILT",
            "default": "",
            "help": "Optional filter for gears, overrides simple filters",
        },
        {
            "names": ["-l", "--limit"],
            "type": int,
            "default": 100,
            "metavar": "N",
            "help": "Number of jobs to return",
        },
        {
            "names": ["-a", "--ascending"],
            "action": "store_true",
            "default": False,
            "help": "Sort jobs ascending by creation date",
        },
        OUTPUT_ARG,
    ],
)

job_command.add(
    "pull",
    func=cmd_job_pull,
    arguments=[
        {
            "names": ["job_id"],
            "metavar": "JOB_ID",
            "help": "ID of job to pull",
        },
        {
            "names": ["output_dir"],
            "nargs": "?",
            "metavar": "DIR",
            "default": Path.cwd(),
            "type": Path,
            "help": "Output directory path",
        },
        *boolean_flag(
            "image",
            default=True,
            help_on="Pull gear image if not present",
            help_off="Don't pull gear image",
        ),
    ],
)

job_command.add(
    "retry",
    func=cmd_job_retry,
    arguments=[
        {
            "names": ["job_id"],
            "metavar": "JOB_ID",
            "help": "ID of job to retry",
        },
        {
            "names": ["-f", "--force"],
            "action": "store_true",
            "default": False,
            "help": "Force relaunch if job has already been retried. Bypasses prompt",
        },
    ],
)

job_command.add(
    "run",
    func=cmd_job_run,
    arguments=[
        {
            "names": ["gear_name"],
            "metavar": "GEAR_NAME",
            "help": "Name of the gear to run",
        },
        {
            "names": ["gear_version"],
            "metavar": "VERSION",
            "help": "Version of the gear to run",
        },
        {
            "names": ["-m", "--modify-config"],
            "action": "store_true",
            "default": False,
            "help": "Modify gear configuration before running",
        },
        {
            "names": ["-d", "--destination"],
            "metavar": "DEST",
            "help": "Destination for the job",
        },
        {
            "names": ["-y", "--yes"],
            "action": "store_true",
            "default": False,
            "help": "Automatically answer yes to all prompts",
        },
    ],
)

batch_command = Command(
    name="batch",
    description="Run batch jobs",
)

batch_command.add(
    "run",
    func=cmd_job_batch_run,
    arguments=[
        {
            "names": ["gear_name"],
            "metavar": "GEAR_NAME",
            "help": "Name of the gear to run",
        },
        {
            "names": ["gear_version"],
            "metavar": "VERSION",
            "help": "Version of the gear to run",
        },
        {
            "names": ["containers"],
            "nargs": "+",
            "metavar": "CONTAINER",
            "help": "List of container paths or IDs",
        },
        {
            "names": ["-m", "--modify-config"],
            "action": "store_true",
            "default": False,
            "help": "Modify gear configuration before running",
        },
        {
            "names": ["-o", "--optional-input-policy"],
            "metavar": "POLICY",
            "default": "ignored",
            "choices": ["ignored", "flexible", "required"],
            "help": f"Policy for handling optional input files [{s.cyan('ignored')}|flexible|required]",
        },
        {
            "names": ["-y", "--yes"],
            "action": "store_true",
            "default": False,
            "help": "Automatically answer yes to all prompts",
        },
    ],
)

job_command.add(batch_command)
