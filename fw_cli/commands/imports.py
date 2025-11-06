# ruff: noqa: PLC0415
"""Import data from a storage to FW."""

import argparse
import logging

from .. import styles as s
from ..parser import OUTPUT_ARG, Command, bool_flag, eager_action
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


def handle_resume_local(namespace, import_id):
    """Handle --resume-local to resume a previously interrupted local upload."""
    from .. import utils
    from ..xfer.imports import resume_local_import

    output = getattr(namespace, "output", utils.OutputFormat.text)
    tree = getattr(namespace, "tree", False)
    resume_local_import(import_id, output, tree)


def cmd_import_test(args):
    r"""Test import rules on a given file path.

    Examples:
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


def cmd_import_deid(args):
    r"""Test de-identification on the given file.

    Examples:
    fw-beta import deid series/000001.DCM \
        --project fw://group/Project
    """
    from ..xfer.imports import deid

    deid(
        src=args.src,
        project=args.project,
        deid_profile_path=args.deid_profile,
        dst=args.dst,
    )


def cmd_import_run(args):
    r"""Import data from a storage to a project via the connector service.

    Examples:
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


TYPE_ARG = {
    "names": ["-t", "--type"],
    "metavar": "TYPE",
    "help": "Data type to import matching files as",
}

ZIP_ARG = bool_flag("zip", help="Import multiple grouped files zipped together")

ZIP_SINGLE_ARG = bool_flag(
    "zip-single",
    help="Create zip archive even if only a single file is matched",
)

MAPPING_ARG = {
    "names": ["-m", "--mapping"],
    "action": "append",
    "dest": "mappings",
    "metavar": "SRC=DST",
    "help": r"Metadata mapping patterns  \[multi allowed]",
}

DEFAULT_ARG = {
    "names": ["--default"],
    "action": "append",
    "dest": "defaults",
    "metavar": "DST=VAL",
    "help": r"Metadata fallback defaults  \[multi allowed]",
}

OVERRIDE_ARG = {
    "names": ["--override"],
    "action": "append",
    "dest": "overrides",
    "metavar": "DST=VAL",
    "help": r"Metadata manual overrides  \[multi allowed]",
}

RULE_ARG = {
    "names": ["-r", "--rule"],
    "action": "append",
    "dest": "rules",
    "metavar": "RULE",
    "help": r"Additional import rules  \[inline YAML, multi allowed]",
}

LIMIT_ARG = limit_arg(help_text="Stop processing after reaching a given file limit")

CONFLICT_STRATEGY_ARG = {
    "names": ["--conflict-strategy"],
    "metavar": "S",
    "choices": ["skip", "update", "review", "force_update"],
    "help": f"Conflict strategy  [{s.cyan('skip')}|update|review]",
}

MISSING_META_ARG = {
    "names": ["--missing-meta"],
    "metavar": "MODE",
    "default": "fail",
    "choices": ["fail", "skip"],
    "help": f"Fail or skip items with missing metadata [{s.cyan('fail')}|skip]",
}

UID_SCOPE_ARG = {
    "names": ["--uid-scope"],
    "metavar": "SCOPE",
    "choices": ["site", "group", "project", "none"],
    "help": r"Scope of UID uniqueness \[site|group|project|none]",
}

DICOM_NAME_ARG = {
    "names": ["--dicom-instance-name"],
    "metavar": "TPL",
    "help": "Single DICOM instance file name to use",
}

DICOM_GROUP_BY_ARG = {
    "names": ["--dicom-group-by"],
    "action": "append",
    "dest": "dicom_group_by",
    "metavar": "TAG",
    "help": r"DICOM tags to group by  \[multi allowed]",
}

MALWARE_SCAN_ARG = bool_flag("malware-scan", help=argparse.SUPPRESS)

DRY_RUN_ARG = bool_flag(
    "dry-run", help="Process files without actually transferring them"
)


