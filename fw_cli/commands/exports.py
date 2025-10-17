# ruff: noqa: PLC0415
"""Export data from FW to a storage."""

import argparse
import logging

from .. import styles as s
from ..parser import OUTPUT_ARG, Command, boolean_flag

log = logging.getLogger(__name__)


class ResumeLocalExportAction(argparse.Action):
    """Eager action to handle --resume-local before other argument validation."""

    def __call__(self, parser, namespace, values, option_string=None):
        from pathlib import Path
        from ..exceptions import Error
        from ..xfer.exports import get_export, LocalFileDownloader
        from .. import utils

        export_id = values
        exp = get_export(export_id, join=["storage", "blob_session"])
        err_prefix = "Cannot use --resume-local: export"

        if not (blob_session := exp.get("blob_session")):
            raise Error(
                f"{err_prefix} storage is not local ({exp.get('storage', {}).get('url', 'unknown')})"
            )
        if not (local_path := blob_session.get("local_path")):
            raise Error(
                f"{err_prefix} storage is not local ({exp.get('storage', {}).get('url', 'unknown')})"
            )

        dst_dir = Path(local_path).expanduser().resolve()
        if not dst_dir.is_dir():
            raise Error(f"{err_prefix} local path is not a directory ({dst_dir})")

        downloader = LocalFileDownloader(blob_session, dst_dir)
        downloader.start()

        try:
            from ..xfer.exports import get_ as get_export_impl

            # Get output format from namespace if already set, otherwise use default
            output = getattr(namespace, "output", utils.OutputFormat.text)
            get_export_impl(
                export_id=exp["_id"],
                wait=True,
                fail=True,
                report=None,
                output=output,
                downloader=downloader,
            )
        finally:
            if downloader:
                downloader.stop()
                downloader.join()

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
        {
            "names": ["--resume-local"],
            "action": ResumeLocalExportAction,
            "metavar": "EXPORT",
            "help": "Resume a previously interrupted local download",
        },
        {
            "names": ["-p", "--project"],
            "required": True,
            "metavar": "PRJ",
            "help": "Flywheel project to export files from",
        },
        {
            "names": ["-s", "--storage"],
            "required": True,
            "metavar": "ID",
            "help": "Destination storage to export files to",
        },
        {
            "names": ["--snapshot"],
            "metavar": "SNAPSHOT",
            "help": "Use a specific snapshot instead of creating one",
        },
        {
            "names": ["--label"],
            "metavar": "TXT",
            "help": r"Label to assign to the export  [default: generated]",
        },
        {
            "names": ["--description"],
            "metavar": "TXT",
            "help": r"Description to assign to the export",
        },
        {
            "names": ["-l", "--level"],
            "metavar": "LVL",
            "help": "Flywheel container hierarchy level to export files from",
        },
        {
            "names": ["-i", "--include"],
            "action": "append",
            "dest": "include",
            "metavar": "FILT",
            "help": rf"Include only files matching filter {s.cyan('FILT')}  \[multi allowed]",
        },
        {
            "names": ["-e", "--exclude"],
            "action": "append",
            "dest": "exclude",
            "metavar": "FILT",
            "help": rf"Exclude any files matching filter {s.cyan('FILT')}  \[multi allowed]",
        },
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
        {
            "names": ["--rules-file"],
            "metavar": "FILE",
            "help": "Load export rules from a YAML file",
        },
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
        {
            "names": ["--limit"],
            "type": int,
            "metavar": "N",
            "help": f"Process max {s.cyan('N')} files and skip the rest",
        },
        {
            "names": ["--fail-fast"],
            "metavar": "N[%]",
            "help": "Stop processing after reaching a failure threshold",
        },
        *boolean_flag(
            "ignore_conflicts",
            help_on="Enable multiple exports on overlapping storages",
        ),
        {
            "names": ["--storage-config"],
            "dest": "storage_override",
            "metavar": "CFG",
            "help": r"Override default storage config \[inline YAML]",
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
        {
            "names": ["--filter"],
            "action": "append",
            "dest": "filters",
            "metavar": "EXPR",
            "help": "Filter exports using expressions",
        },
        {
            "names": ["--after-id"],
            "metavar": "ID",
            "help": "Page token to show results after",
        },
        {
            "names": ["--limit"],
            "type": int,
            "default": 25,
            "metavar": "INT",
            "help": r"Page limit",
        },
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
        {
            "names": ["-p", "--project"],
            "required": True,
            "metavar": "PRJ",
            "help": "Flywheel project to export files from",
        },
        {
            "names": ["-s", "--storage"],
            "required": True,
            "metavar": "ID",
            "help": "Destination storage to export files to",
        },
        {
            "names": ["--snapshot"],
            "metavar": "SNAPSHOT",
            "help": "Use a specific snapshot instead of creating one",
        },
        {
            "names": ["--label"],
            "metavar": "TXT",
            "help": r"Label to assign to the export  [default: generated]",
        },
        {
            "names": ["--description"],
            "metavar": "TXT",
            "help": r"Description to assign to the export",
        },
        {
            "names": ["-l", "--level"],
            "metavar": "LVL",
            "help": "Flywheel container hierarchy level to export files from",
        },
        {
            "names": ["-i", "--include"],
            "action": "append",
            "dest": "include",
            "metavar": "FILT",
            "help": rf"Include only files matching filter {s.cyan('FILT')}  \[multi allowed]",
        },
        {
            "names": ["-e", "--exclude"],
            "action": "append",
            "dest": "exclude",
            "metavar": "FILT",
            "help": rf"Exclude any files matching filter {s.cyan('FILT')}  \[multi allowed]",
        },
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
        {
            "names": ["--rules-file"],
            "metavar": "FILE",
            "help": "Load export rules from a YAML file",
        },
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
        {
            "names": ["--limit"],
            "type": int,
            "metavar": "N",
            "help": f"Process max {s.cyan('N')} files and skip the rest",
        },
        {
            "names": ["--fail-fast"],
            "metavar": "N[%]",
            "help": "Stop processing after reaching a failure threshold",
        },
        *boolean_flag(
            "ignore_conflicts",
            help_on="Enable multiple exports on overlapping storages",
        ),
        {
            "names": ["--storage-config"],
            "dest": "storage_override",
            "metavar": "CFG",
            "help": r"Override default storage config \[inline YAML]",
        },
        {
            "names": ["--cron"],
            "metavar": "EXPR",
            "help": "Cron expression for the schedule",
        },
        {
            "names": ["--start"],
            "metavar": "DATE",
            "help": "Start date for the schedule",
        },
        {
            "names": ["--end"],
            "metavar": "DATE",
            "help": "End date for the schedule",
        },
        OUTPUT_ARG,
    ],
)

