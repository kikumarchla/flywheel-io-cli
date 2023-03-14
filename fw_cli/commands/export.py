"""Export data from FW to a storage."""
import enum
import gzip
import math
import shutil
import time
import typing as t
from datetime import datetime
from http import HTTPStatus

from fw_client import ClientError
from fw_meta.exports import ExportLevel, ExportRule
from fw_storage.config import ConfigOverride as StorageConfigOverride
from fw_utils import AttrDict, get_datetime, hrsize, hrtime
from fw_utils import quantify as q
from pydantic import BaseModel, Field, validator
from rich import print as rprint
from rich.console import Console, Group
from rich.live import Live
from rich.spinner import Spinner
from rich.table import Column, Table
from rich.text import Text
from typer import Argument, Option
from yaml import safe_load

from .. import styles as s
from ..exceptions import Error
from ..patch import FWTyper
from ..state import get_state
from . import utils


class UnzipPath(str, enum.Enum):
    """Unzip member naming strategies."""

    original = "original"
    underscore = "underscore"
    basename = "basename"


class Overwrite(str, enum.Enum):
    """Existing file overwrite strategies."""

    never = "never"
    auto = "auto"
    always = "always"


class Refs(BaseModel):
    """Export references."""

    project: str
    snapshot: t.Optional[str]
    storage: str


class ExportCreate(BaseModel):
    """Export create / POST payload schema."""

    label: str
    refs: Refs
    rules: t.List[ExportRule]
    overwrite_existing: Overwrite
    delete_extra: bool
    dry_run: bool
    limit: t.Optional[int]
    ignore_conflicts: bool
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


class ExportScheduleCreate(ExportCreate):
    """Export schedule create subschema."""

    type: t.Literal["export"] = "export"


