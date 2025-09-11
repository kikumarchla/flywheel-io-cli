"""Import data from a storage to FW."""

import asyncio
import enum
import gzip
import json
import logging
import math
import re
import time
import typing as t
from collections import defaultdict, deque
from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import partial
from itertools import islice
from pathlib import Path
from threading import Thread

import aiofiles
import yaml
from fw_client import ClientError, Conflict, NotFound
from fw_file.dicom import DICOM
from fw_meta.imports import ImportLevel, ImportRule
from fw_storage import create_storage_client
from fw_storage.config import ConfigOverride as StorageConfigOverride
from fw_utils import AttrDict, get_datetime, hrsize, hrtime
from fw_utils import quantify as q
from pydantic import BaseModel, Field
from rich import print as rprint
from rich.console import Console, Group
from rich.live import Live
from rich.markup import escape
from rich.spinner import Spinner
from rich.table import Column, Table
from rich.text import Text
from rich.tree import Tree
from typer import Argument, BadParameter, Context, Exit, Option

from ... import state
from ... import styles as s
from ...exceptions import Error
from ...state import get_state
from .. import utils
from . import schedules, storages
from .utils import (
    ReportFormat,
    StorageOverride,
    format_exc,
    get_default_label,
    get_status,
    has_failed,
    is_final,
    validate_filters,
)

log = logging.getLogger(__name__)
filt_str = rf"files matching filter {s.cyan('FILT')}  \[multi allowed]"

DONE = object()
TEN_MB = 10 << 20

# TODO keep in sync w/ xfer backend - consider exposing over the api
ImportRuleAuto = partial(ImportRule, exclude=["name=~^.*"])
DCM_FILENAME = r"(\d+|\uid|*.(dcm|dicom|ima))"
DEFAULT_RULES = [
    # DICOM: labels from path - in sync w/ generic files
    # condition: dcm filename regex and depth 4 (acq)
    ImportRuleAuto(
        level=ImportLevel.acquisition,
        include=[f"path=~^*/*/*/{DCM_FILENAME}$"],
        mappings=["path={sub}/{ses}/{acq}/*"],
        type="dicom",
    ),
    # DICOM: labels from path - export with unzip
    # condition: dcm filename regex and depth 5 (acq/zip name)
    ImportRuleAuto(
        level=ImportLevel.acquisition,
        include=[f"path=~^*/*/*/*/{DCM_FILENAME}$"],
        mappings=["path={sub}/{ses}/{acq}/{file}/*"],
        type="dicom",
    ),
    # DICOM: labels from header
    # condition: dcm filename regex at any depth
    ImportRuleAuto(
        level=ImportLevel.acquisition,
        include=[f"path=~(^|*/){DCM_FILENAME}$"],
        type="dicom",
    ),
    # TODO extend inference to common DICOM words in path
    # type (dicom,dcm), modalities (mr,ct,...), mr stuff (dti,dwi,localizer,...)
    # Generic files: zipping - e.g. exported with unzip
    ImportRuleAuto(
        level=ImportLevel.acquisition,
        include=["depth=5"],
        mappings=["path={sub}/{ses}/{acq}/{file}/*"],
        zip=True,
    ),
    # Generic files: from path
    ImportRuleAuto(level=ImportLevel.acquisition, include=["depth=4"]),
    ImportRuleAuto(level=ImportLevel.session, include=["depth=3"]),
    ImportRuleAuto(level=ImportLevel.subject, include=["depth=2"]),
    ImportRuleAuto(level=ImportLevel.project, include=["depth=1"]),
    # TODO attempt to import as DICOM, BUT don't use force=true...
    # TODO type "maybe DICOM" / "only valid DICOM"
    # DICOM: labels from header - catch-all
    # condition: none (ie. when neither filename or depth matches)
    # ImportRuleAuto(
    #     level=ImportLevel.acquisition,
    #     type="dicom",
    # ),
]


class ConflictStrategy(enum.StrEnum):
    """Action to perform on conflict."""

    skip = "skip"
    update = "update"
    force_update = "force_update"  # not advertized
    review = "review"


class MissingMeta(enum.StrEnum):
    """Action to perform on missing metadata."""

    fail = "fail"
    skip = "skip"


class UIDScope(enum.StrEnum):
    """UID scope."""

    site = enum.auto()
    group = enum.auto()
    project = enum.auto()
    none = enum.auto()


def limit_callback(ctx: Context, value: t.Optional[int]) -> t.Optional[int]:
    """Validate limit."""
    if ctx.resilient_parsing:  # pragma: no cover
        return value
    if value is not None and value <= 0:
        raise BadParameter("Positive integer expected")
    return value


def fail_fast_callback(ctx: Context, value: t.Optional[str]) -> t.Optional[str]:
    """Validate fail-fast."""
    if ctx.resilient_parsing:  # pragma: no cover
        return value
    if value is not None and not re.match(r"^(0|[1-9][0-9]*)%?$", value):
        raise BadParameter("Invalid number/percent")
    return value


def resume_local_import(ctx: Context, value: t.Optional[str]) -> t.Optional[str]:
    """Resume a previously interrupted local upload."""
    if ctx.resilient_parsing or not value:  # pragma: no cover
        return value

    imp = get_import(value, join=["storage", "blob_session"])
    err_prefix = "Cannot use --resume-local: import"
    if is_final(imp):
        raise Error(f"{err_prefix} already terminated ({get_status(imp)})")
    if not (blob_session := imp.get("blob_session")):
        raise Error(f"{err_prefix} storage is not local ({imp.storage.url})")
    if not (local_path := blob_session.get("local_path")):
        raise Error(f"{err_prefix} storage is not local ({imp.storage.url})")
    if blob_session.origin.id != get_state().profile.id:
        raise Error(f"{err_prefix} belongs to a different user")
    src_dir = Path(local_path).expanduser().resolve()
    if not src_dir.is_dir():
        raise Error(f"{err_prefix} local path is not a directory ({src_dir})")
    uploader = LocalFileUploader(imp, blob_session, src_dir)
    uploader.start()

    try:
        get_(
            imp["_id"],
            tree=ctx.params.get("tree", False),
            wait=True,
            fail=True,
            output=ctx.params.get("output", utils.OutputFormat.text),
            local_uploader=uploader,
        )
    finally:
        if uploader:
            uploader.stop()
            uploader.join()
    raise Exit()


