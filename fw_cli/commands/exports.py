# ruff: noqa: PLC0415
"""Export data from FW to a storage."""

import logging

from .. import styles as s
from ..parser import OUTPUT_ARG, Command, boolean_flag, eager_action
from .utils import (
    after_id_arg,
    cron_arg,
    description_arg,
    end_arg,
    exclude_arg,
    fail_fast_arg,
    filter_arg,
    include_arg,
    label_arg,
    level_arg,
    limit_arg,
    page_limit_arg,
    project_arg,
    rules_file_arg,
    schedule_id_arg,
    snapshot_arg,
    start_arg,
    storage_arg,
    storage_override_arg,
)

log = logging.getLogger(__name__)


def handle_resume_local(parser, namespace, values, option_string=None):
    """Handle --resume-local to resume a previously interrupted local download."""
    from .. import utils
    from ..xfer.exports import resume_local_export

    export_id = values
    output = getattr(namespace, "output", utils.OutputFormat.text)
    resume_local_export(export_id, output)
    parser.exit(0)


def cmd_export_run(args):
    r"""Export data from a project via the connector service.

    Examples:
    fw-beta export run \
        --project fw://group/Project \
        --storage d34db33fd34db33fd34db33f \
        --include type=dicom \
        --unzip
    """
    from ..xfer.exports import run

    run(
        project=args.project,
        storage=args.storage,
        snapshot=args.snapshot,
        label=args.label,
        description=args.description,
        level=args.level,
        include=args.include or [],
        exclude=args.exclude or [],
        path=args.path,
        unzip=args.unzip,
        unzip_path=args.unzip_path,
        metadata=args.metadata,
        rules_file=args.rules_file,
        rules=args.rules or [],
        overwrite_existing=args.overwrite_existing,
        delete_extra=args.delete_extra,
        dry_run=args.dry_run,
        limit=args.limit,
        fail_fast=args.fail_fast,
        ignore_conflicts=args.ignore_conflicts,
        storage_override=args.storage_override,
        wait=args.wait,
        output=args.output,
    )


def cmd_export_get(args):
    """Get export by ID.

    Examples:
    fw-beta export get <EXPORT>
    """
    from ..xfer.exports import get

    get(
        export_id=args.export_id,
        wait=args.wait,
        fail=args.fail,
        report=args.report,
        output=args.output,
    )


def cmd_export_list(args):
    """List exports.

    Examples:
    fw-beta exports list --filter status=running
    """
    from ..xfer.exports import list_

    list_(
        filters=args.filters,
        after_id=args.after_id,
        limit=args.limit,
        all_=args.all,
        output=args.output,
    )


def cmd_export_cancel(args):
    """Cancel an export by ID.

    Examples:
    fw-beta export cancel <ID>
    """
    from ..xfer.exports import cancel

    cancel(
        export_id=args.export_id,
        wait=args.wait,
        output=args.output,
    )


def cmd_export_rerun(args):
    """Rerun an export by ID.

    Examples:
    fw-beta export rerun <ID>
    """
    from ..xfer.exports import rerun

    rerun(
        export_id=args.export_id,
        wait=args.wait,
        output=args.output,
    )


def cmd_export_create_schedule(args):
    """Create export schedule."""
    from ..xfer.exports import create_schedule

    create_schedule(
        project=args.project,
        storage=args.storage,
        snapshot=args.snapshot,
        label=args.label,
        description=args.description,
        level=args.level,
        include=args.include or [],
        exclude=args.exclude or [],
        path=args.path,
        unzip=args.unzip,
        unzip_path=args.unzip_path,
        metadata=args.metadata,
        rules_file=args.rules_file,
        rules=args.rules or [],
        overwrite_existing=args.overwrite_existing,
        delete_extra=args.delete_extra,
        dry_run=args.dry_run,
        limit=args.limit,
        fail_fast=args.fail_fast,
        ignore_conflicts=args.ignore_conflicts,
        storage_override=args.storage_override,
        cron=args.cron,
        start=args.start,
        end=args.end,
        output=args.output,
    )


