"""Import data from a storage to FW."""

import enum
import gzip
import json
import math
import re
import shutil
import time
import typing as t
from datetime import datetime
from functools import partial
from threading import Lock, Thread

from fw_client import ClientError
from fw_meta.imports import ImportRule
from fw_storage.config import ConfigOverride as StorageConfigOverride
from fw_utils import AttrDict, attrify, get_datetime, hrsize, hrtime
from fw_utils import quantify as q
from pydantic import BaseModel, Field, validator
from rich import print as rprint
from rich.console import Console, Group
from rich.live import Live
from rich.markup import escape
from rich.spinner import Spinner
from rich.table import Column, Table
from rich.text import Text
from rich.tree import Tree
from typer import Argument, Option
from yaml import safe_load

from .. import styles as s
from ..exceptions import Error
from ..patch import FWTyper
from ..state import get_state
from . import utils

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

filt_str = rf"files matching filter {s.cyan('FILT')}  \[multi allowed]"


class Overwrite(str, enum.Enum):
    """Existing file overwrite strategies."""

    never = "never"
    auto = "auto"
    always = "always"


class MissingMeta(str, enum.Enum):
    """Action to perform on missing metadata."""

    fail = "fail"
    skip = "skip"


def run(  # noqa: PLR0913
    project: str = Option(
        ...,
        "-p",
        "--project",
        metavar="PRJ",
        help="Flywheel project to import files to",
    ),
    storage: str = Option(
        ...,
        "-s",
        "--storage",
        metavar="ID",
        help="Storage to import files from",
    ),
    label: t.Optional[str] = Option(
        None,
        "--label",
        metavar="TXT",
        help=r"Label to assign to the import  [default: generated]",
    ),
    # TODO -c --container - rename level in xfer
    include: t.List[str] = Option(
        [],
        "-i",
        "--include",
        metavar="FILT",
        show_default=False,
        help=f"Include only {filt_str}",
    ),
    exclude: t.List[str] = Option(
        [],
        "-e",
        "--exclude",
        metavar="FILT",
        show_default=False,
        help=f"Exclude any {filt_str}",
    ),
    mappings: t.List[str] = Option(
        [],
        "-m",
        "--mapping",
        metavar="SRC=DST",
        help=r"Metadata mapping patterns  \[multi allowed]",
    ),
    defaults: t.List[str] = Option(
        None,
        "--default",
        metavar="DST=VAL",
        help=r"Metadata fallback defaults  \[multi allowed]",
    ),
    overrides: t.List[str] = Option(
        None,
        "--override",
        metavar="DST=VAL",
        help=r"Metadata manual overrides  \[multi allowed]",
    ),
    rules: t.List[str] = Option(
        [],
        "-r",
        "--rule",
        metavar="RULE",
        show_default=False,
        help=r"Additional import rules  \[inline YAML, multi allowed]",
    ),
    overwrite_existing: Overwrite = Option(
        Overwrite.auto,
        "--overwrite",
        metavar="WHEN",
        show_default=False,
        help=f"Overwrite existing files  [{s.cyan('auto')}|never|always]",
    ),
    dry_run: bool = Option(
        False,
        "--dry-run",
        show_default=False,
        help="Process files without actually transferring them",
    ),
    limit: t.Optional[int] = Option(
        None,
        "--limit",
        metavar="N",
        help="Stop processing after reaching a given file limit",
    ),
    fail_fast: t.Optional[str] = Option(
        None,
        "--fail-fast",
        metavar="N[%]",
        help="Stop processing after reaching a failure threshold",
    ),
    missing_meta: MissingMeta = Option(
        MissingMeta.fail,
        "--missing-meta",
        metavar="ACT",
        show_default=False,
        help=f"Fail or skip items with missing metadata [{s.cyan('fail')}|skip]",
    ),
    storage_override: t.Optional[str] = Option(
        None,
        "--storage-config",  # TODO consider renaming upstream
        metavar="CFG",
        help=r"Override default storage config \[inline YAML]",
    ),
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
        --mapping 'path={subject.label}/{session.label}/{acquisition.label}/{file.name}'
    """
    wait = True if wait is None else wait  # default wait on run
    import_payload = get_import_payload(
        project=project,
        storage=storage,
        label=label,
        include=include,
        exclude=exclude,
        mappings=mappings,
        defaults=defaults,
        overrides=overrides,
        rules=rules,
        overwrite_existing=overwrite_existing,
        dry_run=dry_run,
        limit=limit,
        fail_fast=fail_fast,
        missing_meta=missing_meta,
        storage_override=storage_override,
    )
    imp = get_state().fw.post("/xfer/imports", json=import_payload)
    get(imp["_id"], tree=tree, wait=wait, logs=None, output=output)


def get(
    import_id: str = Argument(
        ...,
        metavar="IMPORT",
        help="Import ID to show the details for",
    ),
    tree: bool = tree_opt,
    wait: bool = wait_opt,
    logs: t.Optional[str] = Option(
        None,
        "--logs",
        metavar="FILE",
        help="Download finished import logs to a file",
    ),
    output: utils.OutputFormat = utils.output_arg,
) -> None:
    """Get import by ID.

    Examples:
    fw-beta import get <IMPORT>
    """
    fw = get_state().fw
    finished = is_final(fw.get(f"/xfer/imports/{import_id}").status)
    if logs:  # pragma: no cover
        if finished:
            url = fw.get(f"/xfer/imports/{import_id}/logs").url
            response = fw.get(url, stream=True)
            logs = "/dev/stdout" if logs == "-" else logs
            with gzip.open(response.raw) as rf, open(logs, "wb") as wf:
                shutil.copyfileobj(rf, wf)
            rprint(f"Import logs downloaded to {logs}")
        else:
            # TODO consider server-side handling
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
    imp = fw.get(f"/xfer/imports/{import_id}")
    if output == utils.OutputFormat.yaml:
        utils.autopager(utils.format_yaml(imp))
    else:
        utils.autopager(utils.format_json(imp))


def list_(
    filters: t.Optional[list[str]] = Option(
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
        help=r"Page limit  [default: 25]",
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
        msg = "Cannot cancel finished imports"
        # TODO consider loading error api responses and proxying attrs on exc
        if exc.response.json()["message"] == msg:
            raise Error(msg) from None
        raise
    get(import_id, tree=False, wait=wait, logs=None, output=output)


def create_schedule(  # noqa: PLR0913
    project: str = Option(
        ...,
        "-p",
        "--project",
        metavar="PRJ",
        help="Flywheel project to import files to",
    ),
    storage: str = Option(
        ...,
        "-s",
        "--storage",
        metavar="ID",
        help="Storage to import files from",
    ),
    label: t.Optional[str] = Option(
        None,
        "--label",
        metavar="TXT",
        help=r"Label to assign to the import  [default: generated]",
    ),
    # TODO -c --container - rename level in xfer
    include: t.List[str] = Option(
        [],
        "-i",
        "--include",
        metavar="FILT",
        show_default=False,
        help=f"Include only {filt_str}",
    ),
    exclude: t.List[str] = Option(
        [],
        "-e",
        "--exclude",
        metavar="FILT",
        show_default=False,
        help=f"Exclude any {filt_str}",
    ),
    mappings: t.List[str] = Option(
        [],
        "-m",
        "--mapping",
        metavar="SRC=DST",
        help=r"Metadata mapping patterns  \[multi allowed]",
    ),
    defaults: t.List[str] = Option(
        None,
        "--default",
        metavar="DST=VAL",
        help=r"Metadata fallback defaults  \[multi allowed]",
    ),
    overrides: t.List[str] = Option(
        None,
        "--override",
        metavar="DST=VAL",
        help=r"Metadata manual overrides  \[multi allowed]",
    ),
    rules: t.List[str] = Option(
        [],
        "-r",
        "--rule",
        metavar="RULE",
        show_default=False,
        help=r"Additional import rules  \[inline YAML, multi allowed]",
    ),
    overwrite_existing: Overwrite = Option(
        Overwrite.auto,
        "--overwrite",
        metavar="WHEN",
        show_default=False,
        help=f"Overwrite existing files  [{s.cyan('auto')}|never|always]",
    ),
    dry_run: bool = Option(
        False,
        "--dry-run",
        show_default=False,
        help="Process files without actually transferring them",
    ),
    limit: t.Optional[int] = Option(
        None,
        "--limit",
        metavar="N",
        help="Stop processing after reaching a given file limit",
    ),
    fail_fast: t.Optional[str] = Option(
        None,
        "--fail-fast",
        metavar="N[%]",
        help="Stop processing after reaching a failure threshold",
    ),
    missing_meta: MissingMeta = Option(
        MissingMeta.fail,
        "--missing-meta",
        metavar="ACT",
        show_default=False,
        help=f"Fail or skip items with missing metadata [{s.cyan('fail')}|skip]",
    ),
    storage_override: t.Optional[str] = Option(
        None,
        "--storage-config",
        metavar="CFG",
        help=r"Override default storage config \[inline YAML]",
    ),
    cron: t.Optional[str] = Option(
        None,
        "--cron",
        help="Cron spec to re-run the import periodically",
    ),
    start: t.Optional[datetime] = Option(
        None,
        "--start",
        metavar="DATETIME",
        help="Start time to run once (or enable periodic cron at)",
    ),
    end: t.Optional[datetime] = Option(
        None,
        "--end",
        metavar="DATETIME",
        help="End time to stop periodic cron runs",
    ),
    output: utils.OutputFormat = utils.output_arg,
) -> None:
    """Create import schedule."""
    if not label:
        label = "Scheduled import - created via CLI"
    import_payload = get_import_payload(
        project=project,
        storage=storage,
        label=label,
        include=include,
        exclude=exclude,
        mappings=mappings,
        defaults=defaults,
        overrides=overrides,
        rules=rules,
        overwrite_existing=overwrite_existing,
        dry_run=dry_run,
        limit=limit,
        fail_fast=fail_fast,
        missing_meta=missing_meta,
        storage_override=storage_override,
    )

    schedule_payload = utils.ScheduleCreate(
        start=start,
        end=end,
        cron=cron,
        operation=ImportScheduleCreate(**import_payload),
    )
    payload = schedule_payload.dict(exclude_none=True)
    schedule = get_state().fw.post("/xfer/schedules", json=payload)
    # TODO design text output
    if output == utils.OutputFormat.text:
        rprint(f"Created schedule with ID {schedule['_id']}")
    elif output == utils.OutputFormat.yaml:  # pragma: no cover
        utils.autopager(utils.format_yaml(schedule))
    else:  # pragma: no cover
        utils.autopager(utils.format_json(schedule))


def get_schedule(
    schedule_id: str = Argument(
        ...,
        metavar="SCHEDULE",
        help="Schedule ID to show the details for",
    ),
    output: utils.OutputFormat = utils.output_arg,
) -> None:
    """Get import schedule."""
    fw = get_state().fw
    schedule = fw.get(f"/xfer/schedules/{schedule_id}")
    assert schedule.operation.type == "import"
    if output == utils.OutputFormat.text:
        utils.print_schedule(schedule)
    elif output == utils.OutputFormat.yaml:  # pragma: no cover
        utils.autopager(utils.format_yaml(schedule))
    else:  # pragma: no cover
        utils.autopager(utils.format_json(schedule))


def list_schedules(
    all_: bool = Option(
        False,
        "--all",
        help="Display all schedules",
    ),
    output: utils.OutputFormat = utils.output_arg,
) -> None:
    """List import schedules."""
    params: dict = {"operation.type": "import"}
    if not all_:
        params["active"] = True
    schedules = get_state().fw.get("/xfer/schedules", params=params)
    if output == utils.OutputFormat.text:
        rprint(utils.format_schedule_page(schedules))
    elif output == utils.OutputFormat.yaml:  # pragma: no cover
        utils.autopager(utils.format_yaml(schedules))
    else:  # pragma: no cover
        utils.autopager(utils.format_json(schedules))


def cancel_schedule(
    schedule_id: str = Argument(
        ...,
        metavar="ID",
        help="Schedule ID to cancel",
    ),
    output: utils.OutputFormat = utils.output_arg,
):
    """Cancel a scheduled import by ID."""
    fw = get_state().fw
    schedule = fw.get(f"/xfer/schedules/{schedule_id}")
    if (op_type := schedule.operation.type) != "import":
        raise Error(f"Unexpected schedule operation type: {op_type}")
    schedule = fw.patch(f"/xfer/schedules/{schedule_id}", json={"active": False})
    # TODO design text output
    if output == utils.OutputFormat.text:
        rprint(f"Canceled schedule with ID {schedule_id}")
    elif output == utils.OutputFormat.yaml:  # pragma: no cover
        utils.autopager(utils.format_yaml(schedule))
    else:  # pragma: no cover
        utils.autopager(utils.format_json(schedule))


# MODELS


class Refs(BaseModel):
    """Import references."""

    project: str
    storage: str


class ImportCreate(BaseModel):
    """Import create / POST payload schema."""

    label: str
    refs: Refs
    dry_run: bool
    limit: t.Optional[int]
    fail_fast: t.Optional[str]
    rules: t.List[ImportRule]
    overwrite_existing: Overwrite
    missing_meta: t.Optional[MissingMeta]
    storage_override: t.Optional[StorageConfigOverride] = Field(discriminator="type")

    @validator("rules", pre=True)
    @classmethod
    def validate_rules(cls, val) -> t.List[dict]:
        """Load additional rules from inline YAML syntax."""
        return [safe_load(f"{{{v}}}") if isinstance(v, str) else v for v in val]

    @validator("storage_override", pre=True)
    @classmethod
    def validate_storage_override(cls, val) -> t.Optional[dict]:
        """Load storage override from inline YAML syntax."""
        return safe_load(f"{{{val}}}") if val else None


class ImportScheduleCreate(ImportCreate):
    """Export schedule create subschema."""

    type: t.Literal["import"] = "import"


# HELPERS


def get_import_payload(  # noqa: PLR0913
    project: str,
    storage: str,
    label: t.Optional[str],
    include: t.List[str],
    exclude: t.List[str],
    mappings: t.List[str],
    defaults: t.List[str],
    overrides: t.List[str],
    rules: t.List[str],
    overwrite_existing: Overwrite,
    dry_run: bool,
    limit: t.Optional[int],
    fail_fast: t.Optional[str],
    missing_meta: MissingMeta,
    storage_override: t.Optional[str],
) -> dict:
    """Create ImportCreate model."""
    if limit is not None and limit <= 0:
        # TODO consider requiring>0/ignoring=0 via model (if given)
        raise Error("Positive integer expected for --limit")  # pragma: no cover
    if fail_fast and not re.match(r"[1-9]\d*%?", fail_fast):
        raise Error("Invalid number/percent for --fail-fast")  # pragma: no cover
    project_id = utils.lookup_project_id(project)
    if not utils.ID_RE.match(storage):
        raise Error("Invalid storage id")
    if not label:
        timestamp = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
        # TODO brainstorm session w/ PO to design default labels
        label = f"Import - created via CLI at {timestamp}"
    mappings = mappings or ["path={sub}/{ses}/{acq}/{file}"]
    rule = {
        "include": include,
        "exclude": exclude,
        "mappings": mappings,
        "defaults": defaults,
        "overrides": overrides,
    }
    import_payload = ImportCreate(
        label=label,
        refs={"project": project_id, "storage": storage},
        rules=[rule, *rules],
        dry_run=dry_run,
        limit=limit,
        fail_fast=fail_fast,
        overwrite_existing=overwrite_existing,
        storage_override=storage_override,
        # NOTE only pass non-default value for backwards-compatibility
        **{} if missing_meta == "fail" else {"missing_meta": missing_meta},
    )

    return import_payload.dict(exclude_none=True)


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
    fw = get_state().fw
    imp = fw.get(f"/xfer/imports/{import_id}")
    prj = fw.get(f"/api/projects/{imp.refs.project}")
    dst = f"fw://{prj.parents.group}/{prj.label}"
    src = fw.get(f"/xfer/storages/{imp.refs.storage}").url

    event_stream = EventStream(import_id, wait)
    event_stream.start()
    stats, events = event_stream.read()

    def render(stats, events):
        yield format_status(import_id, src, dst, stats, wait)
        yield from format_progress(stats, show_pbar=wait)
        if tree:  # pragma: no cover
            yield from format_tree(dst, events)
        elif wait:
            yield from format_events(events)

    group = Group(*render(stats, events))
    with Live(group, refresh_per_second=20, console=console) as live:
        while wait and not is_final(stats.status):  # pragma: no cover
            time.sleep(1)
            stats, events_ = event_stream.read()
            events.extend(events_)
            live.update(Group(*render(stats, events)), refresh=True)
        event_stream.join()
        stats, events_ = event_stream.read()
        events.extend(events_)
        live.update(Group(*render(stats, events)), refresh=True)
    if stats.status == "failed":
        raise Error(stats.status_reason)


def format_status(
    import_id: str, src: str, dst: str, stats: AttrDict, wait: bool
) -> Group:
    """Format status and source/destination lines."""
    id_line = Text.assemble(("Import", "bold"), (f" {import_id}", "cyan"))
    cols: t.Any = [id_line]
    # show spinner if status is not final
    if wait and not is_final(stats.status):  # pragma: no cover
        cols.append(Spinner("dots"))
    else:
        cols.append(" ")
    # show status
    cols.append(s.status(stats.status))
    if stats.get("total_time"):
        cols.append(f" {hrtime(stats.total_time)}")
    if stats.get("stage"):
        cols.append(f"- {stats.stage.replace('_', ' ')} ...")
    grid = Table.grid(padding=(0, 1))
    grid.add_row(*cols)
    return Group(
        grid,
        Text.assemble(("Storage", "bold"), f" {src}"),
        Text.assemble(("Project", "bold"), f" {dst}"),
    )


def format_progress(
    stats: AttrDict,
    show_pbar: bool = False,
) -> t.Iterable[Table]:
    """Format progress information."""
    cols: t.Any = []
    tf, tb = stats.get("total_files"), stats.get("total_bytes")
    pf, pb = stats.get("processed_files"), stats.get("processed_bytes")
    cf, cb = stats.get("completed_files") or 0, stats.get("completed_bytes") or 0
    sf, sb = stats.get("skipped_files") or 0, stats.get("skipped_bytes") or 0
    ff, fb = stats.get("failed_files") or 0, stats.get("failed_bytes") or 0
    # show progress bar
    if show_pbar:
        pbar = utils.MultiColorProgressBar(
            width=50,
            completed=cb,
            skipped=sb,
            failed=fb,
            total=(tb or 1),
        )
        cols.append(pbar)
        # show percentage
        percentage = f"{math.ceil(pf / tf * 100) if pf and tb else 0}%"
        cols.append(f"{percentage:>4}")
        # show speed if available
        if stats.get("bytes_per_sec") is not None:  # pragma: no cover
            cols.append(f"{hrsize(stats.bytes_per_sec)}/s")
        grid = Table.grid(padding=(0, 1))
        grid.add_row(*cols)
        yield grid
    # progress stats
    cols.clear()
    grid = Table.grid(padding=(0, 1))
    add_row = grid.add_row
    if tf is not None and tb is not None:
        add_row(s.bold("Total"), f"{q(tf, 'file'):>15}", f"{hrsize(tb):>10}")
    if pf is not None and pb is not None:
        add_row(s.bold("Processed"), f"{q(pf, 'file'):>15}", f"{hrsize(pb):>10}")
    if cf or cb:
        add_row(s.green("Transferred"), f"{q(cf, 'file'):>15}", f"{hrsize(cb):>10}")
    if sf or sb:
        add_row(s.yellow("Skipped"), f"{q(sf, 'file'):>15}", f"{hrsize(sb):>10}")
    if ff or fb:
        add_row(s.red("Failed"), f"{q(ff, 'file'):>15}", f"{hrsize(fb):>10}")
    if grid.rows:
        yield grid


def format_events(
    events: list[AttrDict], lines: int = 20
) -> t.Iterable[Table]:  # pragma: no cover
    """Format import event tail as a table of src/dst items."""
    files, tail = {}, []
    for event in reversed(events):
        src_path = event.get("src_path")
        if src_path in files:
            continue

        files[src_path] = info = AttrDict(status=event.status)
        info["size"] = hrsize(event.src_stat.size) if event.get("src_stat") else ""
        info["reason"] = event.get("reason") or ""
        info["dst_path"] = event.get("dst_path")
        tail.append(event)
        if len(files) >= lines:
            break
    events[:] = reversed(tail)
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
    proj: str, events: list[AttrDict], lines: int = 20
) -> t.Iterable[Tree]:  # pragma: no cover
    """Format import event tail in the fw tree hierarchy."""
    tail = []
    root = Node(name=proj)
    for event in reversed(events):
        status, dst_stat = event.get("status"), event.get("dst_stat")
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
        tail.append(event)
        if root.count() >= lines:
            break
    events[:] = reversed(tail)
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
        cells.append(imp["storage"]["url"])
        prj = imp["project"]
        cells.append(f"fw://{prj['parents']['group']}/{prj['label']}")
        table.add_row(*cells)
    return table


class EventStream(Thread):  # pragma: no cover
    """Thread to read import events from a stream asynchronously."""

    def __init__(self, import_id: str, wait: bool):
        """Init with an empty event buffer."""
        super().__init__(daemon=True)
        self.lock = Lock()
        self.events: t.List[AttrDict] = []
        self.fw = get_state().fw
        self.url = f"/xfer/imports/{import_id}"
        self.wait = wait

    def run(self):
        """Stream GET /events and append events to the event buffer."""
        with self.fw.get(f"{self.url}/events?wait={self.wait}", stream=True) as resp:
            for event in resp.iter_events():
                if event.type != "item":
                    continue
                with self.lock:
                    self.events.append(attrify(json.loads(event.data)))

    def read(self) -> tuple[AttrDict, list[AttrDict]]:
        """Return stats and any /events buffered since the last read call."""
        # TODO get updates on the sse endpoint when available (instead of stats)
        stats = self.fw.get(f"{self.url}/stats")
        with self.lock:
            events = self.events.copy()
            self.events.clear()
        return stats, events


class Node(dict):  # pragma: no cover
    """Minimal fw hierarchy node for drawing rich trees."""

    upsert_colors = {"create": "green", "skip": "yellow", "update": "magenta"}

    def __init__(self, stat: dict = None, **kwargs):
        """Init node from an import event dst_stat or kwargs."""
        stat = stat or {}
        stat |= kwargs
        self.name = stat.get("label") or stat.get("name") or ""
        self.upsert = stat.get("upsert")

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


schedule = FWTyper(name="schedule", help="Schedule imports to run later or repeatedly")
schedule.add_command(create_schedule, name="create")
schedule.add_command(get_schedule, name="get")
schedule.add_command(list_schedules, name="list")
schedule.add_command(cancel_schedule, name="cancel")

import_ = FWTyper(name="import", help=__doc__)
import_.add_command(run)
import_.add_command(schedule)
import_.add_command(get)
import_.add_command(list_, name="list")
import_.add_command(cancel)
