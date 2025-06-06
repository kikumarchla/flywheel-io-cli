"""Export data from FW to a storage."""

import asyncio
import enum
import gzip
import logging
import math
import re
import time
import typing as t
from copy import deepcopy
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from pathlib import Path
from threading import Thread

import aiofiles
import yaml
from fw_client import ClientError, NotFound
from fw_meta.exports import ExportLevel, ExportRule
from fw_storage.config import ConfigOverride as StorageConfigOverride
from fw_utils import AttrDict, get_datetime, hrsize, hrtime
from fw_utils import quantify as q
from pydantic import BaseModel, Field
from rich import print as rprint
from rich.console import Console, Group
from rich.live import Live
from rich.spinner import Spinner
from rich.table import Column, Table
from rich.text import Text
from typer import Argument, BadParameter, Context, Exit, Option

from ... import state
from ... import styles as s
from ...exceptions import Error
from ...state import get_state
from .. import utils
from . import schedules, storages
from .utils import (
    ReportFormat,
    format_exc,
    get_status,
    has_failed,
    is_final,
    validate_filters,
)

log = logging.getLogger(__name__)

DONE = object()
SUPPRESSED_ERRORS = (ClientError,)


def fail_fast_callback(ctx: Context, value: t.Optional[str]) -> t.Optional[str]:
    """Validate fail-fast."""
    if ctx.resilient_parsing:  # pragma: no cover
        return value
    if value is not None and not re.match(r"^(0|[1-9][0-9]*)%?$", value):
        raise BadParameter("Invalid number/percent")
    return value


def resume_local_export(ctx: Context, value: t.Optional[str]) -> t.Optional[str]:
    """Resume a previously interrupted local export download process."""
    if ctx.resilient_parsing or not value:  # pragma: no cover
        return value

    exp = get_export(value, join=["storage", "blob_session"])
    err_prefix = "Cannot use --resume-local: export"
    if not (blob_session := exp.get("blob_session")):
        raise Error(f"{err_prefix} storage is not local ({exp.storage.url})")
    if not (local_path := blob_session.get("local_path")):
        raise Error(f"{err_prefix} storage is not local ({exp.storage.url})")
    dst_dir = Path(local_path).expanduser().resolve()
    if not dst_dir.is_dir():
        raise Error(f"{err_prefix} local path is not a directory ({dst_dir})")
    downloader = LocalFileDownloader(exp, blob_session, dst_dir)
    downloader.start()

    try:
        get_(
            exp["_id"],
            wait=True,
            fail=True,
            output=ctx.params.get("output", utils.OutputFormat.text),
            downloader=downloader,
        )
    finally:
        if downloader:
            downloader.stop()
            downloader.join()
    raise Exit()


class UnzipPath(enum.StrEnum):
    """Unzip member naming strategies."""

    basename = "basename"
    underscore = "underscore"
    original = "original"


class Overwrite(enum.StrEnum):
    """Existing file overwrite strategies."""

    never = "never"
    auto = "auto"
    always = "always"


class Refs(BaseModel):
    """Export references."""

    project: str | None = None
    snapshot: str | None = None
    storage: str | None = None
    blob_session: str | None = None


class ExportCreate(BaseModel):
    """Export create / POST payload schema."""

    label: str
    description: t.Optional[str]
    refs: Refs
    rules: t.List[ExportRule]
    overwrite_existing: Overwrite
    delete_extra: bool
    dry_run: bool
    limit: t.Optional[int]
    fail_fast: t.Optional[str]
    ignore_conflicts: bool
    storage_override: t.Optional[StorageConfigOverride] = Field(discriminator="type")


