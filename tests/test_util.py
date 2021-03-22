"""Test utils."""
# pylint: disable=missing-function-docstring,missing-class-docstring
# pylint: disable=too-few-public-methods,missing-class-docstring
import inspect
import os
from pathlib import Path

import pytest
from pydantic import BaseSettings, Field

from cli import utils

from .conftest import format_output


@pytest.mark.parametrize(
    "platform,env,expected",
    [
        ("darwin", dict(HOME="/foo"), "/foo/Library/Application Support/fw"),
        # no XDG_DATA_HOME on darwin so ignore it
        (
            "darwin",
            dict(HOME="/foo", XDG_DATA_HOME="/xdg"),
            "/foo/Library/Application Support/fw",
        ),
        ("linux", dict(HOME="/foo"), "/foo/.local/share/fw"),
        ("linux", dict(HOME="/foo", XDG_DATA_HOME="/xdg"), "/xdg/fw"),
    ],
)
def test_user_data_dir(platform, env, expected, mocker):
    mocker.patch.dict(os.environ, env, clear=True)
    mocker.patch("sys.platform", new=platform)

    data_dir = utils.user_data_dir("fw")

    assert data_dir == Path(expected)


@pytest.mark.parametrize(
    "platform,env,expected",
    [
        # on darwin config dir is same as the data dir
        ("darwin", dict(HOME="/foo"), "/foo/Library/Application Support/fw"),
        ("linux", dict(HOME="/foo"), "/foo/.config/fw"),
        ("linux", dict(HOME="/foo", XDG_CONFIG_HOME="/xdg"), "/xdg/fw"),
    ],
)
def test_config_data_dir(platform, env, expected, mocker):
    mocker.patch.dict(os.environ, env, clear=True)
    mocker.patch("sys.platform", new=platform)

    data_dir = utils.user_config_dir("fw")

    assert data_dir == Path(expected)


def test_document_settings_decorator():
    class Conf(BaseSettings):
        prop1: str = "foo"
        prop2: str
        prop3: str = Field("baz", description="Some desc")

        class Config:
            env_prefix = "PREFIX_"

    @utils.document_settings(Conf)
    def func():
        """Docstring."""

    doc = inspect.getdoc(func)
    expected = """
    Docstring.

    Environment variables:
    - PREFIX_PROP1 [foo]
    - PREFIX_PROP2
    - PREFIX_PROP3: Some desc [baz]
    """
    assert doc == format_output(expected).strip("\n")


def test_document_settings_decorator_empty_class():
    class Conf(BaseSettings):
        pass

    @utils.document_settings(Conf)
    def func():
        """Docstring."""

    doc = inspect.getdoc(func)
    expected = """Docstring."""
    assert doc == format_output(expected).strip("\n")


def test_document_settings_decorator_invalid_class():
    class Conf:
        pass

    with pytest.raises(AssertionError):

        @utils.document_settings(Conf)
        def func():  # pylint: disable=unused-variable
            """Docstring."""
