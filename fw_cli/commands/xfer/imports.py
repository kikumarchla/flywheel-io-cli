"""Import data from a storage to FW."""

import enum
import gzip
import json
import logging
import math
import re
import shutil
import time
import typing as t
from collections import defaultdict, deque
from datetime import UTC, datetime
from functools import partial
from threading import Thread

from fw_client import ClientError, NotFound
from fw_meta.imports import ImportLevel, ImportRule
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
from typer import Argument, BadParameter, Context, Option
from typer.models import OptionInfo

from ... import styles as s
from ...exceptions import Error
from ...state import get_state
from .. import utils
from . import schedules, storages

log = logging.getLogger(__name__)
filt_str = rf"files matching filter {s.cyan('FILT')}  \[multi allowed]"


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


class ReportFormat(enum.StrEnum):
    """Available import report formats."""

    jsonl = "jsonl"
    csv = "csv"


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
    if value is not None and not re.match(r"[1-9]\d*%?", value):
        raise BadParameter("Invalid number/percent")
    return value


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
    hidden=True,
)
overrides_opt: t.List[str] = Option(
    None,
    "--override",
    metavar="DST=VAL",
    help=r"Metadata manual overrides  \[multi allowed]",
    hidden=True,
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
    # TODO TBD this is too long right now
    "--malware-scan/--no-malware-scan",
    help="Run ClamAV on files before letting into the system",
)
tree_opt = Option(
    False,
    "--tree",
    is_eager=True,
    help="Display last import items in a hierarchy",
)

wait_opt = Option(
    None,
    "--wait/--no-wait",
    is_eager=True,
    help="Wait for the import to finish before exit",
)


