# ruff: noqa: PLC0415
"""Import data from a storage to FW."""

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
    start_arg,
    storage_arg,
    storage_override_arg,
)

log = logging.getLogger(__name__)
filt_str = rf"files matching filter {s.cyan('FILT')}  \[multi allowed]"


def handle_resume_local(parser, namespace, values, option_string=None):
    """Handle --resume-local to resume a previously interrupted local upload."""
    from .. import utils
    from ..xfer.imports import resume_local_import

    import_id = values
    output = getattr(namespace, "output", utils.OutputFormat.text)
    tree = getattr(namespace, "tree", False)
    resume_local_import(import_id, output, tree)
    parser.exit(0)


def cmd_import_test(args):
    r"""Test import rules on a given file path.

    Example:
    fw-beta import test patient_0/study_172/series_1/000001.DCM \
        --exclude 'path=~.DS_Store' \
        --mapping 'path={subject.label}/{session.label}/{acquisition.label}/*'
    """
    from ..xfer.imports import test

    test(
        path=args.path,
        level=args.level,
        include=args.include or [],
        exclude=args.exclude or [],
        type=args.type,
        mappings=args.mappings or [],
        defaults=args.defaults or [],
        overrides=args.overrides or [],
        rules_file=args.rules_file,
        rules=args.rules or [],
        missing_meta=args.missing_meta,
    )


def cmd_import_run(args):
    r"""Import data from a storage to a project via the connector service.

    Example:
    fw-beta import run \
        --project fw://group/Project \
        --storage d34db33fd34db33fd34db33f \
        --exclude 'path=~.DS_Store' \
        --mapping 'path={subject.label}/{session.label}/{acquisition.label}/*'
    """
    from ..xfer.imports import run

    run(
        project=args.project,
        storage=args.storage,
        label=args.label,
        description=args.description,
        level=args.level,
        include=args.include or [],
        exclude=args.exclude or [],
        type=args.type,
        zip=args.zip,
        zip_single=args.zip_single,
        mappings=args.mappings or [],
        defaults=args.defaults or [],
        overrides=args.overrides or [],
        dicom_instance_name=args.dicom_instance_name,
        dicom_group_by=args.dicom_group_by or [],
        dicom_split_localizer=args.dicom_split_localizer,
        rules_file=args.rules_file,
        rules=args.rules or [],
        conflict_strategy=args.conflict_strategy,
        dry_run=args.dry_run,
        limit=args.limit,
        fail_fast=args.fail_fast,
        missing_meta=args.missing_meta,
        storage_override=args.storage_override,
        uid_scope=args.uid_scope,
        malware_scan=args.malware_scan,
        tree=args.tree,
        wait=args.wait,
        output=args.output,
    )


def cmd_import_get(args):
    """Get import by ID.

    Examples:
    fw-beta import get <IMPORT>
    """
    from ..xfer.imports import get

    get(
        import_id=args.import_id,
        wait=args.wait,
        fail=args.fail,
        tree=args.tree,
        report=args.report,
        conflict_report=args.conflict_report,
        output=args.output,
    )


def cmd_import_list(args):
    """List imports.

    Examples:
    fw-beta imports list --filter status=running
    """
    from ..xfer.imports import list_

    list_(
        filters=args.filters,
        after_id=args.after_id,
        limit=args.limit,
        all_=args.all,
        output=args.output,
    )


def cmd_import_cancel(args):
    """Cancel an import by ID.

    Examples:
    fw-beta import cancel <ID>
    """
    from ..xfer.imports import cancel

    cancel(
        import_id=args.import_id,
        wait=args.wait,
        output=args.output,
    )


def cmd_import_rerun(args):
    """Re-run an import by ID.

    Examples:
    fw-beta import rerun <ID>
    """
    from ..xfer.imports import rerun

    rerun(
        import_id=args.import_id,
        wait=args.wait,
        output=args.output,
    )


