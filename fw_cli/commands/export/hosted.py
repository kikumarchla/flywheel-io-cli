"""Hosted export using the xfer API."""
import time
import typing as t
from collections import defaultdict
from datetime import datetime
from functools import partial

from fw_core_client import errors as client_errors
from fw_utils import hrsize, hrtime
from rich.console import Group
from rich.live import Live
from rich.progress_bar import ProgressBar
from rich.text import Text
from tabulate import tabulate
from typer import Context, Exit, Option, echo, echo_via_pager, style
from typer.colors import CYAN

from ...exceptions import Error
from ...state import get_state
from ..utils import ID_RE, lookup_project
from . import args


def list_exports(ctx: Context, list_option: bool):
    """List running exports."""
    if not list_option or ctx.resilient_parsing:
        return
    params = {"status": "running"}
    # TODO support pagination
    exports = get_state().fw.get("/xfer/exports", params=params).results
    if not exports:
        echo("Nothing to show")
    else:
        echo_via_pager(format_table(exports))
    raise Exit()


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
            echo_via_pager(map(lambda l: f"{l.decode()}\n", resp.iter_lines()))
    except client_errors.NotFound:
        echo("Nothing to show")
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
        help="Label to assign to the export  [default: generated]",
    ),
    level: args.Level = args.level_opt,
    include: t.List[str] = args.include_opt,
    exclude: t.List[str] = args.exclude_opt,
    template_path: t.Optional[str] = args.template_path_opt,
    unzip: bool = args.unzip_opt,
    unzip_path: args.UnzipPath = args.unzip_path_opt,
    templates: t.List[str] = args.templates_opt,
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
    list_: bool = Option(
        False,
        "--list",
        callback=list_exports,
        show_default=False,
        help="List currently running exports",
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
    """Export via the connector service.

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
        label = f"Created via CLI at {timestamp}"

    template = dict(
        level=level,
        include=include,
        exclude=exclude,
        path=template_path,
        unzip=unzip,
        unzip_paths=unzip_path,
    )

    create = args.ExportCreate(
        label=label,
        refs={"project": project_.id, "storage": storage, "snapshot": snapshot},
        templates=[template, *templates],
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
        echo(
            "\nTo watch the export progress run the following command:\n"
            f"fw-beta export hosted --show {export_id} --wait"
        )


STATUS_CLR: dict[str, str] = defaultdict(
    lambda: "blue",
    canceled="yellow",
    success="green",
    failed="red",
)


def show_export_progress(export_id: str, wait: bool = False) -> None:
    """Display and or wait progress of an export."""
    get_stats = lambda: get_state().fw.get(f"/xfer/exports/{export_id}/stats")
    is_final = lambda st: st in {"success", "failed", "canceled"}
    pbar = partial(ProgressBar, complete_style="bar.finished")

    def details(stats):
        # TODO add task info
        st_ln = format_stats_line(export_id, stats)
        yield st_ln
        # show progressbar if feasible
        cb, tb = stats.completed_bytes, stats.total_bytes
        if not wait or is_final(stats.status) or cb is None or tb is None:
            return
        yield pbar(width=len(st_ln), completed=cb, total=(tb or 1))  # pragma: no cover

    stats = get_stats()
    with Live(Group(*details(stats)), auto_refresh=False) as live:
        while wait and not is_final(stats.status):  # pragma: no cover
            time.sleep(5)
            stats = get_stats()
            live.update(Group(*details(stats)), refresh=True)
    if stats.status == "failed":
        raise Exit(code=1)


def format_stats_line(export_id: str, stats: t.Any) -> Text:
    """Format export stats line."""
    hstatus = stats.status.replace("_", " ")
    parts = [
        ("Export", "bold"),
        (f" {export_id}", "cyan"),
        " -",
        (f" {hstatus:<20}", f"bold {STATUS_CLR[stats.status]}"),
    ]
    if total_time := stats.total_time:
        parts.append(f"{hrtime(total_time):>8}")
    completed, total = stats.completed_bytes, stats.total_bytes
    if completed is not None and total is not None:
        cb_tb = f"{hrsize(completed)}/{hrsize(total)}"
        parts.append(f"{cb_tb:>10}")
    if stats.bytes_per_sec is not None:
        speed = f"{hrsize(stats.bytes_per_sec)}/s"
        parts.append(f"{speed:>8}")
    return Text.assemble(*parts, no_wrap=True)  # type: ignore


STYLES: dict[str, t.Callable] = dict(
    header=partial(style, underline=True),
    id=partial(style, fg=CYAN),
    status=lambda st: style(st, fg=STATUS_CLR[st], bold=True),
)


def format_table(exports) -> str:
    """Return a list of exports formatted as a table."""
    headers = ["ID", "Status", "Label"]
    return tabulate(
        (format_row(export) for export in exports),
        headers=[STYLES["header"](header) for header in headers],
        tablefmt="plain",
        colalign=["left"],
    )


def format_row(export) -> list[str]:
    """Return the formatted columns for an export."""
    return [
        STYLES["id"](export._id),  # pylint: disable=protected-access
        STYLES["status"](export.status),
        export.label,
    ]