def cmd_export_get_schedule(args):
    """Get export schedule."""
    from ..xfer.exports import get_schedule

    get_schedule(
        schedule_id=args.schedule_id,
        output=args.output,
    )


def cmd_export_list_schedules(args):
    """List export schedules."""
    from ..xfer.exports import list_schedules

    list_schedules(
        filters=args.filters,
        after_id=args.after_id,
        limit=args.limit,
        all_=args.all,
        output=args.output,
    )


def cmd_export_update_schedule(args):
    """Update a scheduled export by ID."""
    from ..xfer.exports import update_schedule

    update_schedule(
        schedule_id=args.schedule_id,
        cron=args.cron,
        start=args.start,
        end=args.end,
        output=args.output,
    )


def cmd_export_cancel_schedule(args):
    """Cancel a scheduled export by ID."""
    from ..xfer.exports import cancel_schedule

    cancel_schedule(
        schedule_id=args.schedule_id,
        output=args.output,
    )


export_command = Command(
    name="export",
    aliases=["exports"],
    description="Export data from FW to a storage",
)

export_command.add(
    "run",
    func=cmd_export_run,
    arguments=[
        project_arg(help_suffix=" to export files from"),
        storage_arg(help_suffix=" to export files to"),
        snapshot_arg(),
        label_arg(),
        description_arg(),
        level_arg(help_suffix=" to export files from"),
        include_arg(help_suffix="  \\[multi allowed]"),
        exclude_arg(help_suffix="  \\[multi allowed]"),
        {
            "names": ["--path"],
            "metavar": "TPL",
            "help": f"Destination path template  [{s.cyan('{prj}/{sub}/{ses}/{acq}/{file}')}]",
        },
        *boolean_flag(
            "unzip", help_on="Unzip archives when exporting to the destination"
        ),
        {
            "names": ["--unzip-path"],
            "metavar": "TYPE",
            "choices": ["basename", "underscore", "original"],
            "help": f"Unzip member naming  [{s.cyan('basename')}|underscore|original]",
        },
        *boolean_flag(
            "metadata", help_on="Export .metadata.json files alongside the data"
        ),
        rules_file_arg(operation="export rules"),
        {
            "names": ["-r", "--rule"],
            "action": "append",
            "dest": "rules",
            "metavar": "RULE",
            "help": r"Additional export rule  \[inline YAML, multi allowed]",
        },
        {
            "names": ["--overwrite"],
            "dest": "overwrite_existing",
            "metavar": "WHEN",
            "default": "auto",
            "choices": ["auto", "never", "always"],
            "help": f"Overwrite existing files  [{s.cyan('auto')}|never|always]",
        },
        *boolean_flag(
            "delete_extra",
            help_on="Remove files that are not part of the export",
        ),
        *boolean_flag(
            "dry_run",
            help_on="Process files without actually transferring them",
        ),
        limit_arg(),
        fail_fast_arg(),
        *boolean_flag(
            "ignore_conflicts",
            help_on="Enable multiple exports on overlapping storages",
        ),
        storage_override_arg(),
        {
            "names": ["--resume-local"],
            "action": eager_action(handle_resume_local),
            "metavar": "EXPORT",
            "help": "Resume a previously interrupted local download",
        },
        *boolean_flag(
            "wait",
            default=True,
            help_on="Wait for the export to finish before exit",
            help_off="Don't wait for the export to finish before exit",
        ),
        OUTPUT_ARG,
    ],
)

export_command.add(
    "get",
    func=cmd_export_get,
    arguments=[
        {
            "names": ["export_id"],
            "metavar": "EXPORT",
            "help": "Export ID to show the details for",
        },
        *boolean_flag("wait", help_on="Wait for the export to finish before exit"),
        *boolean_flag("fail", help_on="Exit with status code 1 if the export failed"),
        {
            "names": ["--report"],
            "metavar": "FMT",
            "choices": ["jsonl", "csv"],
            "help": r"Print export report in the given format \[jsonl|csv]",
        },
        OUTPUT_ARG,
    ],
)

export_command.add(
    "list",
    func=cmd_export_list,
    arguments=[
        filter_arg(),
        after_id_arg(),
        page_limit_arg(),
        *boolean_flag("all", help_on="Display previous runs of scheduled exports"),
        OUTPUT_ARG,
    ],
)