def cmd_import_create_schedule(args):
    """Create import schedule."""
    from ..xfer.imports import create_schedule

    create_schedule(
        project=args.project,
        storage=args.storage,
        label=args.label,
        description=args.description,
        level=args.level,
        include=args.include or [],
        exclude=args.exclude or [],
        type=args.type,
        zip=args.zip,
        mappings=args.mappings or [],
        defaults=args.defaults or [],
        overrides=args.overrides or [],
        rules_file=args.rules_file,
        rules=args.rules or [],
        conflict_strategy=args.conflict_strategy,
        dry_run=args.dry_run,
        limit=args.limit,
        fail_fast=args.fail_fast,
        missing_meta=args.missing_meta,
        storage_override=args.storage_override,
        uid_scope=args.uid_scope,
        malware_scan=args.malware_scan,
        cron=args.cron,
        start=args.start,
        end=args.end,
        output=args.output,
    )


def cmd_import_get_schedule(args):
    """Get import schedule."""
    from ..xfer.imports import get_schedule

    get_schedule(
        schedule_id=args.schedule_id,
        output=args.output,
    )


def cmd_import_list_schedules(args):
    """List import schedules."""
    from ..xfer.imports import list_schedules

    list_schedules(
        filters=args.filters,
        after_id=args.after_id,
        limit=args.limit,
        all_=args.all,
        output=args.output,
    )


def cmd_import_update_schedule(args):
    """Update a scheduled import by ID."""
    from ..xfer.imports import update_schedule

    update_schedule(
        schedule_id=args.schedule_id,
        cron=args.cron,
        start=args.start,
        end=args.end,
        output=args.output,
    )


def cmd_import_cancel_schedule(args):
    """Cancel a scheduled import by ID."""
    from ..xfer.imports import cancel_schedule

    cancel_schedule(
        schedule_id=args.schedule_id,
        output=args.output,
    )


import_command = Command(
    name="import",
    aliases=["imports"],
    description="Import data from a storage to FW",
)

import_command.add(
    "test",
    func=cmd_import_test,
    arguments=[
        {
            "names": ["path"],
            "metavar": "PATH",
            "help": "File path to test the import rules on",
        },
        {
            "names": ["-l", "--level"],
            "metavar": "LVL",
            "help": "Flywheel container hierarchy level to import files to",
        },
        {
            "names": ["-i", "--include"],
            "action": "append",
            "dest": "include",
            "metavar": "FILT",
            "help": f"Include only {filt_str}",
        },
        {
            "names": ["-e", "--exclude"],
            "action": "append",
            "dest": "exclude",
            "metavar": "FILT",
            "help": f"Exclude any {filt_str}",
        },
        {
            "names": ["-t", "--type"],
            "metavar": "TYPE",
            "help": "Data type to import matching files as",
        },
        {
            "names": ["-m", "--mapping"],
            "action": "append",
            "dest": "mappings",
            "metavar": "SRC=DST",
            "help": r"Metadata mapping patterns  \[multi allowed]",
        },
        {
            "names": ["--default"],
            "action": "append",
            "dest": "defaults",
            "metavar": "DST=VAL",
            "help": r"Metadata fallback defaults  \[multi allowed]",
        },
        {
            "names": ["--override"],
            "action": "append",
            "dest": "overrides",
            "metavar": "DST=VAL",
            "help": r"Metadata manual overrides  \[multi allowed]",
        },
        rules_file_arg(operation="import rules"),
        {
            "names": ["-r", "--rule"],
            "action": "append",
            "dest": "rules",
            "metavar": "RULE",
            "help": r"Additional import rules  \[inline YAML, multi allowed]",
        },
        {
            "names": ["--missing-meta"],
            "metavar": "MODE",
            "default": "fail",
            "choices": ["fail", "skip"],
            "help": f"Fail or skip items with missing metadata [{s.cyan('fail')}|skip]",
        },
    ],
)

