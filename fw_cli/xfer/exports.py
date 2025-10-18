"""Export data from FW to a storage."""

import asyncio
import enum
import gzip
import logging
import math
import time
import typing as t
from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import partial
from http import HTTPStatus
from pathlib import Path
from threading import Thread

import aiofiles
import yaml
from fw_client import ClientError, NotFound
from fw_meta.exports import ExportRule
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

from .. import state, utils
from .. import styles as s
from ..exceptions import Error
from ..state import get_state
from . import schedules, storages
from .utils import (
    StorageOverride,
    format_exc,
    get_default_label,
    get_status,
    has_failed,
    is_final,
    validate_filters,
)

log = logging.getLogger(__name__)

DONE = object()


def resume_local_export(export_id: str, output):
    """Resume a local export download."""
    exp = get_export(export_id, join=["storage", "blob_session"])
    err_prefix = "Cannot use --resume-local: export"

    if not (blob_session := exp.get("blob_session")):
        raise Error(
            f"{err_prefix} storage is not local ({exp.get('storage', {}).get('url', 'unknown')})"
        )
    if not (local_path := blob_session.get("local_path")):
        raise Error(
            f"{err_prefix} storage is not local ({exp.get('storage', {}).get('url', 'unknown')})"
        )

    dst_dir = Path(local_path).expanduser().resolve()
    if not dst_dir.is_dir():
        raise Error(f"{err_prefix} local path is not a directory ({dst_dir})")

    downloader = LocalFileDownloader(blob_session, dst_dir)
    downloader.start()

    try:
        get_(
            export_id=exp["_id"],
            wait=True,
            fail=True,
            report=None,
            output=output,
            downloader=downloader,
        )
    finally:
        if downloader:
            downloader.stop()
            downloader.join()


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

    label: str = Field(default_factory=partial(get_default_label, "Export"))
    description: t.Optional[str] = None
    refs: Refs
    rules: t.List[ExportRule]
    overwrite_existing: Overwrite
    delete_extra: bool = False
    dry_run: bool = False
    limit: t.Optional[int] = None
    fail_fast: t.Optional[str] = None
    ignore_conflicts: bool = False
    storage_override: t.Optional[StorageConfigOverride] = StorageOverride(None)


def run(  # noqa: PLR0913
    project: str,
    storage: str,
    snapshot: str | None = None,
    label: str | None = None,
    description: str | None = None,
    level: str | None = None,
    include: list[str] = None,
    exclude: list[str] = None,
    path: str | None = None,
    unzip: bool | None = None,
    unzip_path: str | None = None,
    metadata: bool | None = None,
    rules_file: str | None = None,
    rules: list[str] = None,
    overwrite_existing: str = "auto",
    delete_extra: bool = False,
    dry_run: bool = False,
    limit: int | None = None,
    fail_fast: str | None = None,
    ignore_conflicts: bool = False,
    storage_override: str | None = None,
    wait: bool = True,
    output: utils.OutputFormat = utils.OutputFormat.text,
) -> None:
    r"""Export data from a project via the connector service.

    Examples:
    fw-beta export run \
        --project fw://group/Project \
        --storage d34db33fd34db33fd34db33f \
        --include type=dicom \
        --unzip
    """
    # Handle None defaults for lists
    include = include or []
    exclude = exclude or []
    rules = rules or []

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
        downloader = LocalFileDownloader(blob_session, dst_dir)
        downloader.start()

    try:
        get_(exp["_id"], wait=wait, fail=True, output=output, downloader=downloader)
    finally:
        if downloader:
            downloader.stop()
            downloader.join()


def get(
    export_id: str,
    wait: bool = False,
    fail: bool = False,
    report: str | None = None,
    output: utils.OutputFormat = utils.OutputFormat.text,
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
    report: str | None = None,
    output: utils.OutputFormat = utils.OutputFormat.text,
    downloader: t.Optional["LocalFileDownloader"] = None,
):
    """Low level get export by ID function shared between multiple commands."""
    fw = get_state().fw
    exp = get_export(export_id)
    finished = is_final(exp)

    if report and not finished:
        rprint("Reports are only available after completion")
        return
    if report:
        params = {"format": report}
        dl_url = fw.get(f"/xfer/exports/{export_id}/report", params=params).url
        with fw.stream("GET", dl_url) as resp, gzip.open(resp.raw, "rt") as rf:
            for line in rf:
                print(line, end="")
        return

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
    if fail and exp.status2 == "failed":  # pragma: no cover
        raise Error("Export failed", exit_code=1)


def list_(
    filters: list[str] | None = None,
    after_id: str | None = None,
    limit: int = 25,
    all_: bool = False,
    output: utils.OutputFormat = utils.OutputFormat.text,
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
    export_id: str,
    wait: bool = True,
    output: utils.OutputFormat = utils.OutputFormat.text,
) -> None:
    """Cancel an export by ID.

    Examples:
    fw-beta export cancel <ID>
    """
    try:
        exp = get_state().fw.post(f"/xfer/exports/{export_id}/cancel")
    except ClientError as exc:  # pragma: no cover
        msg = exc.response.json()["message"]
        if msg.startswith("Cannot cancel"):
            raise Error(msg) from None
        raise
    get(exp["_id"], wait=wait, output=output)


