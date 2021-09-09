"""Hosted export using the xfer API."""
import time
import typing as t
from collections import defaultdict
from datetime import datetime
from functools import partial

from fw_utils import hrsize, hrtime
from rich.console import Group
from rich.live import Live
from rich.progress_bar import ProgressBar
from rich.text import Text
from typer import Context, Exit, Option

from ...core import ID_RE, lookup_project
from ...state import get_state
from ...utils import Error
from . import base


def show_export(ctx: Context, export_id: t.Optional[str]) -> None:
    """Display progress of an export."""
    if not export_id or ctx.resilient_parsing:
        return
    show_export_progress(export_id, follow=ctx.params["follow"])
    raise Exit()


def cancel_export(ctx: Context, export_id: t.Optional[str]) -> None:
    """Cancel an export."""
    if not export_id or ctx.resilient_parsing:
        return
    get_state().fw.post(f"/xfer/exports/{export_id}/cancel")
    show_export_progress(export_id, follow=ctx.params["follow"])
    raise Exit()


def hosted(  # pylint: disable=too-many-arguments,unused-argument,too-many-locals
    project: str = base.project_arg,
    storage: str = base.storage_arg,
    snapshot: t.Optional[str] = base.snapshot_opt,
    level: base.Level = base.level_opt,
    include: t.List[str] = base.include_opt,
    exclude: t.List[str] = base.exclude_opt,
    template_path: str = base.template_path_opt,
    unzip: bool = base.unzip_opt,
    unzip_path: base.UnzipPath = base.unzip_path_opt,
    templates: t.List[str] = base.templates_opt,
    overwrite_existing: base.Overwrite = base.overwrite_existing_opt,
    delete_extra: bool = base.delete_extra_opt,
    dry_run: t.Optional[int] = base.dry_run_opt,
    show: t.Optional[str] = Option(
        None,
        "--show",
        metavar="ID",
        callback=show_export,
        show_default=False,
        help="",
    ),
    cancel: t.Optional[str] = Option(
        None,
        "--cancel",
        metavar="ID",
        callback=cancel_export,
        show_default=False,
        help="",
    ),
    follow: bool = Option(
        False,
        "-f",
        "--follow",
        is_eager=True,
        help="",
    ),
) -> None:
    """Export via the connector service.

    Examples:
    fw export hosted fw://group/Project "S3 Storage"
    """
    try:
        project_ = lookup_project(project)
    except ValueError as exc:
        raise Error(str(exc)) from None
    if not project_:
        raise Error("Project not found")
    if not ID_RE.match(storage):
        raise Error("Invalid storage id")

    root_template = dict(
        level=level,
        include=include,
        exclude=exclude,
        path=template_path,
        unzip=unzip,
        unzip_path=unzip_path,
    )

    create = base.ExportCreate(
        label=f"Export by CLI {datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')}",
        refs={"project": project_.id, "storage": storage, "snapshot": snapshot},
        templates=[root_template, *templates],
        overwrite_existing=overwrite_existing,
        delete_extra=delete_extra,
        dry_run=dry_run,
    )

    response = get_state().fw.post("/xfer/exports", json=create.dict(exclude_none=True))
    show_export_progress(response["_id"], follow=follow)


STATUS_CLR: dict[str, str] = defaultdict(
    lambda: "blue",
    canceled="yellow",
    success="green",
    failed="red",
)


def show_export_progress(export_id: str, follow: bool = True) -> None:
    """Display and or follow progress of an export."""
    get_stats = lambda: get_state().fw.get(f"/xfer/exports/{export_id}/stats")
    is_final = lambda st: st in ["success", "failed", "canceled"]
    pbar = partial(ProgressBar, complete_style="bar.finished")

    def details(stats):
        st_ln = format_stats_line(export_id, stats)
        yield st_ln
        # show progressbar if feasible
        cb, tb = stats.completed_bytes, stats.total_bytes
        if not follow or is_final(stats.status) or cb is None or tb is None:
            return
        yield pbar(width=len(st_ln), completed=cb, total=(tb or 1))  # pragma: no cover

    stats = get_stats()
    with Live(Group(*details(stats)), auto_refresh=False) as live:
        while not is_final(stats.status) and follow:  # pragma: no cover
            time.sleep(5)
            stats = get_stats()
            live.update(Group(*details(stats)), refresh=True)

    if stats.status == "failed":
        raise Exit(code=1)


def format_stats_line(export_id: str, stats: t.Any) -> Text:
    """Format export stats line."""
    hstatus = stats.status.replace("_", " ")
    parts = [("Export", "bold"), (f" {export_id}", "cyan"), " -"]
    parts.append((f" {hstatus:<20}", f"bold {STATUS_CLR[stats.status]}"))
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