project_opt: str = Option(
    ...,
    "-p",
    "--project",
    help="Flywheel project to export files from",
)
storage_opt: str = Option(
    ...,
    "-s",
    "--storage",
    help="Destination storage to export files to",
)
snapshot_opt: t.Optional[str] = Option(
    None,
    metavar="SNAPSHOT",
    help="Use a specific snapshot instead of creating one",
)
label_opt: t.Optional[str] = Option(
    None,
    "--label",
    metavar="TXT",
    help=r"Label to assign to the export  [default: generated]",
)
description_opt: t.Optional[str] = Option(
    None,
    "--description",
    metavar="TXT",
    help=r"Description to assign to the export",
)
level_opt: t.Optional[ExportLevel] = Option(
    None,
    "-l",
    "--level",
    metavar="LVL",
    show_default=False,
    help="Flywheel container hierachy level to export files from",
)
include_opt: t.List[str] = Option(
    [],
    "-i",
    "--include",
    metavar="FILT",
    show_default=False,
    help=rf"Include only files matching filter {s.cyan('FILT')}  \[multi allowed]",
)
exclude_opt: t.List[str] = Option(
    [],
    "-e",
    "--exclude",
    metavar="FILT",
    show_default=False,
    help=rf"Exclude any files matching filter {s.cyan('FILT')}  \[multi allowed]",
)
path_opt: str = Option(
    None,
    "--path",
    metavar="TPL",
    show_default=False,
    help=f"Destination path template  [{s.cyan('{prj}/{sub}/{ses}/{acq}/{file}')}]",
)
unzip_opt: t.Optional[bool] = Option(
    None,
    "--unzip/--no-unzip",
    show_default=False,
    help="Unzip archives when exporting to the destination",
)
unzip_path_opt: t.Optional[UnzipPath] = Option(
    None,
    "--unzip-path",
    metavar="TYPE",
    show_default=False,
    help=f"Unzip member naming  [{s.cyan('basename')}|underscore|original]",
)
metadata_opt: bool = Option(
    None,
    "--metadata",
    show_default=False,
    help="Export .metadata.json files alongside the data",
)
rules_file_opt: t.Optional[str] = Option(
    None,
    "--rules-file",
    metavar="FILE",
    show_default=False,
    help="Load export rules from a YAML file",
)
rules_opt: t.List[str] = Option(
    [],
    "-r",
    "--rule",
    metavar="RULE",
    show_default=False,
    help=r"Additional export rule  \[inline YAML, multi allowed]",
)
overwrite_existing_opt: Overwrite = Option(
    Overwrite.auto,
    "--overwrite",
    metavar="WHEN",
    show_default=False,
    help=f"Overwrite existing files  [{s.cyan('auto')}|never|always]",
)
delete_extra_opt: bool = Option(
    False,
    "--delete-extra",
    show_default=False,
    help="Remove files that are not part of the export",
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
    help=f"Process max {s.cyan('N')} files and skip the rest",
)
fail_fast_opt: t.Optional[str] = Option(
    None,
    "--fail-fast",
    metavar="N[%]",
    callback=fail_fast_callback,
    help="Stop processing after reaching a failure threshold",
)
wait_opt = Option(
    None,
    "--wait/--no-wait",
    is_eager=True,
    help="Wait for the export to finish before exit",
)
ignore_conflicts_opt: bool = Option(
    False,
    "--ignore-conflicts",
    help="Enable multiple exports on overlapping storages",
)
storage_override_opt: t.Optional[str] = Option(
    None,
    "--storage-config",
    metavar="CFG",
    help=r"Override default storage config \[inline YAML]",
)
resume_local_opt = Option(
    None,
    "--resume-local",
    metavar="EXPORT",
    help="Resume a previously interrupted local download",
    callback=resume_local_export,
    is_eager=True,
)

# COMMANDS


def run(  # noqa: PLR0913
    project: str = project_opt,
    storage: str = storage_opt,
    snapshot: t.Optional[str] = snapshot_opt,
    label: t.Optional[str] = label_opt,
    description: t.Optional[str] = description_opt,
    level: ExportLevel = level_opt,
    include: t.List[str] = include_opt,
    exclude: t.List[str] = exclude_opt,
    path: t.Optional[str] = path_opt,
    unzip: bool = unzip_opt,
    unzip_path: UnzipPath = unzip_path_opt,
    metadata: bool = metadata_opt,
    rules_file: t.Optional[str] = rules_file_opt,
    rules: t.List[str] = rules_opt,
    overwrite_existing: Overwrite = overwrite_existing_opt,
    delete_extra: bool = delete_extra_opt,
    dry_run: bool = dry_run_opt,
    limit: t.Optional[int] = limit_opt,
    fail_fast: t.Optional[str] = fail_fast_opt,
    ignore_conflicts: bool = ignore_conflicts_opt,
    storage_override: t.Optional[str] = storage_override_opt,
    resume_local: t.Optional[str] = resume_local_opt,
    wait: bool = wait_opt,
    output: utils.OutputFormat = utils.output_arg,
) -> None:
    r"""Export data from a project via the connector service.

    Examples:
    fw-beta export run \
        --project fw://group/Project \
        --storage d34db33fd34db33fd34db33f \
        --include type=dicom \
        --unzip
    """
    blob_session = dst_dir = None
    if not utils.ID_RE.match(storage):
        project_id = utils.lookup_project_id(project)
        dst_dir = Path(storage).expanduser().resolve()
        try:
            dst_dir.mkdir(parents=True, exist_ok=True)
        except PermissionError as exc:  # pragma: no cover
            raise Error(str(exc)) from None
        wait, storage_override = True, None
        payload = {"project_id": project_id, "local_path": str(dst_dir)}
        blob_session = get_state().fw.post("/xfer/blob-sessions", json=payload)

    export_payload = get_export_payload(
        project=project if not blob_session else None,
        storage=storage if not blob_session else None,
        blob_session=blob_session._id if blob_session else None,
        snapshot=snapshot,
        label=label,
        description=description,
        level=level,
        include=include,
        exclude=exclude,
        path=path,
        unzip=unzip,
        unzip_path=unzip_path,
        metadata=metadata,
        rules_file=rules_file,
        rules=rules,
        overwrite_existing=overwrite_existing,
        delete_extra=delete_extra,
        dry_run=dry_run,
        limit=limit,
        fail_fast=fail_fast,
        ignore_conflicts=ignore_conflicts,
        storage_override=storage_override,
    )
    wait = True if wait is None else wait  # default wait on run
    exp = get_state().fw.post("/xfer/exports", json=export_payload)
    if not wait:
        utils.print_op_started(output, "Export", exp)
        return

    downloader = None
    if blob_session:
        wait = True
        downloader = LocalFileDownloader(exp, blob_session, dst_dir)
        downloader.start()

    try:
        get_(exp["_id"], wait=wait, fail=True, output=output, downloader=downloader)
    finally:
        if downloader:
            downloader.stop()
            downloader.join()