project_opt: str = Option(
    ...,
    "-p",
    "--project",
    metavar="PRJ",
    help="Flywheel project to import files to",
)
storage_opt: str = Option(
    ...,
    "-s",
    "--storage",
    metavar="ID",
    help="Storage to import files from",
)
label_opt: t.Optional[str] = Option(
    None,
    "--label",
    metavar="TXT",
    help=r"Label to assign to the import  [default: generated]",
)
description_opt: t.Optional[str] = Option(
    None,
    "--description",
    metavar="TXT",
    help=r"Description to assign to the import",
)
level_opt: t.Optional[ImportLevel] = Option(
    None,
    "-l",
    "--level",
    metavar="LVL",
    help="Flywheel container hierarchy level to import files to",
)
include_opt: t.List[str] = Option(
    [],
    "-i",
    "--include",
    metavar="FILT",
    show_default=False,
    help=f"Include only {filt_str}",
)
exclude_opt: t.List[str] = Option(
    [],
    "-e",
    "--exclude",
    metavar="FILT",
    show_default=False,
    help=f"Exclude any {filt_str}",
)
type_opt: t.Optional[str] = Option(
    None,
    "-t",
    "--type",
    metavar="TYPE",
    help="Data type to import matching files as",
)
zip_opt: t.Optional[bool] = Option(
    None,
    "--zip",
    help="Import multiple grouped files zipped together",
)
zip_single_opt: bool | None = Option(
    None,
    "--zip-single/--no-zip-single",
    help="Create zip archive even if only a single file is matched",
)
mappings_opt: t.List[str] = Option(
    [],
    "-m",
    "--mapping",
    metavar="SRC=DST",
    help=r"Metadata mapping patterns  \[multi allowed]",
)
defaults_opt: t.List[str] = Option(
    None,
    "--default",
    metavar="DST=VAL",
    help=r"Metadata fallback defaults  \[multi allowed]",
)
overrides_opt: t.List[str] = Option(
    None,
    "--override",
    metavar="DST=VAL",
    help=r"Metadata manual overrides  \[multi allowed]",
)
dicom_instance_name_opt: str | None = Option(
    None,
    "--dicom-instance-name",
    metavar="TPL",
    help="Single DICOM instance file name to use",
)
dicom_group_by_opt: list[str] = Option(
    [],
    "--dicom-group-by",
    metavar="TAG",
    help=r"DICOM tags to group by  \[multi allowed]",
)
dicom_split_localizer_opt: bool | None = Option(
    None,
    "--dicom-split-localizer/--no-dicom-split-localizer",
    help="Split embedded localizer DICOM images into separate archive",
)
rules_file_opt: t.Optional[str] = Option(
    None,
    "--rules-file",
    metavar="FILE",
    show_default=False,
    help="Load import rules from a YAML file",
)
rules_opt: t.List[str] = Option(
    [],
    "-r",
    "--rule",
    metavar="RULE",
    show_default=False,
    help=r"Additional import rules  \[inline YAML, multi allowed]",
    hidden=True,
)
conflict_strategy_opt: t.Optional[ConflictStrategy] = Option(
    None,
    "--conflict-strategy",
    metavar="S",
    show_default=False,
    help=f"Conflict strategy  [{s.cyan('skip')}|update|review]",
)
dry_run_opt: bool = Option(
    False,
    "--dry-run",
    show_default=False,
    help="Process files without actually transferring them",
)
limit_opt: t.Optional[int] = Option(
    None,
    "--limit",
    metavar="N",
    callback=limit_callback,
    help="Stop processing after reaching a given file limit",
)
fail_fast_opt: t.Optional[str] = Option(
    None,
    "--fail-fast",
    metavar="N[%]",
    callback=fail_fast_callback,
    help="Stop processing after reaching a failure threshold",
)
missing_meta_opt: MissingMeta = Option(
    MissingMeta.fail,
    "--missing-meta",
    metavar="MODE",
    show_default=False,
    help=f"Fail or skip items with missing metadata [{s.cyan('fail')}|skip]",
)
storage_override_opt: t.Optional[str] = Option(
    None,
    "--storage-config",  # TODO consider renaming upstream
    metavar="CFG",
    help=r"Override default storage config \[inline YAML]",
)
uid_scope_opt: UIDScope | None = Option(
    None,
    "--uid-scope",
    metavar="SCOPE",
    help=r"Scope of UID uniqueness \[site|group|project|none]",
)
malware_scan_opt: bool | None = Option(
    None,
    "--scan/--no-scan",
    hidden=True,
    help="Scan files for malware when importing",
)
tree_opt = Option(
    False,
    "--tree",
    help="Display last import items in a hierarchy",
    is_eager=True,
)
wait_opt = Option(
    None,
    "--wait/--no-wait",
    help="Wait for the import to finish before exit",
)
resume_local_opt = Option(
    None,
    "--resume-local",
    metavar="IMPORT",
    help="Resume a previously interrupted local upload",
    callback=resume_local_import,
    is_eager=True,
)


def test(  # noqa: PLR0912, PLR0913, PLR0915
    path: str = Argument(
        ...,
        metavar="PATH",
        help="File path to test the import rules on",
    ),
    level: t.Optional[ImportLevel] = level_opt,
    include: t.List[str] = include_opt,
    exclude: t.List[str] = exclude_opt,
    type: t.Optional[str] = type_opt,
    mappings: t.List[str] = mappings_opt,
    defaults: t.List[str] = defaults_opt,
    overrides: t.List[str] = overrides_opt,
    rules_file: t.Optional[str] = rules_file_opt,
    rules: t.List[str] = rules_opt,
    missing_meta: MissingMeta = missing_meta_opt,
) -> None:
    r"""Test import rules on a given file path.

    Example:
    fw-beta import test patient_0/study_172/series_1/000001.DCM \
        --exclude 'path=~.DS_Store' \
        --mapping 'path={subject.label}/{session.label}/{acquisition.label}/*'
    """
    if not Path(path).is_file():
        raise Error(f"No such file: {path}")
    rprint(f"Testing import for path:\n  {path}")
    rule_0 = dict(
        level=level,
        include=include,
        exclude=exclude,
        type=type,
        mappings=mappings,
        defaults=defaults,
        overrides=overrides,
    )
    rule_0 = {k: v for k, v in rule_0.items() if v not in (None, [])}
    rules = [utils.load_model(ImportRule, rule) for rule in rules or []]
    if rules_file:
        with open(rules_file) as file:
            rules = [ImportRule(**rule) for rule in yaml.safe_load(file)]
    if rules_file and rule_0:  # pragma: no cover
        opts = ["--" + key.rstrip("s") for key in sorted(rule_0)]
        raise Error(f"Cannot use --rules-file with {', '.join(opts)}")
    if rule_0:  # pragma: no cover
        rules.insert(0, ImportRule(**rule_0))
    if rules:
        rprint("Using custom import rules:")
    else:
        rprint("Using default import rules:")
        rules = DEFAULT_RULES
    for rule in rules:
        print_rule(rule)
    storage = create_storage_client("fs://")
    stat = storage.stat(path)
    if rule := next((r for r in rules if r.match(stat)), None):
        rprint("Using the first matching rule:")
        print_rule(rule)
    else:
        rprint("No matching rules found - file status would be skipped")
        return
    if rule.type == "dicom":
        try:
            meta = rule.extract(stat, DICOM(path))  # TODO storage
            filename = meta["acquisition.label"]
            if filename.endswith(".zip"):
                filename = filename[:-4]  # pragma: no cover
            if rule.type and not filename.endswith(f".{rule.type}"):
                filename += f".{rule.type}"
                meta["file.name"] = f"{filename}.zip"
        except Exception:  # pragma: no cover
            rprint("Error loading DICOM - file status would be failed")
            return
    else:
        meta = rule.extract(stat)
        meta["file.name"] = Path(path).name
    rprint("Extracted file upload metadata:")
    rprint(yaml.safe_dump(meta.dict, sort_keys=False))
    levels = ["project", "subject", "session", "acquisition"]
    reqs = [f"{lvl}.label" for lvl in levels[: levels.index(rule.level)]]
    missing = [f for f in [*reqs, "file.name"][1:] if f not in meta]
    if missing:  # pragma: no cover
        status = "failed" if missing_meta == "fail" else "skipped"
        msg = f"file status would be {status}"
        rprint(f"Missing meta fields {','.join(missing)} - {msg}")
        return
    rprint("File status would be success")


