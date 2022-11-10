"""Import data from a storage to FW."""
# pylint: disable=unused-argument
import json
import math
import time
import typing as t
from datetime import datetime
from functools import partial
from threading import Lock, Thread

from fw_utils import AttrDict, attrify, get_datetime, hrsize, hrtime
from fw_utils import quantify as q
from pydantic import BaseModel, validator
from rich import print as rprint
from rich.console import Console, ConsoleOptions, Group, RenderResult
from rich.live import Live
from rich.markup import escape
from rich.progress_bar import ProgressBar
from rich.segment import Segment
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
    False,
    "--wait",
    is_eager=True,
    help="Wait for the import to finish before exit",
)

filt_str = rf"files matching filter {s.cyan('FILT')}  \[multi allowed]"


def run(  # pylint: disable=too-many-arguments,too-many-locals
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
        help=f"Process max {s.cyan('N')} files and skip the rest",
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
    project_id = utils.lookup_project_id(project)
    if not utils.ID_RE.match(storage):
        raise Error("Invalid storage id")
    if not label:
        timestamp = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
        # TODO brainstorm session w/ PO to design default labels
        label = f"Import - created via CLI at {timestamp}"
    mappings = mappings or ["path={sub}/{ses}/{acq}/{file}"]
    rule = dict(
        include=include,
        exclude=exclude,
        # TODO finalize w/ PO and and rename in the whole stack...
        # TODO rule2... patterns are right now reversed..
        patterns=[list(reversed(p.split("="))) for p in mappings],
        defaults=defaults,
        overrides=overrides,
    )
    create = ImportCreate(
        label=label,
        refs={"project": project_id, "storage": storage},
        rules=[rule, *rules],
        dry_run=dry_run,
        limit=limit,
    )
    imp = get_state().fw.post("/xfer/imports", json=create.dict(exclude_none=True))
    get(imp["_id"], tree=tree, wait=wait, output=output)


def get(
    import_id: str = Argument(
        ...,
        metavar="IMPORT",
        help="Import ID to show the details for",
    ),
    tree: bool = tree_opt,
    wait: bool = wait_opt,
    output: utils.OutputFormat = utils.output_arg,
) -> None:
    """Get import by ID.

    Examples:
    fw-beta import get <IMPORT>
    """
    show = partial(show_import_progress, import_id, tree=tree, wait=wait)
    if output == utils.OutputFormat.text:
        show()
        return
    imp = get_state().fw.get(f"/xfer/imports/{import_id}")
    if wait and not is_final(imp.status):  # pragma: no cover
        stderr_console = Console(stderr=True)
        show(console=stderr_console)
        imp = get_state().fw.get(f"/xfer/imports/{import_id}")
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
    ids: bool = Option(
        False,
        "--ids",
        help="Display import operation IDs if text mode",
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
        rprint(format_page(imports, with_ids=ids))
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
    get_state().fw.post(f"/xfer/imports/{import_id}/cancel")
    get(import_id, wait=wait, output=output)


# MODELS


# TODO move rule related models to fw-meta
class ImportRule(BaseModel):
    """Import rule defining what to import and how."""

    level: t.Literal["acquisition"] = "acquisition"
    patterns: t.List[t.Tuple[str, str]]
    include: t.Optional[t.List[str]]
    exclude: t.Optional[t.List[str]]


class Refs(BaseModel):
    """Import references."""

    project: str
    storage: str


class ImportCreate(BaseModel):
    """Import create / POST payload schema."""

    label: str
    refs: Refs
    rules: t.List[ImportRule]
    dry_run: bool
    limit: t.Optional[int]

    @validator("rules", pre=True)
    @classmethod
    def validate_rules(cls, val) -> t.List[ImportRule]:
        """Load additional rules from inline YAML syntax."""
        return [safe_load(f"{{{v}}}") if isinstance(v, str) else v for v in val]


# HELPERS


def is_final(status: t.Optional[str]) -> bool:
    """Return True IFF the given status is terminal."""
    return status in {"success", "failed", "canceled"}  # pragma: no cover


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
    prj_str = f"fw://{prj.parents.group}/{prj.label}"

    log_stream = LogStream(import_id, wait)
    log_stream.start()
    stats, logs = log_stream.read()

    def render(stats, logs):
        yield format_status(import_id, stats, wait)
        yield from format_progress(stats)
        tail = format_tree(prj_str, logs) if tree else format_logs(logs)
        if tail:  # pragma: no cover
            yield Text()
            yield tail

    group = Group(*render(stats, logs))
    with Live(group, refresh_per_second=20, console=console) as live:
        while wait and not is_final(stats.status):  # pragma: no cover
            time.sleep(1)
            stats, logs_ = log_stream.read()
            logs.extend(logs_)
            live.update(Group(*render(stats, logs)), refresh=True)
        log_stream.join()
        stats, logs_ = log_stream.read()
        logs.extend(logs_)
        live.update(Group(*render(stats, logs)), refresh=True)
    if stats.status == "failed":
        raise Error(stats.status_reason)


def format_status(import_id: str, stats: AttrDict, wait: bool) -> Table:
    """Format status line."""
    id_line = Text.assemble(("Import", "bold"), (f" {import_id}", "cyan"))
    cols: t.Any = [id_line]
    # show spinner if status is not final
    if wait and not is_final(stats.status):  # pragma: no cover
        cols.append(Spinner("dots"))
    else:
        cols.append(" ")
    # show status
    cols.append(s.status(stats.status))
    if stats.get("stage"):
        cols.append(f"- {stats.stage.replace('_', ' ')} ...")
    grid = Table.grid(padding=(0, 1))
    grid.add_row(*cols)
    return grid


def format_progress(stats: AttrDict) -> t.Iterable[Table]:
    """Format progress information."""
    cols: t.Any = []
    tf, tb = stats.get("total_files"), stats.get("total_bytes")
    pf, pb = stats.get("processed_files"), stats.get("processed_bytes")
    cf, cb = stats.get("completed_files"), stats.get("completed_bytes")
    sf, sb = stats.get("skipped_files"), stats.get("skipped_bytes")
    ff, fb = stats.get("failed_files"), stats.get("failed_bytes")
    # show progress bar
    pbar = MultiColorProgressBar(
        width=50,
        completed=(cb or 0),
        skipped=(sb or 0),
        failed=(fb or 0),
        total=(tb or 1),
    )
    cols.append(pbar)
    # show percentage
    percentage = f"{math.ceil(pf / tf * 100) if pf and tb else 0}%"
    cols.append(f"{percentage:>4}")
    # show total time if available
    if stats.total_time:
        cols.append(f"{hrtime(stats.total_time):>8}")
    # show speed if available
    if stats.get("bytes_per_sec") is not None:
        cols.append(f"{hrsize(stats.bytes_per_sec)}/s")
    grid = Table.grid(padding=(0, 1))
    grid.add_row(*cols)
    yield grid
    # progress stats
    cols.clear()
    grid = Table.grid(padding=(0, 1))
    if tf is not None and tb is not None:
        grid.add_row(s.bold("Total"), f"{q(tf, 'file'):>15}", f"{hrsize(tb):>10}")
    if pf is not None and pb is not None:
        grid.add_row(s.bold("Processed"), f"{q(pf, 'file'):>15}", f"{hrsize(pb):>10}")
    if cf and cb:
        grid.add_row(s.green("Completed"), f"{q(cf, 'file'):>15}", f"{hrsize(cb):>10}")
    if sf and sb:
        grid.add_row(s.yellow("Skipped"), f"{q(sf, 'file'):>15}", f"{hrsize(sb):>10}")
    if ff and fb:
        grid.add_row(s.red("Failed"), f"{q(ff, 'file'):>15}", f"{hrsize(fb):>10}")
    yield grid


def format_logs(
    logs: list[AttrDict], lines: int = 20
) -> t.Optional[Table]:  # pragma: no cover
    """Format import log tail as a table of src/dst items."""
    files, tail = {}, []
    for log in reversed(logs):
        src_path, dst_stat = log.get("src_path"), log.get("dst_stat")
        if src_path in files:
            continue
        if dst_stat:
            # TODO support files at levels above acq
            dst_path = dst_stat.subject.label
            dst_path += f"/{dst_stat.session.label}"
            dst_path += f"/{dst_stat.acquisition.label}"
            dst_path += f"/{dst_stat.file.name}"
            files[src_path] = AttrDict(status=log.status, dst_path=dst_path)
        elif message := log.get("message"):
            files[src_path] = AttrDict(status=log.status, message=message)
        else:
            continue
        tail.append(log)
        if len(files) >= lines:
            break
    logs[:] = reversed(tail)
    if not files:
        return None
    # TODO rich table, header, columns, truncation
    Col = partial(Column, no_wrap=True)
    cols = [
        Col(s.bold("Status"), min_width=10, max_width=10),
        Col(s.bold("Source"), max_width=50),
        Col(s.bold(f"Destination/{s.dim('Message')}"), max_width=50),
    ]
    table = Table(*cols, box=None, padding=(0, 2, 0, 0), header_style=None)
    for src, info in sorted(files.items()):
        dst_or_msg = info.get("dst_path") or s.dim(info.get("message"))
        table.add_row(s.status(info.status), src, dst_or_msg)
    return table


def format_tree(
    proj: str, logs: list[AttrDict], lines: int = 20
) -> t.Optional[Tree]:  # pragma: no cover
    """Format import log tail in the fw tree hierarchy."""
    tail = []
    root = Node(name=proj)
    for log in reversed(logs):
        status, dst_stat = log.get("status"), log.get("dst_stat")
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
        tail.append(log)
        if root.count() >= lines:
            break
    logs[:] = reversed(tail)
    if not root:
        return None
    return root.tree()


def format_page(page: dict, with_ids: bool = False) -> t.Union[Text, Table]:
    """Format list of imports page as text."""
    if not page["results"]:
        return Text("Nothing to show")
    cols = [
        Column("Status", max_width=22),
        Column("Elapsed", max_width=8, justify="right"),
        Column("Completed", max_width=12, justify="right"),
        Column("Source", max_width=25, no_wrap=True),
        Column("Destination", max_width=20, no_wrap=True),
    ]
    if with_ids:
        cols.insert(0, Column("ID"))
    table = Table(*cols, box=None, padding=(0, 2, 0, 0))
    for imp in page["results"]:
        cells = []
        if with_ids:
            cells.append(s.cyan(imp["_id"]))
        cells.append(s.status(imp["status"]))
        cells.append(hrtime(imp["total_time"]))
        c_ago = None
        if completed := imp.get("completed"):
            c_ago = (get_datetime() - get_datetime(completed)).total_seconds()
        cells.append(f"{hrtime(c_ago)} ago" if c_ago else "-")
        cells.append(imp["storage"]["url"])
        cells.append(imp["project"]["label"])
        table.add_row(*cells)
    return table


class LogStream(Thread):  # pragma: no cover
    """Thread to read import logs from a stream asynchronously."""

    def __init__(self, import_id: str, wait: bool):
        """Init with an empty log buffer."""
        super().__init__(daemon=True)
        self.lock = Lock()
        self.logs: t.List[AttrDict] = []
        self.fw = get_state().fw
        self.url = f"/xfer/imports/{import_id}"
        self.wait = wait

    def run(self):
        """Stream GET /logs and append events to the log buffer."""
        with self.fw.get(f"{self.url}/logs?wait={self.wait}", stream=True) as resp:
            for event in resp.iter_events():
                if event.type != "log":
                    continue
                with self.lock:
                    self.logs.append(attrify(json.loads(event.data)))

    def read(self) -> tuple[AttrDict, list[AttrDict]]:
        """Return stats and any /logs buffered since the last read call."""
        # TODO get updates on the sse endpoint when available (instead of stats)
        stats = self.fw.get(f"{self.url}/stats")
        with self.lock:
            logs = self.logs.copy()
            self.logs.clear()
        return stats, logs


class MultiColorProgressBar(ProgressBar):
    """Custom progress bar to display skipped/failed with different colors."""

    def __init__(self, *args, skipped=0, failed=0, **kwargs):
        """Initialize progress bar with extra skipped and failed values."""
        self.skipped = skipped
        self.failed = failed
        super().__init__(*args, **kwargs)

    def __rich_console__(  # pylint: disable=too-many-locals
        self, console: Console, options: ConsoleOptions
    ) -> RenderResult:
        """Return progress bar's renderable segments."""
        width = min(self.width or options.max_width, options.max_width)
        is_ascii = options.legacy_windows or options.ascii_only
        bar = "-" if is_ascii else "━"  # pylint: disable=disallowed-name
        half_bar_right = " " if is_ascii else "╸"
        half_bar_left = " " if is_ascii else "╺"

        style = console.get_style(self.style)
        complete_style = console.get_style("green")
        skipped_style = console.get_style("yellow")
        failed_style = console.get_style("red")

        total = self.total or 0
        completed = min(total, max(0, self.completed))
        skipped = min(total, max(0, self.skipped))
        failed = min(total, max(0, self.failed))

        complete_halves = int(width * 2 * completed / total) if total else width * 2
        complete_bar_count = complete_halves // 2 + complete_halves % 2
        skipped_halves = int(width * 2 * skipped / total) if total else width * 2
        skipped_bar_count = skipped_halves // 2 + skipped_halves % 2
        failed_halves = int(width * 2 * failed / total) if total else width * 2
        failed_bar_count = failed_halves // 2
        failed_half_bar_count = failed_halves % 2

        if complete_bar_count:
            yield Segment(bar * (complete_bar_count - 1), complete_style)
            yield Segment(half_bar_right, complete_style)
        if skipped_bar_count:
            yield Segment(bar * (skipped_bar_count - 1), skipped_style)
            yield Segment(half_bar_right, skipped_style)
        if failed_bar_count:
            yield Segment(bar * failed_bar_count, failed_style)
        if failed_half_bar_count:
            yield Segment(half_bar_right * failed_half_bar_count, failed_style)

        if console.no_color:  # pragma: no cover
            return

        remaining_bars = width - complete_bar_count - 1
        if remaining_bars and console.color_system is not None:  # pragma: no cover
            if complete_bar_count:
                yield Segment(half_bar_left, style)
                remaining_bars -= 1
            if remaining_bars:
                yield Segment(bar * remaining_bars, style)


class Node(dict):  # pragma: no cover
    """Minimal fw hierarchy node for drawing rich trees."""

    upsert_colors = dict(create="green", skip="yellow", update="magenta")

    def __init__(self, stat: dict = None, **kwargs):
        """Init node from an import log dst_stat or kwargs."""
        stat = stat or {}
        stat |= kwargs
        self.name = stat.get("label") or stat.get("name") or ""
        self.upsert = stat.get("upsert")

    def __str__(self) -> str:
        """Return string representation."""
        node_str = escape(self.name)
        node_str = node_str if not self else f"[bold blue]{node_str}[/bold blue]"
        if self.upsert:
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


import_ = FWTyper(name="import", help=__doc__)
import_.add_command(run)
import_.add_command(get)
import_.add_command(list_, name="list")
import_.add_command(cancel)
