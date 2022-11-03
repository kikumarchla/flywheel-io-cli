"""Import data from a storage to FW."""
# pylint: disable=unused-argument
import time
import typing as t
from datetime import datetime
from functools import partial

from fw_utils import AttrDict, get_datetime, hrsize, hrtime
from pydantic import BaseModel, validator
from rich import print as rprint
from rich.console import Console, Group
from rich.live import Live
from rich.progress_bar import ProgressBar
from rich.spinner import Spinner
from rich.table import Column, Table
from rich.text import Text
from typer import Argument, Option
from yaml import safe_load

from .. import styles
from ..exceptions import Error
from ..patch import FWTyper
from ..state import get_state
from . import utils

wait_opt = Option(
    False,
    "--wait",
    is_eager=True,
    help="Wait for the import to finish before exit",
)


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
    include: t.List[str] = Option(
        [],
        "-i",
        "--include",
        metavar="FILT",
        show_default=False,
        help=(
            f"Include only files matching filter {styles.cyan('FILT')}  "
            r"\[multi allowed]"
        ),
    ),
    exclude: t.List[str] = Option(
        [],
        "-e",
        "--exclude",
        metavar="FILT",
        show_default=False,
        help=(
            f"Exclude any files matching filter {styles.cyan('FILT')}  "
            r"\[multi allowed]"
        ),
    ),
    patterns: t.List[str] = Option(
        ...,
        "--pattern",
        metavar="PTRN=TPL",
        help="Meta extraction pattern",
    ),
    rules: t.List[str] = Option(
        [],
        "-r",
        "--rule",
        metavar="RULE",
        show_default=False,
        help=r"Additional import rule  \[inline YAML, multi allowed]",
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
        help=f"Process max {styles.cyan('N')} files and skip the rest",
    ),
    wait: bool = wait_opt,
    output: utils.OutputFormat = utils.output_arg,
) -> None:
    r"""Import data from a storage to a project via the connector service.

    Example:
    fw-beta import run --project fw://group/Project --storage <ID> \
        --meta {sub}/{ses}/{acq}/{file}={filepath}
    """
    project_id = utils.lookup_project_id(project)
    if not utils.ID_RE.match(storage):
        raise Error("Invalid storage id")

    if not label:
        timestamp = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
        # TODO brainstorm session w/ PO to design default labels
        label = f"Import - created via CLI at {timestamp}"
    rule = dict(
        include=include, exclude=exclude, patterns=[p.split("=") for p in patterns]
    )
    create = ImportCreate(
        label=label,
        refs={"project": project_id, "storage": storage},
        rules=[rule, *rules],
        dry_run=dry_run,
        limit=limit,
    )
    response = get_state().fw.post("/xfer/imports", json=create.dict(exclude_none=True))
    get(response["_id"], wait=wait, output=output)


def get(
    import_id: str = Argument(
        ...,
        metavar="IMPORT",
        help="Import ID to show the details for",
    ),
    wait: bool = wait_opt,
    output: utils.OutputFormat = utils.output_arg,
) -> None:
    """Get import by ID.

    Examples:
    fw-beta import get <IMPORT>
    """
    if output == utils.OutputFormat.text:
        show_import_progress(import_id, wait=wait)
        return
    import_resp = get_state().fw.get(f"/xfer/imports/{import_id}")
    if wait and not is_final(import_resp.status):  # pragma: no cover
        stderr_console = Console(stderr=True)
        show_import_progress(import_id, wait=wait, console=stderr_console)
        import_resp = get_state().fw.get(f"/xfer/imports/{import_id}")
    if output == utils.OutputFormat.yaml:
        utils.autopager(utils.format_yaml(import_resp))
    else:
        utils.autopager(utils.format_json(import_resp))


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
    response = get_state().fw.get("/xfer/imports", params=params)
    if output == utils.OutputFormat.text:
        rprint(format_page(response, with_ids=ids))
    elif output == utils.OutputFormat.yaml:  # pragma: no cover
        utils.autopager(utils.format_yaml(response))
    else:  # pragma: no cover
        utils.autopager(utils.format_json(response))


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
    include: t.List[str] | None
    exclude: t.List[str] | None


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


def is_final(status: str) -> bool:
    """Return True IFF the given status is terminal."""
    return status in {"success", "failed", "canceled"}  # pragma: no cover


def show_import_progress(
    import_id: str, wait: bool = False, console: Console = None
) -> None:
    """Display and or wait progress of an import."""

    def get_stats():
        return get_state().fw.get(f"/xfer/imports/{import_id}/stats")

    # pylint: disable=duplicate-code
    def render(stats):
        yield format_id_line(import_id, stats)
        yield format_progress_bar_line(stats, wait=wait)

    stats = get_stats()
    with Live(Group(*render(stats)), refresh_per_second=20, console=console) as live:
        while wait and not is_final(stats.status):  # pragma: no cover
            time.sleep(1)
            stats = get_stats()
            live.update(Group(*render(stats)), refresh=True)
    if stats.status == "failed":
        raise Error(stats.status_reason)


def format_id_line(import_id: str, stats: AttrDict) -> Text:
    """Format line with import id."""
    parts: t.Any = [
        ("Import", "bold"),
        (f" {import_id}", "cyan"),
    ]
    if stats.get("stage"):
        parts.append(f" - {stats.stage.replace('_', ' ')} ...")
    return Text.assemble(*parts, no_wrap=True)


def format_progress_bar_line(stats: AttrDict, wait: bool) -> Table:
    """Format line with progress bar."""
    # pylint: disable=duplicate-code
    pbar = partial(ProgressBar, complete_style="bar.finished")
    cols: t.Any = []
    # show spinner if status is not final
    if wait and not is_final(stats.status):  # pragma: no cover
        cols.append(Spinner("dots"))
    # show status
    cols.append(styles.status(f"{stats.status:<10}"))
    # show progress bar
    cb, tb = stats.get("completed_bytes"), stats.get("total_bytes")
    cols.append(pbar(width=40, completed=(cb or 0), total=(tb or 1)))
    # show total time if available
    if stats.total_time:
        cols.append(Text(f"{hrtime(stats.total_time):>8}"))
    # show completed/total if available
    if cb is not None and tb is not None:
        cb_tb = f"{hrsize(cb)}/{hrsize(tb)}"
        cols.append(Text(f"{cb_tb:>10}"))
    # show speed if available
    if stats.get("bytes_per_sec") is not None:
        speed = f"{hrsize(stats.bytes_per_sec)}/s"
        cols.append(Text(f"{speed:>8}"))
    grid = Table.grid(padding=(0, 1))
    grid.add_row(*cols)
    return grid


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
            cells.append(styles.cyan(imp["_id"]))
        cells.append(styles.status(imp["status"]))
        cells.append(hrtime(imp["total_time"]))
        c_ago = None
        if completed := imp.get("completed"):
            c_ago = (get_datetime() - get_datetime(completed)).total_seconds()
        cells.append(f"{hrtime(c_ago)} ago" if c_ago else "-")
        cells.append(imp["storage"]["url"])
        cells.append(imp["project"]["label"])
        table.add_row(*cells)
    return table


import_ = FWTyper(name="import", help=__doc__)
import_.add_command(run)
import_.add_command(get)
import_.add_command(list_, name="list")
import_.add_command(cancel)