def print_rule(rule: ImportRule) -> None:
    """Print import rule formatted to stdout."""
    rprint(f"- level: {rule.level}")
    if rule.include:
        inc = ", ".join(f"'{i}'" for i in rule.include)
        rprint(f"  include: [{inc}]")
    if rule.exclude:
        exc = ", ".join(f"'{e}'" for e in rule.exclude)
        rprint(f"  exclude: [{exc}]")
    if rule.type:
        rprint(f"  type: {rule.type}")
    if rule.mappings:
        rprint("  mappings:")
        for src, dst in rule.mappings:
            rprint(f"    - {src}={dst}")
    if rule.defaults:  # pragma: no cover
        rprint("  defaults:")
        for dst, val in rule.defaults.items():
            rprint(f"    {dst}: {val}")
    if rule.overrides:  # pragma: no cover
        rprint("  overrides:")
        for dst, val in rule.overrides.items():
            rprint(f"    {dst}: {val}")


def run(  # noqa: PLR0913
    project: str = project_opt,
    storage: str = storage_opt,
    label: str | None = label_opt,
    description: str | None = description_opt,
    level: ImportLevel | None = level_opt,
    include: list[str] = include_opt,
    exclude: list[str] = exclude_opt,
    type: str | None = type_opt,
    zip: bool | None = zip_opt,
    zip_single: bool | None = zip_single_opt,
    mappings: list[str] = mappings_opt,
    defaults: list[str] = defaults_opt,
    overrides: list[str] = overrides_opt,
    dicom_instance_name: str | None = dicom_instance_name_opt,
    dicom_group_by: list[str] = dicom_group_by_opt,
    dicom_split_localizer: bool | None = dicom_split_localizer_opt,
    rules_file: str | None = rules_file_opt,
    rules: list[str] = rules_opt,
    conflict_strategy: ConflictStrategy | None = conflict_strategy_opt,
    dry_run: bool = dry_run_opt,
    limit: int | None = limit_opt,
    fail_fast: str | None = fail_fast_opt,
    missing_meta: MissingMeta = missing_meta_opt,
    storage_override: str | None = storage_override_opt,
    uid_scope: UIDScope | None = uid_scope_opt,
    malware_scan: bool | None = malware_scan_opt,
    resume_local: str | None = resume_local_opt,
    tree: bool = tree_opt,
    wait: bool = wait_opt,
    output: utils.OutputFormat = utils.output_arg,
) -> None:
    r"""Import data from a storage to a project via the connector service.

    Example:
    fw-beta import run \
        --project fw://group/Project \
        --storage d34db33fd34db33fd34db33f \
        --exclude 'path=~.DS_Store' \
        --mapping 'path={subject.label}/{session.label}/{acquisition.label}/*'
    """
    blob_session = src_dir = None
    if Path(storage).is_dir():
        src_dir = Path(storage).expanduser().resolve()
        wait = True
        project_id = utils.lookup_project_id(project)
        payload = {"project_id": project_id, "local_path": str(src_dir)}
        blob_session = get_state().fw.post("/xfer/blob-sessions", json=payload)

    wait = True if wait is None else wait  # default wait on run
    payload = get_import_payload(
        project=project if not blob_session else None,
        storage=storage if not blob_session else None,
        blob_session=blob_session._id if blob_session else None,
        label=label,
        description=description,
        level=level,
        include=include,
        exclude=exclude,
        type=type,
        zip=zip,
        zip_single=zip_single,
        mappings=mappings,
        defaults=defaults,
        overrides=overrides,
        dicom_instance_name=dicom_instance_name,
        dicom_group_by=dicom_group_by,
        dicom_split_localizer=dicom_split_localizer,
        rules_file=rules_file,
        rules=rules,
        conflict_strategy=conflict_strategy,
        dry_run=dry_run,
        limit=limit,
        fail_fast=fail_fast,
        missing_meta=missing_meta,
        storage_override=storage_override,
        uid_scope=uid_scope,
        malware_scan=malware_scan,
    )
    try:
        imp = get_state().fw.post("/xfer/imports", json=payload)
    except ClientError as exc:
        payload = rules_backward_compat(exc, payload)
        imp = get_state().fw.post("/xfer/imports", json=payload)
    if not wait:
        utils.print_op_started(output, "Import", imp)
        return

    uploader = None
    if blob_session:
        wait = True
        uploader = LocalFileUploader(imp, blob_session, src_dir)
        uploader.start()

    try:
        get_(
            imp["_id"],
            tree=tree,
            wait=wait,
            fail=True,
            output=output,
            local_uploader=uploader,
        )
    finally:
        if uploader:
            uploader.stop()
            uploader.join()


def get(  # noqa PLR0913
    import_id: str = Argument(
        ...,
        metavar="IMPORT",
        help="Import ID to show the details for",
    ),
    wait: bool = wait_opt,
    fail: bool = Option(
        False,
        "--fail",
        help="Exit with status code 1 if the import failed",
    ),
    tree: bool = tree_opt,
    report: t.Optional[ReportFormat] = Option(
        None,
        "--report",
        metavar="FMT",
        help=r"Print import report in the given format \[jsonl|csv]",
    ),
    conflict_report: t.Optional[ReportFormat] = Option(
        None,
        "--conflict-report",
        metavar="FMT",
        help=r"Print import conflict report in the given format \[jsonl|csv]",
    ),
    output: utils.OutputFormat = utils.output_arg,
) -> None:
    """Get import by ID.

    Examples:
    fw-beta import get <IMPORT>
    """
    fw = get_state().fw
    imp = get_import(import_id)
    report = utils.resolve_typer_option_default(report)
    conflict_report = utils.resolve_typer_option_default(conflict_report)
    if (report or conflict_report) and not is_final(imp):
        rprint("Reports are only available after completion")
        return
    if report:
        params = {"format": report.value}
        url = fw.get(f"/xfer/imports/{import_id}/report", params=params).url
        with fw.stream("GET", url) as resp, gzip.open(resp.raw, "rt") as rf:
            for line in rf:
                print(line, end="")
        return
    if conflict_report:
        params = {"format": conflict_report.value, "source": import_id}
        url = fw.get("/xfer/conflicts/report", params=params).url
        with fw.stream("GET", url) as resp:
            for line in resp.iter_lines():
                print(line)
        return
    get_(import_id, wait, fail, tree, output)