def import_id(help_suffix: str = "") -> dict:
    """Import ID argument definition."""
    return {
        "names": ["import_id"],
        "metavar": "IMPORT",
        "help": f"Import ID{help_suffix}",
    }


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
        level_arg(help_suffix=" to import files to"),
        include_arg(),
        exclude_arg(),
        TYPE_ARG,
        MAPPING_ARG,
        DEFAULT_ARG,
        OVERRIDE_ARG,
        rules_file_arg(operation="import rules"),
        RULE_ARG,
        MISSING_META_ARG,
    ],
)

import_command.add(
    "deid",
    func=cmd_import_deid,
    arguments=[
        {
            "names": ["src"],
            "metavar": "SRC",
            "help": "File path to do de-identification on",
        },
        project_arg(required=False, help_suffix=" to use deid profile from"),
        {
            "names": ["--deid-profile"],
            "dest": "deid_profile",
            "metavar": "PATH",
            "help": "Local deid profile to use",
        },
        {
            "names": ["--dst"],
            "dest": "dst",
            "metavar": "DIR",
            "help": "Destination dir to save the de-identified data to",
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
        include_arg(),
        exclude_arg(),
        TYPE_ARG,
        ZIP_ARG,
        ZIP_SINGLE_ARG,
        MAPPING_ARG,
        DEFAULT_ARG,
        OVERRIDE_ARG,
        DICOM_NAME_ARG,
        DICOM_GROUP_BY_ARG,
        bool_flag(
            "dicom-split-localizer",
            help="Split embedded localizer DICOM images into separate archive",
        ),
        rules_file_arg(operation="import rules"),
        RULE_ARG,
        CONFLICT_STRATEGY_ARG,
        DRY_RUN_ARG,
        LIMIT_ARG,
        fail_fast_arg(),
        MISSING_META_ARG,
        storage_override_arg(),
        UID_SCOPE_ARG,
        MALWARE_SCAN_ARG,
        bool_flag(
            "tree", default=False, help="Display last import items in a hierarchy"
        ),
        {
            "names": ["--resume-local"],
            "action": eager_action(handle_resume_local),
            "metavar": "IMPORT",
            "help": "Resume a previously interrupted local upload",
        },
        bool_flag(
            "wait",
            default=True,
            help="Wait for the import to finish before exit",
        ),
        OUTPUT_ARG,
    ],
)

import_command.add(
    "get",
    func=cmd_import_get,
    arguments=[
        import_id(" to show details for"),
        bool_flag("wait", help="Wait for the import to finish before exit"),
        bool_flag("fail", help="Exit with status code 1 if the import failed"),
        bool_flag(
            "tree", default=False, help="Display last import items in a hierarchy"
        ),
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
        bool_flag("all", help="Display previous runs of scheduled imports"),
        OUTPUT_ARG,
    ],
)

import_command.add(
    "cancel",
    func=cmd_import_cancel,
    arguments=[
        import_id(" to cancel"),
        bool_flag(
            "wait",
            default=True,
            help="Wait for the import to finish before exit",
        ),
        OUTPUT_ARG,
    ],
)

import_command.add(
    "rerun",
    func=cmd_import_rerun,
    arguments=[
        import_id(" to rerun"),
        bool_flag(
            "wait",
            default=True,
            help="Wait for the import to finish before exit",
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
        include_arg(),
        exclude_arg(),
        TYPE_ARG,
        ZIP_ARG,
        ZIP_SINGLE_ARG,
        MAPPING_ARG,
        DEFAULT_ARG,
        OVERRIDE_ARG,
        DICOM_NAME_ARG,
        DICOM_GROUP_BY_ARG,
        rules_file_arg(operation="import rules"),
        RULE_ARG,
        CONFLICT_STRATEGY_ARG,
        DRY_RUN_ARG,
        LIMIT_ARG,
        fail_fast_arg(),
        MISSING_META_ARG,
        storage_override_arg(),
        UID_SCOPE_ARG,
        MALWARE_SCAN_ARG,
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
        bool_flag("all", help="Display previous runs of scheduled imports"),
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