def get(  # noqa PLR0913
    export_id: str = Argument(
        ...,
        metavar="EXPORT",
        help="Export ID to show the details for",
    ),
    wait: bool = wait_opt,
    fail: bool = Option(
        False,
        "--fail",
        help="Exit with status code 1 if the import failed",
    ),
    report: t.Optional[ReportFormat] = Option(
        None,
        "--report",
        metavar="FMT",
        help=r"Print import report in the given format \[jsonl|csv]",
    ),
    output: utils.OutputFormat = utils.output_arg,
) -> None:
    """Get export by ID.

    Examples:
    fw-beta export get <EXPORT>
    """
    get_(export_id, wait, fail, report, output)


def get_(  # noqa: PLR0913
    export_id: str,
    wait: bool = False,
    fail: bool = False,
    report: ReportFormat | None = None,
    output: utils.OutputFormat = utils.OutputFormat.text,
    downloader: t.Optional["LocalFileDownloader"] = None,
):
    """Low level get export by ID function shared between multiple commands."""
    fw = get_state().fw
    exp = get_export(export_id)
    finished = is_final(exp)
    report = utils.resolve_typer_option_default(report)
    if report and not finished:
        rprint("Reports are only available after completion")
        return
    if report:
        params = {"format": report.value}
        dl_url = fw.get(f"/xfer/exports/{export_id}/report", params=params).url
        with fw.stream("GET", dl_url) as resp, gzip.open(resp.raw, "rt") as rf:
            for line in rf:
                print(line, end="")
        return
    wait = False if wait is None else wait  # default no-wait on get
    if output == utils.OutputFormat.text:
        show_export_progress(export_id, wait=wait, downloader=downloader)
        return
    # if json/yaml output requested with wait
    # and not finished shows progress in text mode on stderr
    if wait and not finished:  # pragma: no cover
        stderr_console = Console(stderr=True)
        show_export_progress(export_id, wait=wait, console=stderr_console)
    exp = get_export(export_id, join=["project", "storage"])
    if output == utils.OutputFormat.yaml:
        utils.autopager(utils.format_yaml(exp))
    else:
        utils.autopager(utils.format_json(exp))
    raise Exit(code=1 if fail and exp.status2 == "failed" else 0)


def list_(
    filters: t.Optional[t.List[str]] = Option(
        None,
        "--filter",
        metavar="EXPR",
        help="Filter exports using expressions",
    ),
    after_id: t.Optional[str] = Option(
        None,
        metavar="ID",
        help="Page token to show results after",
    ),
    limit: int = Option(
        25,
        metavar="INT",
        help="Page limit",
    ),
    all_: bool = Option(
        False,
        "--all",
        show_default=False,
        help="Display previous runs of scheduled exports",
    ),
    output: utils.OutputFormat = utils.output_arg,
) -> None:
    """List exports.

    Examples:
    fw-beta exports list --filter status=running
    """
    params: dict = {"limit": limit, "join": ["project", "storage"]}
    if filters:  # pragma: no cover
        params["filter"] = ",".join(validate_filters(filters))
    if after_id:  # pragma: no cover
        params["after_id"] = after_id
    if all_:  # pragma: no cover
        params["all"] = True
    try:
        exports = get_state().fw.get("/xfer/exports", params=params)
    except ClientError as exc:  # pragma: no cover
        # older version of xfer does not support join on project and storage
        if exc.status_code == HTTPStatus.UNPROCESSABLE_ENTITY:
            del params["join"]
            exports = get_state().fw.get("/xfer/exports", params=params)
        else:
            raise
    if output == utils.OutputFormat.text:
        rprint(format_page(exports))
    elif output == utils.OutputFormat.yaml:  # pragma: no cover
        utils.autopager(utils.format_yaml(exports))
    else:  # pragma: no cover
        utils.autopager(utils.format_json(exports))