def get_(  # noqa: PLR0913
    import_id,
    wait: bool = False,
    fail: bool = False,
    tree: bool = False,
    output: utils.OutputFormat = utils.OutputFormat.text,
    local_uploader=None,
):
    """Low level get import by ID function shared between multiple commands."""
    wait = False if wait is None else wait  # default no-wait on get
    show = partial(
        show_import_progress,
        import_id,
        tree=tree,
        wait=wait,
        local_uploader=local_uploader,
    )
    if output == utils.OutputFormat.text:
        show()
        return
    imp = get_import(import_id, join=["project", "storage"])
    if wait and not is_final(imp):  # pragma: no cover
        stderr_console = Console(stderr=True)
        show(console=stderr_console)
    if output == utils.OutputFormat.yaml:
        utils.autopager(utils.format_yaml(imp))
    else:
        utils.autopager(utils.format_json(imp))
    raise Exit(code=1 if fail and imp.status2 == "failed" else 0)


def list_(
    filters: t.Optional[t.List[str]] = Option(
        None,
        "--filter",
        metavar="EXPR",
        help="Filter imports using expressions",
    ),
    after_id: t.Optional[str] = Option(
        None,
        metavar="ID",
        help="Page token to show results after",
    ),
    limit: int = Option(
        25,
        metavar="INT",
        help=r"Page limit",
    ),
    all_: bool = Option(
        False,
        "--all",
        show_default=False,
        help="Display previous runs of scheduled imports",
    ),
    output: utils.OutputFormat = utils.output_arg,
) -> None:
    """List imports.

    Examples:
    fw-beta imports list --filter status=running
    """
    # TODO how to display after_id in text mode
    params: dict = {"limit": limit, "join": ["project", "storage", "blob_session"]}
    if filters:  # pragma: no cover
        params["filter"] = ",".join(validate_filters(filters))
    if after_id:  # pragma: no cover
        params["after_id"] = after_id
    if all_:  # pragma: no cover
        params["all"] = True
    imports = get_state().fw.get("/xfer/imports", params=params)
    if output == utils.OutputFormat.text:
        rprint(format_page(imports))
    elif output == utils.OutputFormat.yaml:  # pragma: no cover
        utils.autopager(utils.format_yaml(imports))
    else:  # pragma: no cover
        utils.autopager(utils.format_json(imports))


def cancel(
    import_id: str = Argument(
        ...,
        metavar="IMPORT",
        help="Import ID to cancel",
    ),
    wait: bool = wait_opt,
    output: utils.OutputFormat = utils.output_arg,
) -> None:
    """Cancel an import by ID.

    Examples:
    fw-beta import cancel <ID>
    """
    wait = True if wait is None else wait  # default wait on cancel
    try:
        get_state().fw.post(f"/xfer/imports/{import_id}/cancel")
    except ClientError as exc:  # pragma: no cover
        msg = exc.response.json()["message"]
        if msg.startswith("Cannot cancel"):
            raise Error(msg) from None
        raise
    get(import_id, tree=False, wait=wait, output=output)


def rerun(
    import_id: str = Argument(
        ...,
        metavar="IMPORT",
        help="Import ID to re-run",
    ),
    wait: bool = wait_opt,
    output: utils.OutputFormat = utils.output_arg,
) -> None:
    """Re-run an import by ID.

    Examples:
    fw-beta import rerun <ID>
    """
    wait = True if wait is None else wait  # default wait on rerun
    try:
        imp = get_state().fw.post(f"/xfer/imports/{import_id}/rerun")
    except ClientError as exc:  # pragma: no cover
        msg = exc.response.json()["message"]
        if msg.startswith("Cannot re-run"):
            raise Error(msg) from None
        raise
    get(imp["_id"], tree=False, wait=wait, output=output)


def create_schedule(  # noqa: PLR0913
    project: str = project_opt,
    storage: str = storage_opt,
    label: t.Optional[str] = label_opt,
    description: t.Optional[str] = description_opt,
    level: t.Optional[ImportLevel] = level_opt,
    include: t.List[str] = include_opt,
    exclude: t.List[str] = exclude_opt,
    type: t.Optional[str] = type_opt,
    zip: t.Optional[bool] = zip_opt,
    mappings: t.List[str] = mappings_opt,
    defaults: t.List[str] = defaults_opt,
    overrides: t.List[str] = overrides_opt,
    rules_file: t.Optional[str] = rules_file_opt,
    rules: t.List[str] = rules_opt,
    conflict_strategy: t.Optional[ConflictStrategy] = conflict_strategy_opt,
    dry_run: bool = dry_run_opt,
    limit: t.Optional[int] = limit_opt,
    fail_fast: t.Optional[str] = fail_fast_opt,
    missing_meta: MissingMeta = missing_meta_opt,
    storage_override: t.Optional[str] = storage_override_opt,
    uid_scope: t.Optional[UIDScope] = uid_scope_opt,
    malware_scan: t.Optional[bool] = malware_scan_opt,
    cron: t.Optional[str] = schedules.cron_opt,
    start: t.Optional[str] = schedules.start_opt,
    end: t.Optional[str] = schedules.end_opt,
    output: utils.OutputFormat = utils.output_arg,
) -> None:
    """Create import schedule."""
    if not label:
        label = "Scheduled import - created via CLI"
    operation = get_import_payload(
        project=project,
        storage=storage,
        label=label,
        description=description,
        level=level,
        include=include,
        exclude=exclude,
        type=type,
        zip=zip,
        mappings=mappings,
        defaults=defaults,
        overrides=overrides,
        rules_file=rules_file,
        rules=rules,
        conflict_strategy=conflict_strategy,
        dry_run=dry_run,
        limit=limit,
        fail_fast=fail_fast,
        missing_meta=missing_meta,
        storage_override=storage_override,
        uid_scope=uid_scope,
        malware_scan=malware_scan,
    )
    operation["type"] = "import"
    try:
        schedules.create_schedule(cron, start, end, operation, output)
    except ClientError as exc:
        operation = rules_backward_compat(exc, operation)
        schedules.create_schedule(cron, start, end, operation, output)


def get_schedule(
    schedule_id: str = schedules.schedule_id_get_opt,
    output: utils.OutputFormat = utils.output_arg,
) -> None:
    """Get import schedule."""
    schedules.get_schedule(schedule_id, "import", output)


def list_schedules(
    filters: t.Optional[t.List[str]] = schedules.filters_opt,
    after_id: t.Optional[str] = schedules.after_id_opt,
    limit: int = schedules.limit_opt,
    all_: bool = schedules.all_opt,
    output: utils.OutputFormat = utils.output_arg,
) -> None:
    """List import schedules."""
    filters = filters or []
    filters.append("operation.type==import")
    if not all_:
        filters.append("active==true")
    params = {"filter": ",".join(filters), "limit": limit}
    if after_id:  # pragma: no cover
        params["after_id"] = after_id
    schedules.list_schedules(params, output)


def update_schedule(
    schedule_id: str = schedules.schedule_id_update_arg,
    cron: t.Optional[str] = schedules.cron_opt,
    start: t.Optional[str] = schedules.start_opt,
    end: t.Optional[str] = schedules.end_opt,
    output: utils.OutputFormat = utils.output_arg,
):
    """Update a scheduled import by ID."""
    fw = get_state().fw
    schedule = fw.get(f"/xfer/schedules/{schedule_id}")
    if (op_type := schedule.operation.type) != "import":
        raise Error(f"Unexpected schedule operation type: {op_type}")
    schedules.update_schedule(schedule_id, cron, start, end, output)