def run(  # noqa: PLR0913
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
    rules: t.List[str] = rules_opt,
    conflict_strategy: t.Optional[ConflictStrategy] = conflict_strategy_opt,
    dry_run: bool = dry_run_opt,
    limit: t.Optional[int] = limit_opt,
    fail_fast: t.Optional[str] = fail_fast_opt,
    missing_meta: MissingMeta = missing_meta_opt,
    storage_override: t.Optional[str] = storage_override_opt,
    uid_scope: t.Optional[UIDScope] = uid_scope_opt,
    malware_scan: t.Optional[bool] = malware_scan_opt,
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
    wait = True if wait is None else wait  # default wait on run
    payload = get_import_payload(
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

    get(imp["_id"], tree=tree, wait=wait, output=output)


def get(  # noqa PLR0913
    import_id: str = Argument(
        ...,
        metavar="IMPORT",
        help="Import ID to show the details for",
    ),
    tree: bool = tree_opt,
    wait: bool = wait_opt,
    report: t.Optional[ReportFormat] = Option(
        None,
        "--report",
        metavar="FMT",
        help=r"Print import report in the given format \[jsonl|csv]",
    ),
    logs: t.Optional[str] = Option(
        None,
        "--logs",
        metavar="FILE",
        help="Download finished import logs to a file (deprecated)",
    ),
    output: utils.OutputFormat = utils.output_arg,
) -> None:
    """Get import by ID.

    Examples:
    fw-beta import get <IMPORT>
    """
    fw = get_state().fw
    imp = get_import(import_id)
    finished = is_final(imp.status)
    report = resolve_typer_option_default(report)
    logs = resolve_typer_option_default(logs)
    if report and not finished:
        rprint("Reports are only available after completion")
        return
    # compat: return the old logs if the new report is not available yet
    if report and "report" not in imp["refs"]:
        report, logs = None, "-"  # pragma: no cover
    if report:
        report_url = f"/xfer/imports/{import_id}/report?format={report.value}"
        while not (url := fw.get(report_url).url):
            # TODO stderr spinner / notification when generating large CSV
            time.sleep(1)
        with fw.get(url, stream=True) as resp, gzip.open(resp.raw, "rt") as rf:
            for line in rf:
                print(line, end="")
        return
    if logs:  # pragma: no cover
        if finished:
            url = fw.get(f"/xfer/imports/{import_id}/logs").url
            response = fw.get(url, stream=True)
            logs = "/dev/stdout" if logs == "-" else logs
            with gzip.open(response.raw) as rf, open(logs, "wb") as wf:
                shutil.copyfileobj(rf, wf)
            if logs != "/dev/stdout":
                rprint(f"Import logs downloaded to {logs}")
        else:
            rprint("Import logs only available after completion")
        return
    wait = False if wait is None else wait  # default no-wait on get
    show = partial(show_import_progress, import_id, tree=tree, wait=wait)
    if output == utils.OutputFormat.text:
        show()
        return
    if wait and not finished:  # pragma: no cover
        stderr_console = Console(stderr=True)
        show(console=stderr_console)
    imp = get_import(import_id, join=["project", "storage"])
    if output == utils.OutputFormat.yaml:
        utils.autopager(utils.format_yaml(imp))
    else:
        utils.autopager(utils.format_json(imp))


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
    params: dict = {"limit": limit, "join": ["project", "storage"]}
    if filters:  # pragma: no cover
        params["filter"] = ",".join(filters)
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


def get_default_label():
    """Get default import label."""
    timestamp = datetime.now(tz=UTC).strftime("%m/%d/%Y %H:%M:%S")
    # TODO brainstorm session w/ PO to design default labels
    return f"Import via CLI from {timestamp}"


class Refs(BaseModel):
    """Import references."""

    project: str
    storage: str


PartialField: t.Any = partial(partial, Field)
StorageOverride = PartialField(discriminator="type")


class ImportCreate(BaseModel):
    """Import create / POST payload schema."""

    label: str = Field(default_factory=get_default_label)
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


def resolve_typer_option_default(value):
    """Return the resolved typer option default unless set otherwise."""
    return value.default if isinstance(value, OptionInfo) else value


def has_api_endpoint(endpoint: str) -> bool:
    """Return True if the HTTP API response status is other than NotFound."""
    return get_state().fw.head(endpoint, raw=True).status_code != 404


def get_import(import_id: str, **params) -> AttrDict:
    """Get an import."""
    try:
        return get_state().fw.get(f"/xfer/imports/{import_id}", params=params)
    except NotFound as exc:
        raise Error(exc.json()["message"]) from None


def get_import_payload(project: str, storage: str, **kwargs) -> dict:
    """Return ImportCreate model instance."""
    project_id = utils.lookup_project_id(project)
    storage_type = storages.get_storage(storage)["config"]["type"]
    override_dict: t.Optional[dict] = None
    if storage_override := kwargs.pop("storage_override", None):
        override_dict = utils.load_storage_override(storage_type, storage_override)
    first_rule = {
        "level": kwargs.pop("level", None),
        "include": kwargs.pop("include", []),
        "exclude": kwargs.pop("exclude", []),
        "type": kwargs.pop("type", None),
        "zip": kwargs.pop("zip", None),
        "mappings": kwargs.pop("mappings", []),
        "defaults": kwargs.pop("defaults", []),
        "overrides": kwargs.pop("overrides", []),
    }
    rules = [utils.load_model(ImportRule, rule) for rule in kwargs.pop("rules", [])]
    if first_rule := {k: v for k, v in first_rule.items() if v}:
        rules.insert(0, first_rule)
    imp = ImportCreate(
        refs={"project": project_id, "storage": storage},
        rules=rules or None,
        storage_override=override_dict,
        **{k: v for k, v in kwargs.items() if v is not None},
    )
    return imp.model_dump(mode="json", exclude_none=True)


def is_final(status: t.Optional[str]) -> bool:
    """Return True IFF the given status is terminal."""
    return status in {"success", "skipped", "failed", "canceled"}  # pragma: no cover


def show_import_progress(
    import_id: str,
    tree: bool = False,
    wait: bool = False,
    console: Console = None,
) -> None:
    """Display import progress and optionally wait and live-update until completion."""
    imp = get_import(import_id, join=["project", "storage"])
    prj = imp.project
    dst = f"fw://{prj.parents.group}/{prj.label}"
    src = imp.get("storage", {}).get("url", "-")

    progress_stream = ProgressStream(import_id, tree, wait)
    progress_stream.start()
    progress = next(progress_stream)

    def render(progress):
        yield format_status(import_id, src, dst, progress, wait)
        yield from format_progress(progress, show_pbar=wait)
        if tree:  # pragma: no cover
            yield from format_tree(dst, progress)
        elif wait:
            yield from format_lines(progress)

    group = Group(*render(progress))
    with Live(group, refresh_per_second=10, console=console) as live:
        while wait and not is_final(progress.get("status")):  # pragma: no cover
            time.sleep(1)
            progress = next(progress_stream)
            live.update(Group(*render(progress)), refresh=True)
        progress_stream.join()
        progress = next(progress_stream)
        live.update(Group(*render(progress)), refresh=True)
    if progress.get("status") == "failed":
        status_msg = progress.get("status_reason") or "Unknown error"
        report_cmd = f"fw-beta import get {import_id} --report=csv"
        raise Error(f"{status_msg.replace('logs', 'report')}\n" f"> {report_cmd}")


def format_status(
    import_id: str, src: str, dst: str, progress: "Progress2", wait: bool
) -> Group:
    """Format status and source/destination lines."""
    id_line = Text.assemble(("Import", "bold"), (f" {import_id}", "cyan"))
    cols: t.Any = [id_line]
    # show spinner if status is not final
    if wait and not is_final(progress.get("status")):  # pragma: no cover
        cols.append(Spinner("dots"))
    else:
        cols.append(" ")
    # show status
    cols.append(s.status(progress.get("status", "")))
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
) -> t.Iterable[Table]:
    """Format progress information."""
    cols: t.Any = []
    totals: dict[str, int] = defaultdict(int)
    totals.update(progress.get("totals", {}))
    df, db = totals["discovered_files"], totals["discovered_bytes"]
    pf, pb = totals["processed_files"], totals["processed_bytes"]
    cf, cb = totals["success_files"], totals["success_bytes"]
    sf, sb = totals["skipped_files"], totals["skipped_bytes"]
    rf, rb = totals["review_files"], totals["review_bytes"]
    ff, fb = totals["failed_files"], totals["failed_bytes"]
    # show progress bar
    if show_pbar:
        pbar = utils.MultiColorProgressBar(
            width=50,
            completed=cf or 0,
            skipped=sf or 0,
            failed=ff or 0,
            review=rf or 0,
            total=df or 1,
        )
        cols.append(pbar)
        # show percentage
        percentage = f"{math.ceil(pf / df * 100) if pf and df else 0}%"
        cols.append(f"{percentage:>4}")
        # show speed if available
        current_speed = progress.get("current_speed") or {}
        bytes_per_sec = current_speed.get("bytes_per_sec")
        if bytes_per_sec is not None:  # pragma: no cover
            cols.append(f"{hrsize(bytes_per_sec)}/s")
        grid = Table.grid(padding=(0, 1))
        grid.add_row(*cols)
        yield grid
    # progress stats
    cols.clear()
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
        status, dst_stat = item.get("status"), item.get("dst_stat", {})
        if not is_final(status) or not dst_stat:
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
        Column("ID", max_width=24),
        Column("Status", max_width=22),
        Column("Elapsed", max_width=8),
        Column("Completed", max_width=12),
        Column("Source", max_width=35, no_wrap=True),
        Column("Destination", max_width=35, no_wrap=True),
    ]
    table = Table(*cols, box=None, padding=(0, 2, 0, 0))
    for imp in page["results"]:
        cells = []
        cells.append(s.cyan(imp["_id"]))
        cells.append(s.status(imp["status"]))
        cells.append(hrtime(imp["total_time"]))
        c_ago = None
        if completed := imp.get("completed"):
            c_ago = (get_datetime() - get_datetime(completed)).total_seconds()
        cells.append(f"{hrtime(c_ago)} ago" if c_ago else "-")
        cells.append(imp.get("storage", {}).get("url", "-"))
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

    def set_stats(self, stats: dict) -> None:
        """Apply updates from an xfer stats model."""
        self.pop("stage", None)
        for old_key, new_key in self.compat_map.items():
            node = self
            while "." in new_key:
                prefix, new_key = new_key.split(".", maxsplit=1)
                node = node.setdefault(prefix, {})
            node[new_key] = stats.get(old_key)

    compat_map = {
        "status": "status",
        "status_reason": "status_reason",
        "stage": "stage",
        "total_time": "elapsed_time",
        "total_files": "totals.discovered_files",
        "total_bytes": "totals.discovered_bytes",
        "completed_files": "totals.success_files",
        "completed_bytes": "totals.success_bytes",
        "skipped_files": "totals.skipped_files",
        "skipped_bytes": "totals.skipped_bytes",
        "failed_files": "totals.failed_files",
        "failed_bytes": "totals.failed_bytes",
        "processed_files": "totals.processed_files",
        "processed_bytes": "totals.processed_bytes",
        "files_per_sec": "current_speed.files_per_sec",
        "bytes_per_sec": "current_speed.bytes_per_sec",
    }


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
        self.compat = not has_api_endpoint(f"{self.url}/progress2/sse")
        self.running = False

    def run(self) -> None:
        """Run progress streaming thread."""
        self.running = True
        url = f"{self.url}/progress2/sse?wait={self.wait}&tree={self.tree}"
        if self.compat:
            url = f"{self.url}/events?wait={self.wait}"
        with self.fw.get(url, stream=True) as resp:
            for event in resp.iter_events():
                # TODO fix performance - capping items in xfer at 25 for now
                # NOTE w/ 100, the progress display lagged 2x behind actual
                # NOTE release new http client, try new chunksize or go jsonl
                if event.type == "progress":
                    prog = json.loads(event.data)
                    self.prog.set_progress(prog)
                if event.type == "item" and self.compat:  # pragma: no cover
                    item = json.loads(event.data)
                    self.prog["items"].append(item)
                if not self.running:  # pragma: no cover
                    break
            self.running = False

    def join(self, timeout: t.Optional[float] = None) -> None:
        """Set the running flag to false and wait until the thread terminates."""
        self.running = False
        super().join(timeout)

    def __next__(self) -> Progress2:
        """Return progress totals and items since the last call."""
        if self.compat:
            self.prog.set_stats(self.fw.get(f"{self.url}/stats"))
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