def cancel(
    export_id: str = Argument(
        ...,
        metavar="EXPORT",
        help="Export ID to cancel",
    ),
    wait: bool = wait_opt,
    output: utils.OutputFormat = utils.output_arg,
) -> None:
    """Cancel an export by ID.

    Examples:
    fw-beta export cancel <ID>
    """
    wait = True if wait is None else wait  # default wait on cancel
    try:
        exp = get_state().fw.post(f"/xfer/exports/{export_id}/cancel")
    except ClientError as exc:  # pragma: no cover
        msg = exc.response.json()["message"]
        if msg.startswith("Cannot cancel"):
            raise Error(msg) from None
        raise
    get(exp["_id"], wait=wait, output=output)


def rerun(
    export_id: str = Argument(
        ...,
        metavar="EXPORT",
        help="Export ID to re-run",
    ),
    wait: bool = wait_opt,
    output: utils.OutputFormat = utils.output_arg,
) -> None:
    """Rerun an export by ID.

    Examples:
    fw-beta export rerun <ID>
    """
    wait = True if wait is None else wait  # default wait on rerun
    try:
        exp = get_state().fw.post(f"/xfer/exports/{export_id}/rerun")
    except ClientError as exc:  # pragma: no cover
        msg = exc.response.json()["message"]
        if msg.startswith("Cannot re-run"):
            raise Error(msg) from None
        raise
    get(exp["_id"], wait=wait, output=output)


def create_schedule(  # noqa: PLR0913
    project: str = project_opt,
    storage: str = storage_opt,
    snapshot: t.Optional[str] = snapshot_opt,
    label: t.Optional[str] = label_opt,
    description: t.Optional[str] = description_opt,
    level: ExportLevel = level_opt,
    include: t.List[str] = include_opt,
    exclude: t.List[str] = exclude_opt,
    path: t.Optional[str] = path_opt,
    unzip: bool = unzip_opt,
    unzip_path: UnzipPath = unzip_path_opt,
    metadata: bool = metadata_opt,
    rules_file: t.Optional[str] = rules_file_opt,
    rules: t.List[str] = rules_opt,
    overwrite_existing: Overwrite = overwrite_existing_opt,
    delete_extra: bool = delete_extra_opt,
    dry_run: bool = dry_run_opt,
    limit: t.Optional[int] = limit_opt,
    fail_fast: t.Optional[str] = fail_fast_opt,
    ignore_conflicts: bool = ignore_conflicts_opt,
    storage_override: t.Optional[str] = storage_override_opt,
    cron: t.Optional[str] = schedules.cron_opt,
    start: t.Optional[str] = schedules.start_opt,
    end: t.Optional[str] = schedules.end_opt,
    output: utils.OutputFormat = utils.output_arg,
) -> None:
    """Export data from a project via the connector service."""
    if not label:
        label = "Scheduled export - created via CLI"
    operation = get_export_payload(
        project=project,
        storage=storage,
        snapshot=snapshot,
        label=label,
        description=description,
        level=level,
        include=include,
        exclude=exclude,
        path=path,
        unzip=unzip,
        unzip_path=unzip_path,
        metadata=metadata,
        rules_file=rules_file,
        rules=rules,
        overwrite_existing=overwrite_existing,
        delete_extra=delete_extra,
        dry_run=dry_run,
        limit=limit,
        fail_fast=fail_fast,
        ignore_conflicts=ignore_conflicts,
        storage_override=storage_override,
    )
    operation["type"] = "export"
    schedules.create_schedule(cron, start, end, operation, output)


def get_schedule(
    schedule_id: str = schedules.schedule_id_get_opt,
    output: utils.OutputFormat = utils.output_arg,
) -> None:
    """Get export schedule."""
    schedules.get_schedule(schedule_id, "export", output)


def list_schedules(
    filters: t.Optional[t.List[str]] = schedules.filters_opt,
    after_id: t.Optional[str] = schedules.after_id_opt,
    limit: int = schedules.limit_opt,
    all_: bool = schedules.all_opt,
    output: utils.OutputFormat = utils.output_arg,
) -> None:
    """List export schedules."""
    filters = filters or []
    filters.append("operation.type==export")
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
    """Update a scheduled export by ID."""
    fw = get_state().fw
    schedule = fw.get(f"/xfer/schedules/{schedule_id}")
    if (op_type := schedule.operation.type) != "export":
        raise Error(f"Unexpected schedule operation type: {op_type}")
    schedules.update_schedule(schedule_id, cron, start, end, output)


def cancel_schedule(
    schedule_id: str = schedules.schedule_id_cancel_arg,
    output: utils.OutputFormat = utils.output_arg,
):
    """Cancel a scheduled export by ID."""
    fw = get_state().fw
    schedule = fw.get(f"/xfer/schedules/{schedule_id}")
    if (op_type := schedule.operation.type) != "export":
        raise Error(f"Unexpected schedule operation type: {op_type}")
    schedules.cancel_schedule(schedule_id, output)