def cancel_schedule(
    schedule_id: str = schedules.schedule_id_cancel_arg,
    output: utils.OutputFormat = utils.output_arg,
):
    """Cancel a scheduled import by ID."""
    fw = get_state().fw
    schedule = fw.get(f"/xfer/schedules/{schedule_id}")
    if (op_type := schedule.operation.type) != "import":
        raise Error(f"Unexpected schedule operation type: {op_type}")
    schedules.cancel_schedule(schedule_id, output)


# MODELS


class Refs(BaseModel):
    """Import references."""

    project: str | None = None
    storage: str | None = None
    blob_session: str | None = None


class ImportCreate(BaseModel):
    """Import create / POST payload schema."""

    label: str = Field(default_factory=partial(get_default_label, "Import"))
    description: t.Optional[str] = None
    refs: Refs
    dry_run: bool
    limit: t.Optional[int] = None
    fail_fast: t.Optional[str] = None
    rules: t.Optional[t.List[ImportRule]] = None
    conflict_strategy: t.Optional[ConflictStrategy] = None
    missing_meta: t.Optional[MissingMeta] = None
    storage_override: t.Optional[StorageConfigOverride] = StorageOverride(None)
    uid_scope: UIDScope | None = None
    malware_scan: t.Optional[bool] = None


# HELPERS


def get_import(import_id: str, **params) -> AttrDict:
    """Get an import."""
    try:
        return get_state().fw.get(f"/xfer/imports/{import_id}", params=params)
    except NotFound as exc:
        raise Error(exc.json()["message"]) from None


def get_import_payload(**kwargs) -> dict:
    """Return ImportCreate model instance."""
    project_id: t.Optional[str] = None
    override_dict: t.Optional[dict] = None
    if project := kwargs.pop("project", None):
        project_id = utils.lookup_project_id(project)
    if storage := kwargs.pop("storage", None):
        try:
            storage_type = storages.get_storage(storage)["config"]["type"]
        except ClientError as exc:  # pragma: no cover
            msg = exc.response.json()["message"]
            to_replace = "imports_manage or exports_manage"
            if msg.startswith(to_replace):
                new_msg = msg.replace(to_replace, "imports_manage")
                raise Error(new_msg) from None
            raise
        if storage_override := kwargs.pop("storage_override", None):
            override_dict = utils.load_storage_override(storage_type, storage_override)
    blob_session = kwargs.pop("blob_session", None)
    rule_0 = dict(
        level=kwargs.pop("level", None),
        include=kwargs.pop("include", []),
        exclude=kwargs.pop("exclude", []),
        type=kwargs.pop("type", None),
        zip=kwargs.pop("zip", None),
        zip_single=kwargs.pop("zip_single", None),
        mappings=kwargs.pop("mappings", []),
        defaults=kwargs.pop("defaults", []),
        overrides=kwargs.pop("overrides", []),
        dicom_instance_name=kwargs.pop("dicom_instance_name", None),
        dicom_group_by=kwargs.pop("dicom_group_by", None) or None,
        dicom_split_localizer=kwargs.pop("dicom_split_localizer", None),
    )
    rule_0 = {k: v for k, v in rule_0.items() if v not in (None, [])}
    rules = [utils.load_model(ImportRule, rule) for rule in kwargs.pop("rules", [])]
    if rules_file := kwargs.pop("rules_file"):
        with open(rules_file) as file:
            rules = [ImportRule(**rule) for rule in yaml.safe_load(file)]
    if rules_file and rule_0:  # pragma: no cover
        opts = ["--" + key.rstrip("s") for key in sorted(rule_0)]
        raise Error(f"Cannot use --rules-file with {', '.join(opts)}")
    if rule_0:
        rules.insert(0, ImportRule(**rule_0))
    imp = ImportCreate(
        refs={"project": project_id, "storage": storage, "blob_session": blob_session},
        rules=rules or None,
        storage_override=override_dict,
        **{k: v for k, v in kwargs.items() if v is not None},
    )
    return imp.model_dump(mode="json", exclude_none=True)


def show_import_progress(  # noqa: PLR0915
    import_id: str,
    tree: bool = False,
    wait: bool = False,
    local_uploader: t.Any = None,
    console: Console | None = None,
) -> None:
    """Display import progress and optionally wait and live-update until completion."""
    imp = get_import(import_id, join=["project", "storage", "blob_session"])
    prj = imp.project
    dst = f"fw://{prj.parents.group}/{prj.label}"
    src = imp.get("storage_url")
    # TODO drop compat after 3 umbrella minors (now = 20.2)
    if not src and imp.get("blob_session"):
        src = imp["blob_session"].get("local_path")
    src = src or imp.get("storage", {}).get("url", "-")

    progress_stream = ProgressStream(import_id, tree, wait)
    progress_stream.start()
    progress = next(progress_stream)
    is_ctrl_c = upload_interrupt = None

    def get_progress():
        try:
            return get_state().fw.get(f"/xfer/imports/{import_id}/progress2")
        except Exception:
            log.debug("Couldn't fetch latest progress", exc_info=True)
        return None

    def render(progress):
        yield format_status(import_id, src, dst, progress, wait)
        yield from format_progress(
            progress, show_pbar=wait, local_uploader=local_uploader
        )
        if tree:  # pragma: no cover
            yield from format_tree(dst, progress)
        elif wait:
            yield from format_lines(progress)
        if upload_interrupt and not is_final(progress):  # pragma: no cover
            yield f"{upload_interrupt}: cancelling the operation ..."
        elif upload_interrupt:  # pragma: no cover
            yield f"{upload_interrupt}: operation cancelled."

    group = Group(*render(progress))
    with Live(group, refresh_per_second=10, console=console) as live:
        try:
            while wait and not is_final(progress):
                time.sleep(state.LIVE_REFRESH_INTERVAL)
                progress = next(progress_stream)
                live.update(Group(*render(progress)), refresh=True)
                if local_uploader:
                    local_uploader.raise_for_error()
                progress_stream.raise_for_error()
        except KeyboardInterrupt as exc:  # pragma: no cover
            progress = next(progress_stream)
            if local_uploader and not is_final(progress):
                is_ctrl_c = isinstance(exc, KeyboardInterrupt)
                upload_interrupt = "Received CTRL+C" if is_ctrl_c else format_exc(exc)
                get_state().fw.post(f"/xfer/imports/{import_id}/cancel")
                while not is_final(progress):  # pragma: no cover
                    time.sleep(state.LIVE_REFRESH_INTERVAL)
                    progress = next(progress_stream)
                    live.update(Group(*render(progress)), refresh=True)
            raise
        except Exception as exc:
            progress = get_progress() or next(progress_stream)
            if not is_final(progress) and local_uploader:
                resume_cmd = utils.get_cmd(f"import run --resume-local {import_id}")
                cancel_cmd = utils.get_cmd(f"import cancel {import_id}")
                raise Error(
                    "Exception while uploading files for local import:\n"
                    f"{format_exc(exc)}\n\n"
                    f"To resume the upload:\n> {resume_cmd}\n"
                    f"To cancel the import:\n> {cancel_cmd}"
                )
        finally:
            live.update(Group(*render(progress)), refresh=True)
            progress_stream.join()
            progress = get_progress() or next(progress_stream)
            progress["items"] = []
            live.update(Group(*render(progress)), refresh=True)
            if get_status(progress) == "failed":
                status_msg = progress.get("status_reason") or "Unknown error"
                report_cmd = utils.get_cmd(f"import get {import_id} --report=csv")
                raise Error(f"{status_msg}\n> {report_cmd}")


