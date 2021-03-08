"""Flywheel CLI ls command."""
import datetime
import functools
import itertools
import re
import typing as t

import typer
from fw_utils import hrsize
from memoization import cached
from pydantic import BaseModel  # pylint: disable=no-name-in-module
from tabulate import tabulate

from ..base import Exit
from ..net import get_core_client
from ..state import state
from ..utils import text_blue, text_green, text_red, text_yellow

FW_ACCESS_READ_PERM = {"ro", "rw", "admin"}
FW_ACCESS_WRITE_PERM = {"rw", "admin"}
FW_ACCESS_DELETE_PERM = {"admin"}

CONTAINER_READ_ACTIONS = {"containers_view_metadata"}
CONTAINER_WRITE_ACTIONS = {
    "containers_create_hierarchy",
    "containers_modify_metadata",
    "files_create_upload",
}
CONTAINER_DELETE_ACTIONS = {"containers_delete_hierarchy"}
PROJECT_DELETE_ACTIONS = {"containers_delete_project"}

FILE_READ_ACTIONS = {"files_download", "files_view_contents", "files_view_metadata"}
FILE_WRITE_ACTIONS = {"files_modify_metadata"}
FILE_DELETE_ACTIONS = {
    "files_delete_device_data",
    "files_delete_non_device_data",
}


class Access(BaseModel):
    # pylint: disable=too-few-public-methods
    """Access model."""

    read: bool = False
    write: bool = False
    delete: bool = False


class File(BaseModel):
    # pylint: disable=too-few-public-methods
    """File model."""

    name: str
    modified: datetime.datetime
    access: Access
    is_dir: bool
    size: t.Optional[int]


class TableFormatter:
    """Format list of files as a table."""

    columns = dict(access="Access", size="Size", modified="Date Modified", name="Name")
    placeholder_char = "-"
    styles: t.Dict[str, t.Callable] = dict(
        header=functools.partial(typer.style, underline=True),
        read_access=functools.partial(text_green, bold=True),
        write_access=functools.partial(text_yellow, bold=True),
        delete_access=functools.partial(text_red, bold=True),
        size=functools.partial(text_green, bold=True),
        unit=text_green,
        modified=lambda x: text_blue(x.strftime("%Y-%m-%d %H:%M")),
        dirname=functools.partial(text_blue, bold=True),
    )

    def style(
        self, name: str, value: t.Any, replacement: t.Optional[str] = None
    ) -> str:
        """Apply the given style on the given value.

        If value is None then placeholder_char will be returned.
        If no style found then the value returned as is.
        """
        if not value:
            return self.placeholder_char
        style = self.styles.get(name, lambda x: x)
        return style(replacement or value)

    def format_access(self, file: File) -> str:
        """Format access."""
        return "".join(
            [
                self.style("read_access", file.access.read, "r"),
                self.style("write_access", file.access.write, "w"),
                self.style("delete_access", file.access.delete, "d"),
            ]
        )

    def format_name(self, file: File) -> str:
        """Format name."""
        style = "dirname" if file.is_dir else "filename"
        return self.style(style, file.name)

    def format_size(self, file: File) -> str:
        """Format size."""
        if file.is_dir:
            return self.placeholder_char
        match = re.match(r"([\d\.]+)(\w+)", hrsize(file.size or 0))
        size_str, unit = match.groups() if match else (None, None)
        return f"{self.style('size', size_str)}{self.style('unit', unit)}"

    def format(self, col: str, file: File):
        """Format the given column value."""
        custom_format = getattr(self, f"format_{col}", None)
        if custom_format:
            return custom_format(file)
        return self.style(col, getattr(file, col, None))

    def render(self, files: t.Iterable[File]) -> str:
        """Render table with the given files."""

        def rows() -> t.Iterator[t.List[str]]:
            for file in files:
                yield [self.format(col, file) for col in self.columns]

        return tabulate(
            rows(),
            headers=[self.style("header", name) for name in self.columns.values()],
            tablefmt="plain",
            colalign=("left", "right"),
        )


def command(path: t.Optional[str] = typer.Argument(None)) -> None:
    """List flywheel containers/files command."""
    client = get_core_client()
    path_as_list = path.replace("fw://", "").split("/") if path else []
    resp = client.post("/resolve", json={"path": path_as_list})
    _, terminal_height = typer.get_terminal_size()
    formatter = TableFormatter()

    def iter_rows() -> t.Iterator[File]:
        parent = resp.path[-1] if len(resp.path) > 0 else None
        for child in resp.children:
            yield create_file(parent, child)

    rows = iter_rows()
    # read ahead (term_height + 1) elements from the iterator to
    # determine that we should use pager or not
    buffer = list(itertools.islice(rows, terminal_height))
    if not buffer:
        raise Exit(msg="Nothing to show.")
    if state.no_interaction or len(buffer) < terminal_height:
        echo = typer.echo
    else:
        echo = typer.echo_via_pager  # type: ignore
    echo(formatter.render(itertools.chain(iter(buffer), rows)))


@functools.lru_cache()
def get_auth_status() -> t.Any:
    """Cached get auth status."""
    client = get_core_client()
    return client.get("/auth/status")


@cached
def get_role(role_id: str) -> t.Any:
    """Cached get role."""
    client = get_core_client()
    return client.get(f"/roles/{role_id}")


def create_file(parent: t.Any, child: t.Any) -> File:
    """Create a File instance according to parent child node."""
    user_id = get_auth_status().origin.id
    is_dir = not child.node_type == "file"
    perms = child.permissions if is_dir else parent.permissions
    user_perm = next(
        # pylint: disable=protected-access
        (perm for perm in perms if perm._id == user_id),
        None,
    )
    access = Access()

    if user_perm:
        if child.node_type == "group":
            access.read = user_perm.access in FW_ACCESS_READ_PERM
            access.write = user_perm.access in FW_ACCESS_WRITE_PERM
            access.delete = user_perm.access in FW_ACCESS_DELETE_PERM
        else:
            actions = set()
            for role_id in user_perm.role_ids:
                actions.update(set(get_role(role_id).actions))

            read_actions = CONTAINER_READ_ACTIONS if is_dir else FILE_READ_ACTIONS
            write_actions = CONTAINER_WRITE_ACTIONS if is_dir else FILE_WRITE_ACTIONS
            delete_actions = CONTAINER_DELETE_ACTIONS if is_dir else FILE_DELETE_ACTIONS

            if child.node_type == "project":
                delete_actions = PROJECT_DELETE_ACTIONS

            access.read = read_actions.issubset(actions)
            access.write = write_actions.issubset(actions)
            access.delete = delete_actions.issubset(actions)

    if child.node_type == "file":
        name = child.name
    else:
        name = child.get("label") or child.get("code") or child.get("_id")

    return File(
        name=name,
        access=access,
        modified=child.modified,
        is_dir=is_dir,
        size=child.size if not is_dir else None,
    )