# HELPERS


def get_export_payload(**kwargs) -> dict:
    """Return export creation payload from CLI args w/ project lookup."""
    if (limit := kwargs.get("limit")) is not None and limit <= 0:
        # TODO consider requiring>0/ignoring=0 via model (if given)
        raise Error("Positive integer expected for --limit")  # pragma: no cover
    if project := kwargs.pop("project", None):
        project = utils.lookup_project_id(project)
    if storage := kwargs.pop("storage", None):
        try:
            storage_type = storages.get_storage(storage)["config"]["type"]
        except ClientError as exc:  # pragma: no cover
            msg = exc.response.json()["message"]
            to_replace = "imports_manage or exports_manage"
            if msg.startswith(to_replace):
                new_msg = msg.replace(to_replace, "exports_manage")
                raise Error(new_msg) from None
            raise
    override_dict: t.Optional[dict] = None
    if storage_override := kwargs.pop("storage_override", None):
        override_dict = utils.load_storage_override(storage_type, storage_override)
    if not (label := kwargs.pop("label", None)):
        timestamp = datetime.now(tz=UTC).strftime("%Y-%m-%d %H:%M:%S")
        # TODO brainstorm session w/ PO to design default labels
        label = f"Export via CLI from {timestamp}"
    rule_0 = {
        "level": kwargs.pop("level", None),
        "include": kwargs.pop("include", []),
        "exclude": kwargs.pop("exclude", []),
        "path": kwargs.pop("path", None),
        "unzip": kwargs.pop("unzip", None),
        "unzip_path": kwargs.pop("unzip_path", None),
        "metadata": kwargs.pop("metadata", None),
    }
    rule_0 = {k: v for k, v in rule_0.items() if v not in (None, [])}
    rules = [utils.load_model(ExportRule, rule) for rule in kwargs.pop("rules", [])]
    if rules_file := kwargs.pop("rules_file", ""):
        with open(rules_file) as file:  # pragma: no cover
            rules = [ExportRule(**rule) for rule in yaml.safe_load(file)]
    if rules_file and rule_0:  # pragma: no cover
        opts = ["--" + key.rstrip("s") for key in sorted(rule_0)]
        raise Error(f"Cannot use --rules-file with {', '.join(opts)}")
    # NOTE xfer only allows omitting and defaulting rules in 20.3
    # keep sending the default rule for backwards compat for ~3-6 releases
    if not rule_0 and not rules:  # pragma: no cover
        rule_0 = {"level": "acquisition"}
    if rule_0:
        rules.insert(0, ExportRule(**rule_0))
    export_payload = ExportCreate(
        label=label,
        refs={
            "project": project,
            "storage": storage,
            "snapshot": kwargs.pop("snapshot", None),
            "blob_session": kwargs.pop("blob_session", None),
        },
        rules=rules,
        storage_override=override_dict,
        **kwargs,
    )
    return export_payload.model_dump(exclude_none=True)


def get_export(export_id: str, **params) -> AttrDict:
    """Get an export."""
    try:
        return get_state().fw.get(f"/xfer/exports/{export_id}", params=params)
    except NotFound as exc:
        raise Error(exc.json()["message"]) from None


def show_export_progress(
    export_id: str,
    wait: bool = False,
    console: Console = None,
    downloader: "LocalFileDownloader" = None,
) -> None:
    """Display and or wait progress of an export."""
    exp = get_export(export_id, join=["project", "storage"])
    src = f"fw://{exp.project.parents.group}/{exp.project.label}"
    # TODO drop compat after 3 umbrella minors (now = 20.2)
    dst = exp.get("storage_url") or exp.get("storage", {}).get("url", "-")

    def get_progress():
        return get_state().fw.get(f"/xfer/exports/{export_id}/progress2")

    def format_lines(progress):
        yield format_status(export_id, src, dst, progress, wait)
        yield from format_progress(progress, show_pbar=wait, downloader=downloader)

    prg = get_progress()
    group = Group(*format_lines(prg))
    with Live(group, refresh_per_second=10, console=console) as live:

        def update():
            nonlocal prg
            prg = get_progress()
            live.update(Group(*format_lines(prg)), refresh=True)
            if downloader:
                downloader.raise_for_error()
            if downloader and get_status(prg) in ["cancelling", "cancelled", "failed"]:
                downloader.stop()  # pragma: no cover

        try:
            while (wait and not is_final(prg)) or getattr(downloader, "running", False):
                update()
                time.sleep(state.LIVE_REFRESH_INTERVAL)
            update()
        except Exception as exc:
            if downloader:
                # TODO consider including used --profile in the command
                cancel_cmd = f"fw-beta export cancel {export_id}"
                msg = f"Exception while downloading files:\n{format_exc(exc)}\n\n"
                # TODO add resume
                if not is_final(prg):  # pragma: no cover
                    msg += f"To cancel the export:\n> {cancel_cmd}"
                raise Error(msg)
            raise  # pragma: no cover

    if get_status(prg) == "failed":
        status_msg = prg.get("status_reason") or "Unknown error"
        report_cmd = f"fw-beta export get {export_id} --report=csv"
        raise Error(f"{status_msg}\n> {report_cmd}")