def format_status(
    import_id: str, src: str, dst: str, progress: "Progress2", wait: bool
) -> Group:
    """Format status and source/destination lines."""
    id_line = Text.assemble(("ID", "bold"), (f" {import_id}", "cyan"))
    cols: t.Any = [id_line]
    # show spinner if status is not final
    if wait and not is_final(progress):  # pragma: no cover
        cols.append(Spinner("dots"))
    else:
        cols.append(" ")
    # show status
    cols.append(s.status(get_status(progress), has_failed(progress)))
    if elapsed_time := progress.get("elapsed_time"):
        cols.append(f" {hrtime(elapsed_time)}")
    if stage := progress.get("stage"):
        cols.append(f"- {stage.replace('_', ' ')} ...")
    grid = Table.grid(padding=(0, 1))
    grid.add_row(*cols)
    return Group(
        grid,
        Text.assemble(("Storage", "bold"), f" {src}"),
        Text.assemble(("Project", "bold"), f" {dst}"),
    )


def format_progress(
    progress: "Progress2",
    show_pbar: bool = False,
    local_uploader: t.Optional["LocalFileUploader"] = None,
) -> t.Iterable[Table]:
    """Format progress information."""
    totals: dict[str, int] = defaultdict(int)
    totals.update(progress.get("totals", {}))
    df, db = totals["discovered_files"], totals["discovered_bytes"]
    pf, pb = totals["processed_files"], totals["processed_bytes"]
    cf, cb = totals["success_files"], totals["success_bytes"]
    sf, sb = totals["skipped_files"], totals["skipped_bytes"]
    rf, rb = totals["review_files"], totals["review_bytes"]
    ff, fb = totals["failed_files"], totals["failed_bytes"]
    if local_uploader:
        yield from local_uploader.render()
    # show progress bar
    if show_pbar and (not is_final(progress) or is_final(progress) and df):
        pbar = utils.MultiColorProgressBar(
            width=50,
            completed=cf or 0,
            skipped=sf or 0,
            failed=ff or 0,
            review=rf or 0,
            total=df or 1,
            pulse=progress.get("stage") == "scanning",
        )
        cols = [s.bold("Import")]
        cols.append(pbar)
        # show percentage
        if progress.get("stage") != "scanning":
            percentage = f"{math.ceil(pf / df * 100) if pf and df else 0}%"
            cols.append(f"{percentage:>4}")
        else:  # pragma: no cover
            cols.append("    ")
        # show speed if available
        current_speed = progress.get("current_speed") or {}
        bytes_per_sec = current_speed.get("bytes_per_sec")
        if bytes_per_sec is not None:  # pragma: no cover
            speed = f"{hrsize(bytes_per_sec)}/s"
            cols.append(f"{speed:>7}")
        grid = Table.grid(padding=(0, 1))
        grid.add_row(*cols)
        yield grid

    # progress stats
    grid = Table.grid(padding=(0, 1))
    add_row = grid.add_row
    if df is not None and db is not None:
        add_row(s.bold("Discovered"), f"{q(df, 'file'):>15}", f"{hrsize(db):>10}")
    if pf is not None and pb is not None:
        add_row(s.bold("Processed"), f"{q(pf, 'file'):>15}", f"{hrsize(pb):>10}")
    if cf or cb:
        add_row(s.green("Success"), f"{q(cf, 'file'):>15}", f"{hrsize(cb):>10}")
    if sf or sb:
        add_row(s.yellow("Skipped"), f"{q(sf, 'file'):>15}", f"{hrsize(sb):>10}")
    if rf or rb:
        add_row(s.yellow("Review"), f"{q(rf, 'file'):>15}", f"{hrsize(rb):>10}")
    if ff or fb:
        add_row(s.red("Failed"), f"{q(ff, 'file'):>15}", f"{hrsize(fb):>10}")
    if grid.rows:
        yield grid


def format_lines(
    progress: "Progress2", lines: int = 20
) -> t.Iterable[Table]:  # pragma: no cover
    """Format import event tail as a table of src/dst items."""
    files: dict = {}
    for item in reversed(progress.get("items", [])):
        stat = item.get("src_stat", {})
        info = AttrDict(
            status=item.get("status"),
            size=hrsize(stat.get("size")) if stat else "",
            dst_path=item.get("dst_path"),
            reason=item.get("reason"),
        )
        files.setdefault(item.get("src_path"), info)
        if len(files) >= lines:
            break
    if not files:
        return
    col = partial(Column, no_wrap=True)
    cols = [
        col(s.bold("Status"), min_width=10, max_width=10),
        col(s.bold("Size"), min_width=6),
        col(s.bold("Source"), max_width=50),
        col(s.bold(f"Destination{s.dim('/Reason')}"), max_width=50),
    ]
    table = Table(*cols, box=None, padding=(0, 2, 0, 0), header_style=None)
    for src, info in sorted(files.items()):
        msg = s.dim(info.reason) if info.reason else info.dst_path
        table.add_row(s.status(info.status), info.size, src, msg)
    yield table


def format_tree(
    proj: str, progress: "Progress2", lines: int = 20
) -> t.Iterable[Tree]:  # pragma: no cover
    """Format import event tail in the fw tree hierarchy."""
    root = Node(name=proj)
    for item in reversed(progress.get("items", [])):
        item = AttrDict(item)
        dst_stat = item.get("dst_stat", {})
        if not (is_final(item) and dst_stat):
            continue
        node = root
        if sub := dst_stat.get("subject"):
            node = node.add(sub)
            if ses := dst_stat.get("session"):
                node = node.add(ses)
                if acq := dst_stat.get("acquisition"):
                    node = node.add(acq)
        node.add(dst_stat.file)
        if root.count() >= lines:
            break
    if root:
        yield root.tree()


def format_page(page: dict) -> t.Union[Text, Table]:
    """Format list of imports page as text."""
    if not page["results"]:
        return Text("Nothing to show")
    cols = [
        Column("ID", min_width=24, max_width=24),
        Column("Status", min_width=9, max_width=9),
        Column("Elapsed", min_width=8, max_width=8),
        Column("Completed", min_width=12, max_width=12),
        Column("Source", max_width=35, no_wrap=True),
        Column("Destination", max_width=35, no_wrap=True),
    ]
    table = Table(*cols, box=None, padding=(0, 2, 0, 0))
    for imp in page["results"]:
        cells = []
        cells.append(s.cyan(imp["_id"]))
        cells.append(s.status(get_status(imp), has_failed(imp)))
        cells.append(hrtime(imp["total_time"]))
        c_ago = None
        if completed := imp.get("completed"):
            c_ago = (get_datetime() - get_datetime(completed)).total_seconds()
        cells.append(f"{hrtime(c_ago)} ago" if c_ago else "-")
        src = imp.get("storage_url")
        # TODO drop compat after 3 umbrella minors (now = 20.2)
        if not src and imp.get("blob_session"):
            src = imp["blob_session"].get("local_path")
        src = src or imp.get("storage", {}).get("url", "-")
        cells.append(src)
        prj = imp["project"]
        cells.append(f"fw://{prj['parents']['group']}/{prj['label']}")
        table.add_row(*cells)
    return table