export_command.add(
    "cancel",
    func=cmd_export_cancel,
    arguments=[
        {
            "names": ["export_id"],
            "metavar": "EXPORT",
            "help": "Export ID to cancel",
        },
        *boolean_flag(
            "wait",
            default=True,
            help_on="Wait for the export to finish before exit",
            help_off="Don't wait for the export to finish before exit",
        ),
        OUTPUT_ARG,
    ],
)

export_command.add(
    "rerun",
    func=cmd_export_rerun,
    arguments=[
        {
            "names": ["export_id"],
            "metavar": "EXPORT",
            "help": "Export ID to re-run",
        },
        *boolean_flag(
            "wait",
            default=True,
            help_on="Wait for the export to finish before exit",
            help_off="Don't wait for the export to finish before exit",
        ),
        OUTPUT_ARG,
    ],
)

schedule_command = Command(
    name="schedule",
    aliases=["schedules"],
    description="Schedule exports to run later or repeatedly",
)

schedule_command.add(
    "create",
    func=cmd_export_create_schedule,
    arguments=[
        project_arg(help_suffix=" to export files from"),
        storage_arg(help_suffix=" to export files to"),
        snapshot_arg(),
        label_arg(),
        description_arg(),
        level_arg(help_suffix=" to export files from"),
        include_arg(help_suffix="  \\[multi allowed]"),
        exclude_arg(help_suffix="  \\[multi allowed]"),
        {
            "names": ["--path"],
            "metavar": "TPL",
            "help": f"Destination path template  [{s.cyan('{prj}/{sub}/{ses}/{acq}/{file}')}]",
        },
        *boolean_flag(
            "unzip", help_on="Unzip archives when exporting to the destination"
        ),
        {
            "names": ["--unzip-path"],
            "metavar": "TYPE",
            "choices": ["basename", "underscore", "original"],
            "help": f"Unzip member naming  [{s.cyan('basename')}|underscore|original]",
        },
        *boolean_flag(
            "metadata", help_on="Export .metadata.json files alongside the data"
        ),
        rules_file_arg(operation="export rules"),
        {
            "names": ["-r", "--rule"],
            "action": "append",
            "dest": "rules",
            "metavar": "RULE",
            "help": r"Additional export rule  \[inline YAML, multi allowed]",
        },
        {
            "names": ["--overwrite"],
            "dest": "overwrite_existing",
            "metavar": "WHEN",
            "default": "auto",
            "choices": ["auto", "never", "always"],
            "help": f"Overwrite existing files  [{s.cyan('auto')}|never|always]",
        },
        *boolean_flag(
            "delete_extra",
            help_on="Remove files that are not part of the export",
        ),
        *boolean_flag(
            "dry_run",
            help_on="Process files without actually transferring them",
        ),
        limit_arg(),
        fail_fast_arg(),
        *boolean_flag(
            "ignore_conflicts",
            help_on="Enable multiple exports on overlapping storages",
        ),
        storage_override_arg(),
        cron_arg(),
        start_arg(),
        end_arg(),
        OUTPUT_ARG,
    ],
)

schedule_command.add(
    "get",
    func=cmd_export_get_schedule,
    arguments=[
        schedule_id_arg(" to show details for"),
        OUTPUT_ARG,
    ],
)

schedule_command.add(
    "list",
    func=cmd_export_list_schedules,
    arguments=[
        filter_arg(),
        after_id_arg(),
        page_limit_arg(),
        *boolean_flag("all", help_on="Display previous runs of scheduled exports"),
        OUTPUT_ARG,
    ],
)

schedule_command.add(
    "update",
    func=cmd_export_update_schedule,
    arguments=[
        schedule_id_arg(" to update"),
        cron_arg(),
        start_arg(),
        end_arg(),
        OUTPUT_ARG,
    ],
)

schedule_command.add(
    "cancel",
    func=cmd_export_cancel_schedule,
    arguments=[
        schedule_id_arg(" to cancel"),
        OUTPUT_ARG,
    ],
)

export_command.add(schedule_command)