def format_status(
    export_id: str, src: str, dst: str, progress: AttrDict, wait: bool
) -> Group:
    """Format status and source/destination lines."""
    id_line = Text.assemble(("ID", "bold"), (f" {export_id}", "cyan"))
    cols: t.Any = [id_line]
    # show spinner if status is not final
    if wait and not is_final(progress):  # pragma: no cover
        cols.append(Spinner("dots"))
    else:
        cols.append(" ")
    # show status
    cols.append(s.status(get_status(progress), has_failed(progress)))
    if progress.get("elapsed_time"):
        cols.append(f" {hrtime(progress.elapsed_time)}")
    if progress.get("stage"):
        cols.append(f"- {progress.stage.replace('_', ' ')} ...")
    grid = Table.grid(padding=(0, 1))
    grid.add_row(*cols)
    return Group(
        grid,
        Text.assemble(("Project", "bold"), f" {src}"),
        Text.assemble(("Storage", "bold"), f" {dst}"),
    )


def format_progress(
    progress: AttrDict,
    show_pbar: bool = False,
    downloader: t.Optional["LocalFileDownloader"] = None,
) -> t.Iterable[Table]:
    """Format line with progress bar."""
    totals = progress.get("totals", {})
    cols: t.Any = []
    df, db = totals.get("discovered_files") or 0, totals.get("discovered_bytes") or 0
    ff, fb = totals.get("failed_files") or 0, totals.get("failed_bytes") or 0
    sf, sb = totals.get("skipped_files") or 0, totals.get("skipped_bytes") or 0
    cf, cb = totals.get("created_files") or 0, totals.get("created_bytes") or 0
    rf, rb = totals.get("replaced_files") or 0, totals.get("replaced_bytes") or 0
    tr_f = cf + rf
    tr_b = cb + rb
    pf, pb = totals.get("processed_files") or 0, totals.get("processed_bytes") or 0
    # show progress bar
    if show_pbar:  # pragma: no cover
        pulse = progress.get("stage") in ["waiting_for_snapshot", "scanning_snapshot"]
        pbar = utils.MultiColorProgressBar(
            width=50,
            completed=tr_b,
            failed=fb,
            skipped=sb,
            total=(db or 1),
            pulse=pulse,
        )
        cols = [s.bold(f"{'Export':<8}")]
        cols.append(pbar)
        # show percentage
        if not pulse:
            percentage = f"{math.ceil(pf / df * 100) if pf and df else 0}%"
            cols.append(f"{percentage:>4}")
        else:
            cols.append("    ")
        # show speed if available
        if (
            progress.get("current_speed")
            and progress.current_speed.get("bytes_per_sec") is not None
        ):
            cols.append(f"{hrsize(progress.current_speed.bytes_per_sec)}/s")
        grid = Table.grid(padding=(0, 1))
        grid.add_row(*cols)
        yield grid
        if downloader:
            yield from downloader.render()
    # progress stats
    cols.clear()
    grid = Table.grid(padding=(0, 1))
    add_row = grid.add_row
    if df and db:
        add_row(s.bold("Discovered"), f"{q(df, 'file'):>15}", f"{hrsize(db):>10}")
    if pf and pb:
        add_row(s.bold("Processed"), f"{q(pf, 'file'):>15}", f"{hrsize(pb):>10}")
    if sf and sb:
        add_row(s.bold("Skipped"), f"{q(sf, 'file'):>15}", f"{hrsize(sb):>10}")
    if tr_f or tr_b:
        add_row(s.green("Transferred"), f"{q(tr_f, 'file'):>15}", f"{hrsize(tr_b):>10}")
    if ff or fb:
        add_row(s.red("Failed"), f"{q(ff, 'file'):>15}", f"{hrsize(fb):>10}")
    if grid.rows:
        yield grid


def format_page(page: dict) -> t.Union[Text, Table]:
    """Format list of exports page as text."""
    if not page["results"]:
        return Text("Nothing to show")
    cols = [
        Column("ID", max_width=24),
        Column("Status", max_width=22),
        Column("Elapsed", max_width=8),
        Column("Completed", max_width=12),
        Column("Source", max_width=35, no_wrap=True),
        Column("Destination", max_width=35, no_wrap=True),
    ]
    table = Table(*cols, box=None, padding=(0, 2, 0, 0))
    for exp in page["results"]:
        cells = []
        cells.append(s.cyan(exp["_id"]))
        cells.append(s.status(get_status(exp), has_failed(exp)))
        total_time, completed = exp.get("total_time"), exp.get("completed")
        cells.append(hrtime(total_time) if total_time else "-")
        c_ago = None
        if completed:
            c_ago = (get_datetime() - get_datetime(completed)).total_seconds()
        cells.append(f"{hrtime(c_ago)} ago" if c_ago else "-")
        prj = exp.get("project")
        cells.append(f"fw://{prj['parents']['group']}/{prj['label']}" if prj else "-")
        # TODO drop compat after 3 umbrella minors (now = 20.2)
        dst = exp.get("storage_url") or exp.get("storage", {}).get("url", "-")
        cells.append(dst)
        table.add_row(*cells)
    return table