import_command.add(
    "run",
    func=cmd_import_run,
    arguments=[
        project_arg(help_suffix=" to import files to"),
        storage_arg(help_suffix=" to import files from"),
        label_arg(),
        description_arg(),
        level_arg(help_suffix=" to import files to"),
        include_arg(help_suffix=f" {filt_str}".replace("files matching filter ", "")),
        exclude_arg(help_suffix=f" {filt_str}".replace("files matching filter ", "")),
        {
            "names": ["-t", "--type"],
            "metavar": "TYPE",
            "help": "Data type to import matching files as",
        },
        *boolean_flag("zip", help_on="Import multiple grouped files zipped together"),
        *boolean_flag(
            "zip_single",
            help_on="Create zip archive even if only a single file is matched",
            help_off="Don't create zip archive if only a single file is matched",
        ),
        {
            "names": ["-m", "--mapping"],
            "action": "append",
            "dest": "mappings",
            "metavar": "SRC=DST",
            "help": r"Metadata mapping patterns  \[multi allowed]",
        },
        {
            "names": ["--default"],
            "action": "append",
            "dest": "defaults",
            "metavar": "DST=VAL",
            "help": r"Metadata fallback defaults  \[multi allowed]",
        },
        {
            "names": ["--override"],
            "action": "append",
            "dest": "overrides",
            "metavar": "DST=VAL",
            "help": r"Metadata manual overrides  \[multi allowed]",
        },
        {
            "names": ["--dicom-instance-name"],
            "metavar": "TPL",
            "help": "Single DICOM instance file name to use",
        },
        {
            "names": ["--dicom-group-by"],
            "action": "append",
            "dest": "dicom_group_by",
            "metavar": "TAG",
            "help": r"DICOM tags to group by  \[multi allowed]",
        },
        *boolean_flag(
            "dicom_split_localizer",
            help_on="Split embedded localizer DICOM images into separate archive",
            help_off="Don't split embedded localizer DICOM images",
        ),
        {
            "names": ["--rules-file"],
            "metavar": "FILE",
            "help": "Load import rules from a YAML file",
        },
        {
            "names": ["-r", "--rule"],
            "action": "append",
            "dest": "rules",
            "metavar": "RULE",
            "help": r"Additional import rules  \[inline YAML, multi allowed]",
        },
        {
            "names": ["--conflict-strategy"],
            "metavar": "S",
            "choices": ["skip", "update", "review", "force_update"],
            "help": f"Conflict strategy  [{s.cyan('skip')}|update|review]",
        },
        *boolean_flag(
            "dry_run", help_on="Process files without actually transferring them"
        ),
        limit_arg(help_text="Stop processing after reaching a given file limit"),
        fail_fast_arg(),
        {
            "names": ["--missing-meta"],
            "metavar": "MODE",
            "default": "fail",
            "choices": ["fail", "skip"],
            "help": f"Fail or skip items with missing metadata [{s.cyan('fail')}|skip]",
        },
        storage_override_arg(),
        {
            "names": ["--uid-scope"],
            "metavar": "SCOPE",
            "choices": ["site", "group", "project", "none"],
            "help": r"Scope of UID uniqueness \[site|group|project|none]",
        },
        *boolean_flag("malware_scan", help_on="Scan files for malware when importing"),
        *boolean_flag("tree", help_on="Display last import items in a hierarchy"),
        {
            "names": ["--resume-local"],
            "action": eager_action(handle_resume_local),
            "metavar": "IMPORT",
            "help": "Resume a previously interrupted local upload",
        },
        *boolean_flag(
            "wait",
            default=True,
            help_on="Wait for the import to finish before exit",
            help_off="Don't wait for the import to finish before exit",
        ),
        OUTPUT_ARG,
    ],
)

import_command.add(
    "get",
    func=cmd_import_get,
    arguments=[
        {
            "names": ["import_id"],
            "metavar": "IMPORT",
            "help": "Import ID to show the details for",
        },
        *boolean_flag("wait", help_on="Wait for the import to finish before exit"),
        *boolean_flag("fail", help_on="Exit with status code 1 if the import failed"),
        *boolean_flag("tree", help_on="Display last import items in a hierarchy"),
        {
            "names": ["--report"],
            "metavar": "FMT",
            "choices": ["jsonl", "csv"],
            "help": r"Print import report in the given format \[jsonl|csv]",
        },
        {
            "names": ["--conflict-report"],
            "metavar": "FMT",
            "choices": ["jsonl", "csv"],
            "help": r"Print import conflict report in the given format \[jsonl|csv]",
        },
        OUTPUT_ARG,
    ],
)

import_command.add(
    "list",
    func=cmd_import_list,
    arguments=[
        filter_arg(),
        after_id_arg(),
        page_limit_arg(),
        *boolean_flag("all", help_on="Display previous runs of scheduled imports"),
        OUTPUT_ARG,
    ],
)

