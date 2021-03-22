"""Test ls command."""
# pylint: disable=missing-function-docstring,unused-argument,redefined-outer-name

import pytest
import typer

from .conftest import format_output

ROLES = dict(
    admin=dict(
        actions=[
            "containers_view_metadata",
            "containers_create_hierarchy",
            "containers_modify_metadata",
            "containers_delete_hierarchy",
            "containers_delete_project",
            "files_view_metadata",
            "files_view_contents",
            "files_download",
            "files_create_upload",
            "files_modify_metadata",
            "files_delete_non_device_data",
            "files_delete_device_data",
            "project_permissions_view",
            "project_permissions_manage",
        ]
    ),
    rw=dict(
        actions=[
            "containers_create_hierarchy",
            "containers_modify_metadata",
            "containers_view_metadata",
            "files_create_upload",
            "files_download",
            "files_modify_metadata",
            "files_view_contents",
            "files_view_metadata",
        ]
    ),
    ro=dict(
        actions=[
            "containers_view_metadata",
            "files_view_metadata",
            "files_view_contents",
            "files_download",
        ]
    ),
)


@pytest.fixture(scope="function")
def roles_mock(server):
    for role_id, resp in ROLES.items():
        server.add_response(f"/api/roles/{role_id}", resp)


def test_ls_root(run, as_user, server):
    server.add_response(
        "/api/resolve",
        dict(
            path=[],
            children=[
                dict(
                    node_type="group",
                    _id="group id admin",
                    modified="2020-01-01T00:00:00.000000+00:00",
                    permissions=[dict(_id=as_user["email"], access="admin")],
                ),
                dict(
                    node_type="group",
                    label="Group rw",
                    modified="2020-01-01T00:00:00.000000+00:00",
                    permissions=[dict(_id=as_user["email"], access="rw")],
                ),
                dict(
                    node_type="group",
                    label="Group ro",
                    modified="2020-01-01T00:00:00.000000+00:00",
                    permissions=[dict(_id=as_user["email"], access="ro")],
                ),
            ],
        ),
        method="POST",
    )

    result = run("ls fw://foo")

    assert result.exit_code == 0
    expected = """
    Access      Size  Date Modified     Name
    rwd            -  2020-01-01 00:00  group id admin
    rw-            -  2020-01-01 00:00  Group rw
    r--            -  2020-01-01 00:00  Group ro
    """
    assert result.output == format_output(expected)


def test_ls_group(run, as_user, server, roles_mock):
    server.add_response(
        "/api/resolve",
        dict(
            path=[
                dict(
                    node_type="group",
                    label="Group",
                    modified="2020-01-01T00:00:00.000000+00:00",
                    permissions=[dict(_id=as_user["email"], access="admin")],
                )
            ],
            children=[
                dict(
                    node_type="project",
                    label=f"Project {access}",
                    modified="2020-01-01T00:00:00.000000+00:00",
                    permissions=[dict(_id=as_user["email"], role_ids=[access])],
                )
                for access in ("admin", "rw", "ro")
            ],
        ),
        method="POST",
    )

    result = run("ls group")

    assert result.exit_code == 0
    expected = """
    Access      Size  Date Modified     Name
    rwd            -  2020-01-01 00:00  Project admin
    rw-            -  2020-01-01 00:00  Project rw
    r--            -  2020-01-01 00:00  Project ro
    """
    assert result.output == format_output(expected)


def test_ls_project(run, as_user, server, roles_mock):
    server.add_response(
        "/api/resolve",
        dict(
            path=[
                dict(
                    node_type="group",
                    label="Group",
                    modified="2020-01-01T00:00:00.000000+00:00",
                    permissions=[dict(_id=as_user["email"], access="admin")],
                ),
                dict(
                    node_type="project",
                    label="Project",
                    modified="2020-01-01T00:00:00.000000+00:00",
                    permissions=[dict(_id=as_user["email"], role_ids=["rw"])],
                ),
            ],
            children=[
                *[
                    dict(
                        node_type="subject",
                        modified="2020-01-01T00:00:00.000000+00:00",
                        permissions=[dict(_id=as_user["email"], role_ids=["ro"])],
                        **subj,
                    )
                    for subj in (
                        dict(label="subj label"),
                        dict(code="subj code"),
                        dict(_id="subj_id"),
                    )
                ],
                dict(
                    node_type="file",
                    name="File 1",
                    size=2000,
                    modified="2020-01-01T00:00:00.000000+00:00",
                ),
            ],
        ),
        method="POST",
    )

    result = run("ls fw://foo")

    assert result.exit_code == 0
    expected = """
    Access      Size  Date Modified     Name
    r--            -  2020-01-01 00:00  subj label
    r--            -  2020-01-01 00:00  subj code
    r--            -  2020-01-01 00:00  subj_id
    rw-         2.0K  2020-01-01 00:00  File 1
    """
    assert result.output == format_output(expected)


def test_ls_no_paginator_when_fit_into_terminal(run, as_user, server, mocker):
    mocker.patch("typer.get_terminal_size", return_value=(100, 11))
    echo_via_pager_mock = mocker.patch.object(
        typer, "echo_via_pager", wraps=typer.echo_via_pager
    )
    server.add_response(
        "/api/resolve",
        dict(
            path=[],
            children=[
                dict(
                    node_type="group",
                    label=f"Group {i}",
                    modified="2020-01-01T00:00:00.000000+00:00",
                    permissions=[dict(_id=as_user["email"], access="admin")],
                )
                for i in range(10)
            ],
        ),
        method="POST",
    )

    result = run("ls group")

    assert result.exit_code == 0
    assert echo_via_pager_mock.call_count == 0


def test_ls_paginator_when_not_fit_into_terminal(run, as_user, server, mocker):
    echo_via_pager_mock = mocker.patch.object(
        typer, "echo_via_pager", wraps=typer.echo_via_pager
    )
    mocker.patch("typer.get_terminal_size", return_value=(100, 9))
    server.add_response(
        "/api/resolve",
        dict(
            path=[],
            children=[
                dict(
                    node_type="group",
                    label=f"Group {i}",
                    modified="2020-01-01T00:00:00.000000+00:00",
                    permissions=[dict(_id=as_user["email"], access="admin")],
                )
                for i in range(10)
            ],
        ),
        method="POST",
    )

    result = run("ls group")

    assert result.exit_code == 0
    assert echo_via_pager_mock.call_count == 1


def test_ls_no_paginator_in_non_interactive_mode(run, as_user, server, mocker):
    echo_via_pager_mock = mocker.patch.object(
        typer, "echo_via_pager", wraps=typer.echo_via_pager
    )
    mocker.patch("typer.get_terminal_size", return_value=(100, 9))
    server.add_response(
        "/api/resolve",
        dict(
            path=[],
            children=[
                dict(
                    node_type="group",
                    label=f"Group {i}",
                    modified="2020-01-01T00:00:00.000000+00:00",
                    permissions=[dict(_id=as_user["email"], access="admin")],
                )
                for i in range(10)
            ],
        ),
        method="POST",
    )

    result = run("--no-interaction ls group")

    assert result.exit_code == 0
    assert echo_via_pager_mock.call_count == 0


def test_ls_not_logged_in(run):
    result = run("ls fw://foo")

    assert result.exit_code == 1
    assert result.output == "ERROR: Not logged in.\n"


def test_ls_empty_container(run, as_user, server):
    server.add_response(
        "/api/resolve",
        dict(path=[], children=[]),
        method="POST",
    )

    result = run("ls fw://foo")

    assert result.exit_code == 0
    assert result.output == "Nothing to show.\n"