schedule_command.add(
    "get",
    func=cmd_export_get_schedule,
    arguments=[
        {
            "names": ["schedule_id"],
            "metavar": "SCHEDULE",
            "help": "Schedule ID to show the details for",
        },
        OUTPUT_ARG,
    ],
)

schedule_command.add(
    "list",
    func=cmd_export_list_schedules,
    arguments=[
        {
            "names": ["--filter"],
            "action": "append",
            "dest": "filters",
            "metavar": "EXPR",
            "help": "Filter schedules using expressions",
        },
        {
            "names": ["--after-id"],
            "metavar": "ID",
            "help": "Page token to show results after",
        },
        {
            "names": ["--limit"],
            "type": int,
            "default": 25,
            "metavar": "INT",
            "help": r"Page limit",
        },
        *boolean_flag("all", help_on="Display previous runs of scheduled exports"),
        OUTPUT_ARG,
    ],
)

schedule_command.add(
    "update",
    func=cmd_export_update_schedule,
    arguments=[
        {
            "names": ["schedule_id"],
            "metavar": "SCHEDULE",
            "help": "Schedule ID to update",
        },
        {
            "names": ["--cron"],
            "metavar": "EXPR",
            "help": "Cron expression for the schedule",
        },
        {
            "names": ["--start"],
            "metavar": "DATE",
            "help": "Start date for the schedule",
        },
        {
            "names": ["--end"],
            "metavar": "DATE",
            "help": "End date for the schedule",
        },
        OUTPUT_ARG,
    ],
)

schedule_command.add(
    "cancel",
    func=cmd_export_cancel_schedule,
    arguments=[
        {
            "names": ["schedule_id"],
            "metavar": "SCHEDULE",
            "help": "Schedule ID to cancel",
        },
        OUTPUT_ARG,
    ],
)

export_command.add(schedule_command)