level_opt: ExportLevel = Option(
    ExportLevel.acquisition,
    "--level",
    metavar="LVL",
    show_default=False,
    help=f"Hierarchy level to export files from  [{s.cyan('acquisition')}]",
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

unzip_opt: bool = Option(
    False,
    "--unzip",
    show_default=False,
    help="Unzip archives when exporting to the destination",
)

unzip_path_opt: UnzipPath = Option(
    UnzipPath.original,
    "--unzip-path",
    metavar="TYPE",
    show_default=False,
    help=f"Unzip member naming  [{s.cyan('original')}|underscore|basename]",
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

wait_opt = Option(
    None,
    "--wait/--no-wait",
    is_eager=True,
    help="Wait for the export to finish before exit",
)


# COMMANDS


def get_export_payload(  # noqa: PLR0913
    project: str,
    storage: str,
    snapshot: t.Optional[str],
    label: t.Optional[str],
    level: ExportLevel,
    include: t.List[str],
    exclude: t.List[str],
    path: t.Optional[str],
    unzip: bool,
    unzip_path: UnzipPath,
    rules: t.List[str],
    overwrite_existing: Overwrite,
    delete_extra: bool,
    dry_run: bool,
    limit: t.Optional[int],
    ignore_conflicts: bool,
    storage_override: t.Optional[str],
) -> dict:
    """Return export creation payload from CLI args w/ project lookup."""
    try:
        project_ = utils.lookup_project(project)
    except ValueError as exc:
        raise Error(str(exc)) from None
    if not project_:
        raise Error("Project not found")
    if not utils.ID_RE.match(storage):
        raise Error("Invalid storage id")
    if not label:
        timestamp = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
        label = f"Export - created via CLI at {timestamp}"

    rule = {
        "level": level,
        "include": include,
        "exclude": exclude,
        "path": path,
        "unzip": unzip,
        "unzip_path": unzip_path,
    }

    export_payload = ExportCreate(
        label=label,
        refs={"project": project_.id, "storage": storage, "snapshot": snapshot},
        rules=[rule, *rules],
        overwrite_existing=overwrite_existing,
        delete_extra=delete_extra,
        dry_run=dry_run,
        limit=limit,
        ignore_conflicts=ignore_conflicts,
        storage_override=storage_override,
    )
    return export_payload.dict(exclude_none=True)


def run(  # noqa: PLR0913
    project: str = Option(
        ...,
        "-p",
        "--project",
        help="Flywheel project to export files from",
    ),
    storage: str = Option(
        ...,
        "-s",
        "--storage",
        help="Destination storage to export files to",
    ),
    snapshot: t.Optional[str] = Option(
        None,
        metavar="SNAPSHOT",
        help="Use a specific snapshot instead of creating one",
    ),
    label: t.Optional[str] = Option(
        None,
        "--label",
        metavar="TXT",
        help=r"Label to assign to the export  [default: generated]",
    ),
    level: ExportLevel = level_opt,
    include: t.List[str] = include_opt,
    exclude: t.List[str] = exclude_opt,
    path: t.Optional[str] = path_opt,
    unzip: bool = unzip_opt,
    unzip_path: UnzipPath = unzip_path_opt,
    rules: t.List[str] = rules_opt,
    overwrite_existing: Overwrite = overwrite_existing_opt,
    delete_extra: bool = delete_extra_opt,
    dry_run: bool = dry_run_opt,
    limit: t.Optional[int] = limit_opt,
    ignore_conflicts: bool = Option(
        False,
        "--ignore-conflicts",
        help="Enable multiple exports on overlapping storages",
    ),
    storage_override: t.Optional[str] = Option(
        None,
        "--storage-config",
        metavar="CFG",
        help=r"Override default storage config \[inline YAML]",
    ),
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
    export_payload = get_export_payload(
        project=project,
        storage=storage,
        snapshot=snapshot,
        label=label,
        level=level,
        include=include,
        exclude=exclude,
        path=path,
        unzip=unzip,
        unzip_path=unzip_path,
        rules=rules,
        overwrite_existing=overwrite_existing,
        delete_extra=delete_extra,
        dry_run=dry_run,
        limit=limit,
        ignore_conflicts=ignore_conflicts,
        storage_override=storage_override,
    )
    wait = True if wait is None else wait  # default wait on run
    exp = get_state().fw.post("/xfer/exports", json=export_payload)
    get(exp["_id"], wait=wait, logs=None, output=output)


def get(
    export_id: str = Argument(
        ...,
        metavar="EXPORT",
        help="Export ID to show the details for",
    ),
    logs: t.Optional[str] = Option(
        None,
        "--logs",
        metavar="FILE",
        help="Download finished export logs to a file",
    ),
    wait: bool = wait_opt,
    output: utils.OutputFormat = utils.output_arg,
) -> None:
    """Get export by ID.

    Examples:
    fw-beta export get <EXPORT>
    """
    fw = get_state().fw
    finished = is_final(fw.get(f"/xfer/exports/{export_id}").status)
    if logs:  # pragma: no cover
        if finished:
            url = fw.get(f"/xfer/exports/{export_id}/logs").url
            response = fw.get(url, stream=True)
            logs = "/dev/stdout" if logs == "-" else logs
            with gzip.open(response.raw) as rf, open(logs, "wb") as wf:
                shutil.copyfileobj(rf, wf)
            rprint(f"Export logs downloaded to {logs}")
        else:
            # TODO consider server-side handling
            rprint("Export logs only available after completion")
        return
    wait = False if wait is None else wait  # default no-wait on get
    if output == utils.OutputFormat.text:
        show_export_progress(export_id, wait=wait)
        return
    # if json/yaml output requested with wait
    # and not finished shows progress in text mode on stderr
    if wait and not finished:  # pragma: no cover
        stderr_console = Console(stderr=True)
        show_export_progress(export_id, wait=wait, console=stderr_console)
    exp = fw.get(f"/xfer/exports/{export_id}")
    if output == utils.OutputFormat.yaml:
        utils.autopager(utils.format_yaml(exp))
    else:
        utils.autopager(utils.format_json(exp))


def list_(
    filters: t.Optional[list[str]] = Option(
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
        help=r"Page limit  [default: 25]",
    ),
    output: utils.OutputFormat = utils.output_arg,
) -> None:
    """List exports.

    Examples:
    fw-beta exports list --filter status=running
    """
    params: dict = {"limit": limit, "join": ["project", "storage"]}
    if filters:  # pragma: no cover
        params["filter"] = ",".join(filters)
    if after_id:  # pragma: no cover
        params["after_id"] = after_id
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
    fw-beta export cancel <EXPORT>
    """
    wait = True if wait is None else wait  # default wait on cancel
    try:
        exp = get_state().fw.post(f"/xfer/exports/{export_id}/cancel")
    except ClientError as exc:  # pragma: no cover
        msg = "Cannot cancel finished exports"
        if exc.response.json()["message"] == msg:
            raise Error(msg) from None
        raise
    get(exp["_id"], wait=wait, logs=None, output=output)


def create_schedule(  # noqa: PLR0913
    project: str = Option(
        ...,
        "-p",
        "--project",
        help="Flywheel project to export files from",
    ),
    storage: str = Option(
        ...,
        "-s",
        "--storage",
        help="Destination storage to export files to",
    ),
    snapshot: t.Optional[str] = Option(
        None,
        metavar="SNAPSHOT",
        help="Use a specific snapshot instead of creating one",
    ),
    label: t.Optional[str] = Option(
        None,
        "--label",
        metavar="TXT",
        help=r"Label to assign to the export  [default: generated]",
    ),
    level: ExportLevel = level_opt,
    include: t.List[str] = include_opt,
    exclude: t.List[str] = exclude_opt,
    path: t.Optional[str] = path_opt,
    unzip: bool = unzip_opt,
    unzip_path: UnzipPath = unzip_path_opt,
    rules: t.List[str] = rules_opt,
    overwrite_existing: Overwrite = overwrite_existing_opt,
    delete_extra: bool = delete_extra_opt,
    dry_run: bool = dry_run_opt,
    limit: t.Optional[int] = limit_opt,
    ignore_conflicts: bool = Option(
        False,
        "--ignore-conflicts",
        help="Enable multiple exports on overlapping storages",
    ),
    storage_override: t.Optional[str] = Option(
        None,
        "--storage-config",  # consider renaming upstream
        metavar="CFG",
        help=r"Override default storage config \[inline YAML]",
    ),
    cron: t.Optional[str] = Option(
        None,
        "--cron",
        help="Cron spec to re-run the export periodically",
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
    """Export data from a project via the connector service."""
    if not label:
        label = "Scheduled export - created via CLI"
    export_payload = get_export_payload(
        project=project,
        storage=storage,
        snapshot=snapshot,
        label=label,
        level=level,
        include=include,
        exclude=exclude,
        path=path,
        unzip=unzip,
        unzip_path=unzip_path,
        rules=rules,
        overwrite_existing=overwrite_existing,
        delete_extra=delete_extra,
        dry_run=dry_run,
        limit=limit,
        ignore_conflicts=ignore_conflicts,
        storage_override=storage_override,
    )

    schedule_payload = utils.ScheduleCreate(
        start=start,
        end=end,
        cron=cron,
        operation=ExportScheduleCreate(**export_payload),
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
    """Get export schedule."""
    fw = get_state().fw
    schedule = fw.get(f"/xfer/schedules/{schedule_id}")
    assert schedule.operation.type == "export"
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
    """List export schedules."""
    params: dict = {"operation.type": "export"}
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
    """Cancel a scheduled export by ID."""
    fw = get_state().fw
    schedule = fw.get(f"/xfer/schedules/{schedule_id}")
    if (op_type := schedule.operation.type) != "export":
        raise Error(f"Unexpected schedule operation type: {op_type}")
    schedule = fw.patch(f"/xfer/schedules/{schedule_id}", json={"active": False})
    # TODO design text output
    if output == utils.OutputFormat.text:
        rprint(f"Canceled schedule with ID {schedule_id}")
    elif output == utils.OutputFormat.yaml:  # pragma: no cover
        utils.autopager(utils.format_yaml(schedule))
    else:  # pragma: no cover
        utils.autopager(utils.format_json(schedule))


# HELPERS


def is_final(status: str) -> bool:
    """Return True IFF the given status is terminal."""
    return status in {"success", "failed", "canceled"}  # pragma: no cover


def show_export_progress(
    export_id: str,
    wait: bool = False,
    console: Console = None,
) -> None:
    """Display and or wait progress of an export."""
    fw = get_state().fw
    exp = fw.get(f"/xfer/exports/{export_id}")
    prj = fw.get(f"/api/projects/{exp.refs.project}")
    src = f"fw://{prj.parents.group}/{prj.label}"
    dst = fw.get(f"/xfer/storages/{exp.refs.storage}").url

    def get_stats():
        return get_state().fw.get(f"/xfer/exports/{export_id}/stats")

    def format_lines(stats):
        yield format_status(export_id, src, dst, stats, wait)
        yield from format_progress(stats, show_pbar=wait)

    stats = get_stats()
    group = Group(*format_lines(stats))
    with Live(group, refresh_per_second=20, console=console) as live:
        while wait and not is_final(stats.status):  # pragma: no cover
            time.sleep(1)
            stats = get_stats()
            live.update(Group(*format_lines(stats)), refresh=True)
    if stats.status == "failed":
        raise Error(stats.status_reason)


def format_status(
    export_id: str, src: str, dst: str, stats: AttrDict, wait: bool
) -> Group:
    """Format status and source/destination lines."""
    id_line = Text.assemble(("Export", "bold"), (f" {export_id}", "cyan"))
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
        Text.assemble(("Project", "bold"), f" {src}"),
        Text.assemble(("Storage", "bold"), f" {dst}"),
    )


def format_progress(stats: AttrDict, show_pbar: bool = False) -> t.Iterable[Table]:
    """Format line with progress bar."""
    cols: t.Any = []
    tf, tb = stats.get("total_files"), stats.get("total_bytes")
    cf, cb = stats.get("completed_files") or 0, stats.get("completed_bytes") or 0
    ff, fb = stats.get("failed_files") or 0, stats.get("failed_bytes") or 0
    # TODO update export api to return processed files and bytes
    pf, pb = cf + ff, cb + fb
    # show progress bar
    if show_pbar:  # pragma: no cover
        pbar = utils.MultiColorProgressBar(
            width=50,
            completed=cb,
            failed=fb,
            total=(tb or 1),
        )
        cols.append(pbar)
        # show percentage
        percentage = f"{math.ceil(pf / tf * 100) if pf and tf else 0}%"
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
        cells.append(s.status(exp["status"]))
        total_time, completed = exp.get("total_time"), exp.get("completed")
        cells.append(hrtime(total_time) if total_time else "-")
        c_ago = None
        if completed:
            c_ago = (get_datetime() - get_datetime(completed)).total_seconds()
        cells.append(f"{hrtime(c_ago)} ago" if c_ago else "-")
        prj, storage = exp.get("project"), exp.get("storage")
        cells.append(f"fw://{prj['parents']['group']}/{prj['label']}" if prj else "-")
        cells.append(storage["url"] if storage else "-")
        table.add_row(*cells)
    return table


schedule = FWTyper(name="schedule", help="Schedule exports to run later or repeatedly")
schedule.add_command(create_schedule, name="create")
schedule.add_command(get_schedule, name="get")
schedule.add_command(list_schedules, name="list")
schedule.add_command(cancel_schedule, name="cancel")

export = FWTyper(name="export", help=__doc__)
export.add_command(run)
export.add_command(schedule)
export.add_command(get)
export.add_command(list_, name="list")
export.add_command(cancel)
