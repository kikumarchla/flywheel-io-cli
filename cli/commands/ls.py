"""Flywheel CLI ls command."""
import typing as t

import typer
from tabulate import tabulate

from cli.net import get_core_client
from cli.state import state


def command(path: str) -> None:
    """List flywheel containers/files command."""
    client = get_core_client()
    path_as_list = path.strip("fw://").split("/")
    resp = client.post("/resolve", json={"path": path_as_list})

    def rows() -> t.Iterable[t.Tuple[str, str]]:
        for child in resp.children:
            if child.node_type == "file":
                name = child.name
            else:
                name = typer.style(child.label, fg=typer.colors.BLUE)
            yield child.modified.strftime("%Y-%m-%d %H:%M"), name

    echo = typer.echo if state.no_interaction else typer.echo_via_pager
    echo(tabulate(rows(), tablefmt="plain"))  # type: ignore