class LocalFileDownloader(Thread):
    """Local file downloader thread."""

    def __init__(self, exp: AttrDict, blob_session: AttrDict, dst_dir: Path) -> None:
        """Initiate the local file downloader thread instance."""
        super().__init__(daemon=True)
        self.exp = exp
        self.blob_session = blob_session
        self.dst_dir = dst_dir
        self.running = False
        self.queue = asyncio.Queue()
        self.totals = DownloadTotals(timestamp=get_datetime())
        self.exception = None
        self.loop = asyncio.new_event_loop()

    def run(self) -> None:
        """Run the downloader."""
        self.running = True
        asyncio.set_event_loop(self.loop)
        try:
            self.loop.run_until_complete(self._run())
        except asyncio.CancelledError:  # pragma: no cover
            self.running = False
        except (Exception, ExceptionGroup) as exc:  # pragma: no cover
            suppressed_error = False
            if isinstance(exc, SUPPRESSED_ERRORS):
                suppressed_error = True
            elif hasattr(exc, "exceptions"):
                for subexc in exc.exceptions:
                    if isinstance(subexc, SUPPRESSED_ERRORS):
                        suppressed_error = True
                        break
            if suppressed_error:
                try:
                    status = get_status(get_export(self.exp["_id"]))
                    if status == "failed":
                        self.exception = None
                        self.running = False
                        return  # return early if import fails; let progress display failure reason
                except Exception:
                    pass
            msg = "Unexpected download error"
            log.exception(msg)
            self.exception = exc
        finally:
            self.loop.close()
        self.running = False

    async def _run(self):
        """Run the downloader main loop."""
        async with asyncio.TaskGroup() as tg:
            tg.create_task(self._iter_blobs())
            tg.create_task(self._download_files())

    async def _iter_blobs(self):
        """Iter files in the source directory."""
        self.scanning = True
        fw = get_state().fw
        last_seq_no, prev_seq_no, after_id = None, 0, {}

        async def iter_blobs(last_seq_no: int):
            params = {
                "filter": [f"blob_session_id={self.blob_session._id}"],
                "sort": "seq_no:asc" if last_seq_no else "path:asc",
                "limit": 100,
            }
            if last_seq_no:  # pragma: no cover
                params["filter"].append(f"seq_no<={last_seq_no}")
            url, total = "/xfer/blobs", 0
            while (page := await fw.aget(url, params=params | after_id)).results:
                for blob in page.results:
                    self.totals.inc(total_files=1, total_bytes=blob.size)
                    self.queue.put_nowait(blob)
                after_id["after_id"], total = (
                    page.results[-1]._id,
                    total + len(page.results),
                )
                if total >= page.total:
                    break

        url = f"/xfer/blob-sessions/{self.blob_session._id}"
        # monitor the blob session for new blobs until it's closed
        while (bs := await fw.aget(url)).open:  # pragma: no cover
            if (last_seq_no := bs.get("last_seq_no", 0)) == prev_seq_no:
                await asyncio.sleep(state.LIVE_REFRESH_INTERVAL)
                continue
            await iter_blobs(last_seq_no)
            prev_seq_no = last_seq_no
        # fetch any remaining blobs after the session is closed
        last_seq_no = bs.get("last_seq_no", 0)
        if not last_seq_no or prev_seq_no < last_seq_no:
            await iter_blobs(last_seq_no)
        await self.queue.put(DONE)
        self.scanning = False

    async def _download_files(self):
        """Download files added to the queue."""
        tasks = []
        try:
            files_semaphore = asyncio.Semaphore(state.CONCURRENT_FILE_DOWNLOADS)
            while self.scanning or not self.queue.empty():
                await asyncio.gather(*[t for t in tasks if t.done()])
                try:
                    file = await asyncio.wait_for(self.queue.get(), 1)
                except TimeoutError:  # pragma: no cover
                    continue
                if file is DONE:
                    break
                await files_semaphore.acquire()
                task = asyncio.create_task(self._download_file(file))
                task.add_done_callback(lambda _: files_semaphore.release())
                tasks.append(task)
            await asyncio.gather(*tasks)
        except asyncio.CancelledError:  # pragma: no cover
            for task in tasks:
                task.cancel()
            await asyncio.wait(tasks)
            raise

    async def _download_file(self, file):
        """Download a single file."""
        dst_file = self.dst_dir / file.path
        dst_file.parent.mkdir(parents=True, exist_ok=True)
        dst_stat = dst_file.stat() if dst_file.exists() else None
        if dst_stat and dst_stat.st_size == file.size:  # pragma: no cover
            log.debug(f"File already exists: {dst_file}")
            self.totals.inc(completed_files=1, completed_bytes=file.size)
            return
        fw = get_state().fw
        download = await fw.apost(f"/xfer/blobs/{file._id}/download")
        remaining_bytes = file.size
        url, headers = download.download_url, {"Authorization": None}
        async with fw.astream("GET", url, headers=headers) as resp:
            dst_file = self.dst_dir / file.path
            dst_file.parent.mkdir(parents=True, exist_ok=True)
            async with aiofiles.open(dst_file, "wb") as wf:
                async for chunk in resp.aiter_bytes():
                    await wf.write(chunk)
                    self.totals.inc(completed_bytes=min(remaining_bytes, len(chunk)))
                    remaining_bytes = max(0, remaining_bytes - len(chunk))
        self.totals.inc(completed_files=1)

    def render(self):
        """Return a progress bar for the download."""
        cols: t.Any = [s.bold("Download")]
        if not (self.scanning or self.totals.total_files):
            return  # pragma: no cover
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
        if not self.scanning:
            percentage = f"{math.ceil(cf / tf * 100) if cf and tf else 0}%"
            cols.append(f"{percentage:>4}")
        else:
            cols.append("    ")
        # show speed if available
        current_speed = self.totals.current_speed
        if self.running and current_speed:  # pragma: no cover
            bytes_per_sec = current_speed.bytes_per_sec
            if bytes_per_sec is not None:
                speed = f"{hrsize(bytes_per_sec)}/s"
                cols.append(f"{speed:>6}")
        grid = Table.grid(padding=(0, 1))
        grid.add_row(*cols)
        yield grid

    def raise_for_error(self):
        """Raise if an exception occurred."""
        if self.exception:  # pragma: no cover
            raise self.exception

    def stop(self):
        """Stop the downloader."""
        if self.loop.is_closed():
            return
        for task in asyncio.all_tasks(self.loop):  # pragma: no cover
            task.cancel()

    def join(self, timeout: t.Optional[float] = None):
        """Wait until the thread terminates."""
        super().join(timeout)