class Progress2(AttrDict):
    """Semi-formal progress2 model with stats/events backwards-compat."""

    def __init__(self, *args, **kw) -> None:
        """Init progress2 with an empty items deque capped at 100."""
        super().__init__(*args, **kw)
        self.setdefault("items", deque(maxlen=100))

    def set_progress(self, progress: dict) -> None:
        """Apply updates from an xfer progress2 model."""
        self.pop("stage", None)
        self["items"].extend(progress.pop("items", []))
        self.update(progress)


class ProgressStream(Thread):
    """Thread to stream import progress asynchronously."""

    def __init__(self, import_id: str, tree: bool, wait: bool):
        """Init with an empty progress."""
        super().__init__(daemon=True)
        self.prog = Progress2()
        self.tree = tree
        self.wait = wait
        self.fw = get_state().fw
        self.url = f"/xfer/imports/{import_id}"
        self.running = False
        self.exception = None

    def run(self) -> None:
        """Run progress streaming thread."""
        self.running = True
        url = f"{self.url}/progress2/sse?wait={self.wait}&tree={self.tree}"
        try:
            with self.fw.stream("GET", url) as resp:
                for event in resp.iter_events():
                    # TODO fix performance - capping items in xfer at 25 for now
                    # NOTE w/ 100, the progress display lagged 2x behind actual
                    # NOTE release new http client, try new chunksize or go jsonl
                    if event.type == "progress":
                        prog = json.loads(event.data)
                        self.prog.set_progress(prog)
                    if not self.running:  # pragma: no cover
                        break
        except Exception as exc:  # pragma: no cover
            log.exception("Unexpected progress stream error")
            self.exception = exc
        self.running = False

    def raise_for_error(self):
        """Raise if an exception occurred."""
        if self.exception:  # pragma: no cover
            raise self.exception

    def join(self, timeout: t.Optional[float] = None) -> None:
        """Set the running flag to false and wait until the thread terminates."""
        self.running = False
        super().join(timeout)

    def __next__(self) -> Progress2:
        """Return progress totals and items since the last call."""
        return self.prog


class Node(dict):  # pragma: no cover
    """Minimal fw hierarchy node for drawing rich trees."""

    upsert_colors = {
        "create": "green",
        "created": "green",
        "skip": "yellow",
        "skipped": "yellow",
        "update": "magenta",
        "updated": "magenta",
    }

    def __init__(self, stat: dict = None, **kwargs):
        """Init node from an import event dst_stat or kwargs."""
        stat = stat or {}
        stat |= kwargs
        self.name = stat.get("label") or stat.get("name") or ""
        self.upsert = stat.get("upsert_result") or stat.get("upsert_intent")
        self.upsert = self.upsert or stat.get("upsert")

    def __str__(self) -> str:
        """Return string representation."""
        node_str = escape(self.name)
        node_str = node_str if not self else f"[bold blue]{node_str}[/bold blue]"
        if self.upsert:
            # TODO consider using a more neutral color for skip - white?
            # TODO use redis to cache lookup results per operation
            color = self.upsert_colors[self.upsert]
            node_str += f" ([{color}]{self.upsert}[/{color}])"
        return node_str

    def add(self, stat: dict) -> "Node":
        """Add the given dst_stat dict as a sub-node."""
        node = type(self)(stat)
        return self.setdefault(node.name, node)

    def count(self) -> int:
        """Return the total (recursive) count of nodes in the tree."""
        return 1 + sum(sub.count() for sub in self.values())

    def tree(self, parent=None) -> Tree:
        """Return the tree as a rich Tree instance for display."""
        node = parent.add(str(self)) if parent else Tree(str(self))
        for _, value in sorted(self.items()):
            value.tree(node)
        return node


def rules_backward_compat(exc: ClientError, payload: dict) -> dict:
    """Rules backward compat to work with xfer where at least one rule is required."""
    if exc.status_code == 422:
        msg = exc.response.json()["message"]
        if re.search(r"rules.*at least 1 item", msg):
            log.debug("Fallback to single, empty rule", exc_info=exc)
            payload["rules"] = [{}]
            return payload
    raise exc  # pragma: no cover