import_command.add(
    "cancel",
    func=cmd_import_cancel,
    arguments=[
        {
            "names": ["import_id"],
            "metavar": "IMPORT",
            "help": "Import ID to cancel",
        },
        *boolean_flag(
            "wait",
            default=True,
            help_on="Wait for the import to finish before exit",
            help_off="Don't wait for the import to finish before exit",
        ),
        OUTPUT_ARG,
    ],
)

import_command.add(
    "rerun",
    func=cmd_import_rerun,
    arguments=[
        {
            "names": ["import_id"],
            "metavar": "IMPORT",
            "help": "Import ID to re-run",
        },
        *boolean_flag(
            "wait",
            default=True,
            help_on="Wait for the import to finish before exit",
            help_off="Don't wait for the import to finish before exit",
        ),
        OUTPUT_ARG,
    ],
)

schedule_command = Command(
    name="schedule",
    aliases=["schedules"],
    description="Schedule imports to run later or repeatedly",
)

schedule_command.add(
    "create",
    func=cmd_import_create_schedule,
    arguments=[
        project_arg(help_suffix=" to import files to"),
        storage_arg(help_suffix=" to import files from"),
        label_arg(),
        description_arg(),
        level_arg(help_suffix=" to import files to"),
        include_arg(help_suffix=f" {filt_str}".replace("files matching filter ", "")),
        exclude_arg(help_suffix=f" {filt_str}".replace("files matching filter ", "")),
        {
            "names": ["-t", "--type"],
            "metavar": "TYPE",
            "help": "Data type to import matching files as",
        },
        *boolean_flag("zip", help_on="Import multiple grouped files zipped together"),
        {
            "names": ["-m", "--mapping"],
            "action": "append",
            "dest": "mappings",
            "metavar": "SRC=DST",
            "help": r"Metadata mapping patterns  \[multi allowed]",
        },
        {
            "names": ["--default"],
            "action": "append",
            "dest": "defaults",
            "metavar": "DST=VAL",
            "help": r"Metadata fallback defaults  \[multi allowed]",
        },
        {
            "names": ["--override"],
            "action": "append",
            "dest": "overrides",
            "metavar": "DST=VAL",
            "help": r"Metadata manual overrides  \[multi allowed]",
        },
        {
            "names": ["--rules-file"],
            "metavar": "FILE",
            "help": "Load import rules from a YAML file",
        },
        {
            "names": ["-r", "--rule"],
            "action": "append",
            "dest": "rules",
            "metavar": "RULE",
            "help": r"Additional import rules  \[inline YAML, multi allowed]",
        },
        {
            "names": ["--conflict-strategy"],
            "metavar": "S",
            "choices": ["skip", "update", "review"],
            "help": f"Conflict strategy  [{s.cyan('skip')}|update|review]",
        },
        *boolean_flag(
            "dry_run", help_on="Process files without actually transferring them"
        ),
        limit_arg(help_text="Stop processing after reaching a given file limit"),
        fail_fast_arg(),
        {
            "names": ["--missing-meta"],
            "metavar": "MODE",
            "default": "fail",
            "choices": ["fail", "skip"],
            "help": f"Fail or skip items with missing metadata [{s.cyan('fail')}|skip]",
        },
        storage_override_arg(),
        {
            "names": ["--uid-scope"],
            "metavar": "SCOPE",
            "choices": ["site", "group", "project", "none"],
            "help": r"Scope of UID uniqueness \[site|group|project|none]",
        },
        *boolean_flag("malware_scan", help_on="Scan files for malware when importing"),
        cron_arg(),
        start_arg(),
        end_arg(),
        OUTPUT_ARG,
    ],
)

schedule_command.add(
    "get",
    func=cmd_import_get_schedule,
    arguments=[
        schedule_id_arg(" to show the details for"),
        OUTPUT_ARG,
    ],
)

schedule_command.add(
    "list",
    func=cmd_import_list_schedules,
    arguments=[
        filter_arg(),
        after_id_arg(),
        page_limit_arg(),
        *boolean_flag("all", help_on="Display previous runs of scheduled imports"),
        OUTPUT_ARG,
    ],
)

schedule_command.add(
    "update",
    func=cmd_import_update_schedule,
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
    func=cmd_import_cancel_schedule,
    arguments=[
        schedule_id_arg(" to cancel"),
        OUTPUT_ARG,
    ],
)

import_command.add(schedule_command)
