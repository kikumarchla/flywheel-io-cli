"""Flywheel CLI models."""
# pylint: disable=too-few-public-methods
import typing as t

from pydantic import BaseModel  # pylint: disable=no-name-in-module

CommandFunctionType = t.TypeVar("CommandFunctionType", bound=t.Callable[..., t.Any])


class UserInfo(BaseModel):
    """User info model."""

    email: str
    firstname: str
    lastname: str


class DeviceInfo(BaseModel):
    """Device info model."""

    type: str
    label: str


class AuthStatus(BaseModel):
    """Auth status model.

    Contains information about the user/device.
    """

    is_admin: bool
    is_device: bool
    info: t.Union[DeviceInfo, UserInfo]
    roles: t.List[str]


class Login(BaseModel):
    """Login model."""

    api_key: str
    api_version: str
    auth_status: AuthStatus
    site: str
    updated_at: int