@dataclass
class DownloadSpeed:
    """Download speed metrics."""

    files_per_sec: float
    bytes_per_sec: float


class DownloadTotalsDelta:
    """Delta of two download totals samples."""

    def __init__(self, t0: "DownloadTotals", t1: "DownloadTotals") -> None:
        """Init differential object from two DownloadTotals samples."""
        t0, t1 = sorted([t0, t1], key=lambda t: t.timestamp)
        self.t0, self.t1 = t0, t1
        self.elapsed_time = (t1.timestamp - t0.timestamp).total_seconds()
        self.completed_files = t1.completed_files - t0.completed_files
        self.completed_bytes = t1.completed_bytes - t0.completed_bytes

    @property
    def speed(self) -> DownloadSpeed | None:
        """Return file and byte processing speed between the two samples."""
        if not self.elapsed_time:
            return None  # pragma: no cover
        return DownloadSpeed(
            files_per_sec=self.completed_files / self.elapsed_time,
            bytes_per_sec=self.completed_bytes / self.elapsed_time,
        )


@dataclass
class DownloadTotals:
    """Download totals metrics."""

    timestamp: datetime
    total_files: int = 0
    total_bytes: int = 0
    completed_files: int = 0
    completed_bytes: int = 0

    _prev: t.Optional["DownloadTotals"] = None

    @property
    def remaining_files(self) -> int:  # pragma: no cover
        """Return the remaining files to download."""
        return self.total_files - self.completed_files

    @property
    def remaining_bytes(self) -> int:  # pragma: no cover
        """Return the remaining bytes to download."""
        return self.total_bytes - self.completed_bytes

    def inc(self, *, prev: bool = True, **kwargs):
        """Increment the download totals."""
        delta = timedelta(seconds=5)
        if prev and (not self._prev or self._prev.timestamp - self.timestamp > delta):
            self._prev = deepcopy(self)
        self.timestamp = get_datetime()
        for k, v in kwargs.items():
            setattr(self, k, getattr(self, k) + v)

    @property
    def current_speed(self) -> t.Optional[DownloadSpeed]:
        """Return the current download speed."""
        if not self._prev:  # pragma: no cover
            return None
        return (self - self._prev).speed

    def __sub__(self, other: "DownloadTotals") -> DownloadTotalsDelta:
        """Return the delta between two download totals samples."""
        return DownloadTotalsDelta(self, other)
