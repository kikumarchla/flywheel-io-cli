"""Error classes."""

__all__ = ["Abort", "Error", "Exit"]


class Exit(Exception):
    """Exception to exit the application with a specific exit code."""

    def __init__(self, exit_code: int = 0, code: int | None = None) -> None:
        """Initialize with exit code."""
        super().__init__()
        self.exit_code = code if code is not None else exit_code


class Abort(Exception):
    """Exception to abort the application (exit code 1)."""

    pass


class Error(Exception):
    """Application error with a message and exit code."""

    def __init__(self, message: str, exit_code: int = 1) -> None:
        """Initialize with message and exit code."""
        super().__init__(message)
        self.message = message
        self.exit_code = exit_code

    def __str__(self) -> str:
        """Return the error message."""
        return self.message