class LocalFileUploader(Thread):
    """Local file uploader thread."""

    def __init__(self, imp: AttrDict, blob_session: AttrDict, source_dir: Path) -> None:
        """Initiate the local file uploader thread instance."""
        super().__init__(daemon=True)
        self.imp = imp
        self.blob_session = blob_session
        self.rules = [ImportRule(**rule) for rule in imp.rules]
        self.source_dir = source_dir
        self.running = False
        self.scanning = False
        self.queue = asyncio.Queue()
        self.totals = UploadTotals(timestamp=get_datetime())
        self.exception = None
        self.loop = asyncio.new_event_loop()

    def run(self) -> None:
        """Run the uploader."""
        self.running = True
        asyncio.set_event_loop(self.loop)
        try:
            self.loop.run_until_complete(self._run())
        except asyncio.CancelledError:  # pragma: no cover
            self.running = False
        except (Exception, ExceptionGroup) as exc:  # pragma: no cover
            msg = "Unexpected upload error"
            log.exception(msg)
            self.exception = exc
            # Send failure to xfer if no files were uploaded
            if self.totals.completed_files == 0:
                status_reason = (
                    "\n".join([str(e) for e in exc.exceptions])
                    if isinstance(exc, ExceptionGroup)
                    else str(exc)
                )
                fw = get_state().fw
                fw.patch(
                    f"/xfer/imports/{self.imp.get('_id')}",
                    json={"status": "failed", "status_reason": status_reason},
                )
                log.debug(
                    f"Import {self.imp.get('_id')} marked as failed: {status_reason}"
                )
        finally:
            self.loop.close()
        self.running = False

    async def _run(self):
        """Run the uploader main loop."""
        async with asyncio.TaskGroup() as tg:
            tg.create_task(self._iter_files())
            tg.create_task(self._upload_files())

    async def _iter_files(self):
        """Iter files in the source directory."""
        self.scanning = True
        last_path = self.blob_session.get("last_abspath", "").split("/", maxsplit=3)[-1]
        seq_no = self.blob_session.get("last_seq_no", 0)
        with create_storage_client(f"fs://{self.source_dir.as_posix()}") as client:
            iter_files = islice(client.ls(), self.imp.get("limit"))
            while file := await asyncio.to_thread(next, iter_files, DONE):
                # TODO we will need to include these in the final import report
                if file is DONE:
                    await self.queue.put(file)
                    break
                if self.match_rules(file):
                    if last_path and file.path <= last_path:
                        self.totals.inc(
                            total_files=1,
                            total_bytes=file.size,
                            completed_files=1,
                            completed_bytes=file.size,
                            prev=False,
                        )
                        continue
                    seq_no += 1
                    await self.queue.put((seq_no, file))
                    self.totals.inc(total_files=1, total_bytes=file.size)
        self.scanning = False

    async def _upload_files(self):
        """Upload files from the queue."""
        tasks = []
        try:
            files_semaphore = asyncio.Semaphore(state.CONCURRENT_FILE_UPLOADS)

            while (file := await self.queue.get()) is not DONE:
                await files_semaphore.acquire()
                task = asyncio.create_task(self._upload_file(*file))
                task.add_done_callback(lambda _: files_semaphore.release())
                tasks.append(task)
                await asyncio.gather(*[t for t in tasks if t.done()])
            await asyncio.gather(*tasks)
        except asyncio.CancelledError:  # pragma: no cover
            for task in tasks:
                task.cancel()
            await asyncio.wait(tasks)
            raise

        await get_state().fw.apost(
            f"/xfer/blob-sessions/{self.blob_session._id}/finish"
        )

    async def _upload_file(self, seq_no, file):
        """Upload a single file."""
        fw = get_state().fw
        payload = {
            "blob_session_id": self.blob_session._id,
            "path": Path(file.path).as_posix(),
            "seq_no": seq_no,
        }
        is_multipart = file.size > TEN_MB
        params = {"multipart": is_multipart}
        blob = await fw.apost("/xfer/blobs", json=payload, params=params)
        file_path = self.source_dir / file.path
        chunk_semaphore = asyncio.Semaphore(state.CONCURRENT_CHUNK_UPLOADS)
        chunk_tasks = []
        chunk_index, parts = 0, None

        async with aiofiles.open(file_path, "rb") as f:
            if is_multipart:  # pragma: no cover
                while data := await f.read(TEN_MB):
                    await chunk_semaphore.acquire()
                    coro = self._upload_chunk(blob._id, data, chunk_index + 1)
                    task = asyncio.create_task(coro)
                    task.add_done_callback(lambda _: chunk_semaphore.release())
                    chunk_tasks.append(task)
                    chunk_index += 1
                    await asyncio.gather(*[t for t in chunk_tasks if t.done()])
                parts = await asyncio.gather(*chunk_tasks)
            else:
                await self._upload_chunk(blob._id, await f.read(), None)

        try:
            payload = {"parts": parts} if parts else None
            await fw.apost(f"/xfer/blobs/{blob._id}/finish", json=payload)
        except Conflict:  # pragma: no cover
            pass  # should only happen when retrying and it is ok
        self.totals.inc(completed_files=1)

    async def _upload_chunk(
        self, blob_id: str, data: bytes, part: int | None = None
    ) -> dict:
        """Upload single chunk of data to the blob."""
        fw = get_state().fw
        params = {"part": part} if part is not None else {}
        upload = await fw.apost(f"/xfer/blobs/{blob_id}/upload", params=params)
        headers = upload.get("upload_headers", {})
        headers["Authorization"] = None
        upload_url = upload.upload_url
        aput = partial(fw.aput, retry_statuses=[429, 500, 502, 503, 504], raw=True)
        response = await aput(upload_url, content=data, headers=headers)
        response.raise_for_status()
        etag = response.headers.get("etag", "").strip('"') or None
        self.totals.inc(completed_bytes=len(data))
        return {"etag": etag, "part": part}

    def match_rules(self, data) -> tuple[int | None, ImportRule | None]:
        """Return first matching rule based on include/exclude filters."""
        return next((r for r in self.rules if r.match(data)), None)

    def render(self):
        """Return a progress bar for the upload."""
        cols: t.Any = [s.bold("Upload")]
        if not self.scanning and not self.totals.total_files:
            return
        pbar = utils.MultiColorProgressBar(
            width=50,
            completed=self.totals.completed_bytes,
            total=self.totals.total_bytes or 1,
            pulse=self.scanning,
        )
        cols.append(pbar)
        # show percentage
        cf = self.totals.completed_bytes
        tf = self.totals.total_bytes
        percentage = f"{math.ceil(cf / tf * 100) if cf and tf else 0}%"
        cols.append(f"{percentage:>4}")
        # show speed if available
        current_speed = self.totals.current_speed
        if self.running and current_speed:  # pragma: no cover
            bytes_per_sec = current_speed.bytes_per_sec
            if bytes_per_sec is not None:
                speed = f"{hrsize(bytes_per_sec)}/s"
                cols.append(f"{speed:>7}")
        grid = Table.grid(padding=(0, 1))
        grid.add_row(*cols)
        yield grid

    def raise_for_error(self):
        """Raise if an exception occurred."""
        if self.exception:  # pragma: no cover
            raise self.exception

    def stop(self):
        """Stop the uploader."""
        if self.loop.is_closed():
            return
        for task in asyncio.all_tasks(self.loop):  # pragma: no cover
            task.cancel()

    def join(self, timeout: t.Optional[float] = None):
        """Wait until the thread terminates."""
        super().join(timeout)


@dataclass
class UploadSpeed:
    """Upload speed metrics."""

    files_per_sec: float
    bytes_per_sec: float


class UploadTotalsDelta:
    """Delta of two upload totals samples."""

    def __init__(self, t0: "UploadTotals", t1: "UploadTotals") -> None:
        """Init differential object from two UploadTotals samples."""
        t0, t1 = sorted([t0, t1], key=lambda t: t.timestamp)
        self.t0, self.t1 = t0, t1
        self.elapsed_time = (t1.timestamp - t0.timestamp).total_seconds()
        self.completed_files = t1.completed_files - t0.completed_files
        self.completed_bytes = t1.completed_bytes - t0.completed_bytes

    @property
    def speed(self) -> UploadSpeed | None:
        """Return file and byte processing speed between the two samples."""
        if not self.elapsed_time:
            return None  # pragma: no cover
        return UploadSpeed(
            files_per_sec=self.completed_files / self.elapsed_time,
            bytes_per_sec=self.completed_bytes / self.elapsed_time,
        )


@dataclass
class UploadTotals:
    """Upload totals metrics."""

    timestamp: datetime
    total_files: int = 0
    total_bytes: int = 0
    completed_files: int = 0
    completed_bytes: int = 0

    _prev: t.Optional["UploadTotals"] = None

    @property
    def remaining_files(self) -> int:  # pragma: no cover
        """Return the remaining files to upload."""
        return self.total_files - self.completed_files

    @property
    def remaining_bytes(self) -> int:  # pragma: no cover
        """Return the remaining bytes to upload."""
        return self.total_bytes - self.completed_bytes

    def inc(self, *, prev: bool = True, **kwargs):
        """Increment the upload totals."""
        delta = timedelta(seconds=5)
        if prev and (not self._prev or self._prev.timestamp - self.timestamp > delta):
            self._prev = deepcopy(self)
        self.timestamp = get_datetime()
        for k, v in kwargs.items():
            setattr(self, k, getattr(self, k) + v)

    @property
    def current_speed(self) -> t.Optional[UploadSpeed]:
        """Return the current upload speed."""
        if not self._prev:  # pragma: no cover
            return None
        return (self - self._prev).speed

    def __sub__(self, other: "UploadTotals") -> UploadTotalsDelta:
        """Return the delta between two upload totals samples."""
        return UploadTotalsDelta(self, other)
