"""Test ls command."""
# pylint: disable=missing-function-docstring

import typer

from cli.config import Config, save_config


def test_ls_interactive_mode(run, server, mocker):
    api_key = f"localhost:{server.port}:key"
    save_config(Config(api_key=api_key))
    echo_via_pager_mock = mocker.patch.object(
        typer, "echo_via_pager", wraps=typer.echo_via_pager
    )
    server.add_response(
        "/api/resolve",
        {
            "children": [
                {
                    "node_type": "project",
                    "label": "Foo Bar",
                    "modified": "2020-01-01T00:00:00.000000+00:00",
                },
                {
                    "node_type": "file",
                    "name": "foo.txt",
                    "modified": "2020-01-01T00:00:00.000000+00:00",
                },
            ]
        },
        method="POST",
    )

    result = run("ls", "fw://foo")

    assert result.exit_code == 0
    assert result.output == "2020-01-01 00:00  Foo Bar\n2020-01-01 00:00  foo.txt\n"
    assert echo_via_pager_mock.call_count == 1


def test_ls_non_interactive_mode(run, server, mocker):
    api_key = f"localhost:{server.port}:key"
    save_config(Config(api_key=api_key))
    echo_via_pager_mock = mocker.patch.object(
        typer, "echo_via_pager", wraps=typer.echo_via_pager
    )
    server.add_response(
        "/api/resolve",
        {
            "children": [
                {
                    "node_type": "project",
                    "label": "Foo Bar",
                    "modified": "2020-01-01T00:00:00.000000+00:00",
                },
                {
                    "node_type": "file",
                    "name": "foo.txt",
                    "modified": "2020-01-01T00:00:00.000000+00:00",
                },
            ]
        },
        method="POST",
    )

    result = run("--no-interaction", "ls", "fw://foo")

    assert result.exit_code == 0
    assert result.output == "2020-01-01 00:00  Foo Bar\n2020-01-01 00:00  foo.txt\n"
    assert echo_via_pager_mock.call_count == 0
