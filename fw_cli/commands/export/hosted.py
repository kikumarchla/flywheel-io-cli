"""Hosted export using the xfer API."""
import time
import typing as t
from datetime import datetime
from functools import partial

from fw_client import errors as client_errors
from fw_meta.exports import ExportLevel
from fw_utils import AttrDict, hrsize, hrtime
from rich import print as rprint
from rich.console import Group
from rich.live import Live
from rich.progress_bar import ProgressBar
from rich.spinner import Spinner
from rich.table import Table
from rich.text import Text
from typer import Context, Exit, Option

from ... import styles
from ...exceptions import Error
from ...state import get_state
from ..utils import ID_RE, autopager, lookup_project
from . import args


def show_export(ctx: Context, export_id: t.Optional[str]) -> None:
    """Display progress of an export."""
    if not export_id or ctx.resilient_parsing:
        return
    show_export_progress(export_id, wait=ctx.params["wait"])
    raise Exit()


def show_export_logs(ctx: Context, export_id: t.Optional[str]) -> None:
    """Display progress of an export."""
    if not export_id or ctx.resilient_parsing:
        return
    fw = get_state().fw
    try:
        log_url = fw.get(f"/xfer/exports/{export_id}/logs").url
        headers = {"Authorization": None}
        with fw.get(log_url, headers=headers, stream=True) as resp:
            autopager(map(lambda l: f"{l.decode()}\n", resp.iter_lines()))
    except client_errors.NotFound:
        rprint("Nothing to show")
    raise Exit()


def cancel_export(ctx: Context, export_id: t.Optional[str]) -> None:
    """Cancel an export."""
    if not export_id or ctx.resilient_parsing:
        return
    get_state().fw.post(f"/xfer/exports/{export_id}/cancel")
    show_export_progress(export_id, wait=ctx.params["wait"])
    raise Exit()


def hosted(  # pylint: disable=too-many-arguments,unused-argument,too-many-locals
    project: str = args.project_arg,
    storage: str = args.storage_arg,
    snapshot: t.Optional[str] = args.snapshot_opt,
    label: t.Optional[str] = Option(
        None,
        "--label",
        metavar="TXT",
        help=r"Label to assign to the export  [default: generated]",
    ),
    level: ExportLevel = args.level_opt,
    include: t.List[str] = args.include_opt,
    exclude: t.List[str] = args.exclude_opt,
    path: t.Optional[str] = args.path_opt,
    unzip: bool = args.unzip_opt,
    unzip_path: args.UnzipPath = args.unzip_path_opt,
    rules: t.List[str] = args.rules_opt,
    overwrite_existing: args.Overwrite = args.overwrite_existing_opt,
    delete_extra: bool = args.delete_extra_opt,
    dry_run: bool = args.dry_run_opt,
    limit: t.Optional[int] = args.limit_opt,
    ignore_conflicts: bool = Option(
        False,
        "--ignore-conflicts",
        help="Enable multiple exports on overlapping storages",
    ),
    show: t.Optional[str] = Option(
        None,
        "--show",
        metavar="ID",
        callback=show_export,
        show_default=False,
        help="Show status and progress of an existing export",
    ),
    logs: t.Optional[str] = Option(
        None,
        "--logs",
        metavar="ID",
        callback=show_export_logs,
        show_default=False,
        help="Show export logs",
    ),
    wait: bool = Option(
        False,
        "--wait",
        is_eager=True,
        help="Wait for the export to finish before exit",
    ),
    cancel: t.Optional[str] = Option(
        None,
        "--cancel",
        metavar="ID",
        callback=cancel_export,
        show_default=False,
        help="Cancel a running export",
    ),
) -> None:
    """Export data from a project via the connector service.

    Examples:
    fw-beta export hosted fw://group/Project <STORAGE> --include type=dicom --unzip
    """
    try:
        project_ = lookup_project(project)
    except ValueError as exc:
        raise Error(str(exc)) from None
    if not project_:
        raise Error("Project not found")
    if not ID_RE.match(storage):
        raise Error("Invalid storage id")

    if not label:
        timestamp = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
        label = f"Export - created via CLI at {timestamp}"

    rule = dict(
        level=level,
        include=include,
        exclude=exclude,
        path=path,
        unzip=unzip,
        unzip_path=unzip_path,
    )

    create = args.ExportCreate(
        label=label,
        refs={"project": project_.id, "storage": storage, "snapshot": snapshot},
        rules=[rule, *rules],
        overwrite_existing=overwrite_existing,
        delete_extra=delete_extra,
        dry_run=dry_run,
        limit=limit,
        ignore_conflicts=ignore_conflicts,
    )

    response = get_state().fw.post("/xfer/exports", json=create.dict(exclude_none=True))
    export_id = response["_id"]
    show_export_progress(export_id, wait=wait)
    if not wait:
        rprint(
            "\nTo watch the export progress run the following command:\n"
            f"fw-beta export hosted --show {export_id} --wait"
        )


def is_final(status: str) -> bool:
    """Return True IFF the given status is terminal."""
    return status in {"success", "failed", "canceled"}  # pragma: no cover


def show_export_progress(export_id: str, wait: bool = False) -> None:
    """Display and or wait progress of an export."""

    def get_stats():
        return get_state().fw.get(f"/xfer/exports/{export_id}/stats")

    def format_lines(stats):
        yield format_id_line(export_id, stats)
        yield format_progress_bar_line(stats, wait=wait)

    stats = get_stats()
    with Live(Group(*format_lines(stats)), refresh_per_second=20) as live:
        while wait and not is_final(stats.status):  # pragma: no cover
            time.sleep(1)
            stats = get_stats()
            live.update(Group(*format_lines(stats)), refresh=True)
    if stats.status == "failed":
        raise Error(stats.status_reason)


def format_id_line(export_id: str, stats: AttrDict) -> Text:
    """Format line with export id and stage."""
    parts: t.Any = [
        ("Export", "bold"),
        (f" {export_id}", "cyan"),
    ]
    if stats.get("stage"):
        parts.append(f" - {stats.stage.replace('_', ' ')} ...")
    return Text.assemble(*parts, no_wrap=True)


def format_progress_bar_line(stats: AttrDict, wait: bool) -> Table:
    """Format line with progress bar."""
    pbar = partial(ProgressBar, complete_style="bar.finished")
    cols: t.Any = []
    # show spinner if status is not final
    if wait and not is_final(stats.status):  # pragma: no cover
        cols.append(Spinner("dots"))
    # show status
    cols.append(styles.status(f"{stats.status:<10}"))
    # show progress bar
    cb, tb = stats.completed_bytes, stats.total_bytes
    cols.append(pbar(width=40, completed=(cb or 0), total=(tb or 1)))
    # show total time if available
    if stats.total_time:
        cols.append(Text(f"{hrtime(stats.total_time):>8}"))
    # show completed/total if available
    if cb is not None and tb is not None:
        cb_tb = f"{hrsize(cb)}/{hrsize(tb)}"
        cols.append(Text(f"{cb_tb:>10}"))
    # show speed if available
    if stats.bytes_per_sec is not None:
        speed = f"{hrsize(stats.bytes_per_sec)}/s"
        cols.append(Text(f"{speed:>8}"))
    grid = Table.grid(padding=(0, 1))
    grid.add_row(*cols)
    return grid