def rerun(
    export_id: str,
    wait: bool = True,
    output: utils.OutputFormat = utils.OutputFormat.text,
) -> None:
    """Rerun an export by ID.

    Examples:
    fw-beta export rerun <ID>
    """
    try:
        exp = get_state().fw.post(f"/xfer/exports/{export_id}/rerun")
    except ClientError as exc:  # pragma: no cover
        msg = exc.response.json()["message"]
        if msg.startswith("Cannot re-run"):
            raise Error(msg) from None
        raise
    get(exp["_id"], wait=wait, output=output)


def create_schedule(  # noqa: PLR0913
    project: str,
    storage: str,
    snapshot: str | None = None,
    label: str | None = None,
    description: str | None = None,
    level: str | None = None,
    include: list[str] = None,
    exclude: list[str] = None,
    path: str | None = None,
    unzip: bool | None = None,
    unzip_path: str | None = None,
    metadata: bool | None = None,
    rules_file: str | None = None,
    rules: list[str] = None,
    overwrite_existing: str = "auto",
    delete_extra: bool = False,
    dry_run: bool = False,
    limit: int | None = None,
    fail_fast: str | None = None,
    ignore_conflicts: bool = False,
    storage_override: str | None = None,
    cron: str | None = None,
    start: str | None = None,
    end: str | None = None,
    output: utils.OutputFormat = utils.OutputFormat.text,
) -> None:
    """Export data from a project via the connector service."""
    # Handle None defaults for lists
    include = include or []
    exclude = exclude or []
    rules = rules or []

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
    schedule_id: str,
    output: utils.OutputFormat = utils.OutputFormat.text,
) -> None:
    """Get export schedule."""
    schedules.get_schedule(schedule_id, "export", output)


def list_schedules(
    filters: list[str] | None = None,
    after_id: str | None = None,
    limit: int = 25,
    all_: bool = False,
    output: utils.OutputFormat = utils.OutputFormat.text,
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
    schedule_id: str,
    cron: str | None = None,
    start: str | None = None,
    end: str | None = None,
    output: utils.OutputFormat = utils.OutputFormat.text,
):
    """Update a scheduled export by ID."""
    fw = get_state().fw
    schedule = fw.get(f"/xfer/schedules/{schedule_id}")
    if (op_type := schedule.operation.type) != "export":
        raise Error(f"Unexpected schedule operation type: {op_type}")
    schedules.update_schedule(schedule_id, cron, start, end, output)


def cancel_schedule(
    schedule_id: str,
    output: utils.OutputFormat = utils.OutputFormat.text,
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
        refs={
            "project": project,
            "storage": storage,
            "snapshot": kwargs.pop("snapshot", None),
            "blob_session": kwargs.pop("blob_session", None),
        },
        rules=rules,
        storage_override=override_dict,
        **{k: v for k, v in kwargs.items() if v is not None},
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
    console: Console | None = None,
    downloader: "LocalFileDownloader | None" = None,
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
                time.sleep(state.LIVE_REFRESH_INTERVAL())
            update()
        except Exception as exc:
            if downloader:
                resume_cmd = utils.get_cmd(f"export run --resume-local {export_id}")
                cancel_cmd = utils.get_cmd(f"export cancel {export_id}")
                msg = f"Exception while downloading files:\n{format_exc(exc)}\n\n"
                msg += f"To resume the download:\n> {resume_cmd}"
                if not is_final(prg):  # pragma: no cover
                    msg += f"\nTo cancel the export:\n> {cancel_cmd}"
                raise Error(msg)
            raise  # pragma: no cover
        finally:
            try:
                prg = get_progress()
            except Exception:  # pragma: no cover
                log.debug("Couldn't fetch export progress", exc_info=True)
            if get_status(prg) == "failed":
                status_msg = prg.get("status_reason") or "Unknown error"
                report_cmd = utils.get_cmd(f"export get {export_id} --report=csv")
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
        Column("ID", min_width=24, max_width=24),
        Column("Status", min_width=9, max_width=9),
        Column("Elapsed", min_width=8, max_width=8),
        Column("Completed", min_width=12, max_width=12),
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

    def __init__(self, blob_session: AttrDict, dst_dir: Path) -> None:
        """Initiate the local file downloader thread instance."""
        super().__init__(daemon=True)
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
        except Exception as exc:  # pragma: no cover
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
                await asyncio.sleep(state.LIVE_REFRESH_INTERVAL())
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
            files_semaphore = asyncio.Semaphore(state.CONCURRENT_FILE_DOWNLOADS())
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
