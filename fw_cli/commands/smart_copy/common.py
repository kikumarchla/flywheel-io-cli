"""Smart copy common options."""

from typer import Option
from ..utils import lookup_project
from ...state import get_state
from ...exceptions import Error
from fw_core_client import ClientError
from rich import print as rprint
from ...styles import green


def error_if_no_smart_copy():
    """Check if smart copy is available, raise error if not."""
    state = get_state()
    if not state.fw.api_config.features.get('copy_by_reference', False):
        raise Error(f"Smart copy is not available for {state.fw.config.baseurl}")


def set_copyable(project: str, enabled: bool) -> bool:
    """Check if project is copyable."""
    state = get_state()
    proj = lookup_project(project)
    try:
        state.fw.put(f"/projects/{proj.id}", json={'copyable': enabled})
    except ClientError as exc:
        if exc.status_code == 403:
            raise Error(
                "You do not have permission to change settings for "
                f"{proj.parents.group}/{proj.label}"
            ) from exc
    rprint(green("Smart copy is now " + "enabled" if enabled else "disabled"))


def flag_commands(
    enable: str = Option(
        "", '-e', '--enable',help="Enable project copying.", metavar="PROJ"
    ),
    disable: str = Option(
        "", '-d', '--disable',help="Eisable project copying.", metavar="PROJ"
    ),
    ls: str = Option(
        "", '-l', '--list', help="Get copy by reference list", metavar="PROJ"
    ),
) -> None:
    """Smart copy command options."""
    error_if_no_smart_copy()
    state = get_state()
    if enable:
        set_copyable(enable, True)
    elif disable:
        set_copyable(enable, False)
    elif ls:
        proj = lookup_project(project)
        res = state.fw.get(f'/api/projects/{proj.id}/copies')
        # TODO: render
        print(res)
