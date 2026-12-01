from __future__ import annotations


class ThreadsError(Exception):
    """Base error; exit_code maps to the process exit status."""

    def __init__(self, message: str, exit_code: int = 1):
        super().__init__(message)
        self.exit_code = exit_code


class UsageError(ThreadsError):
    def __init__(self, message: str):
        super().__init__(message, exit_code=2)


class NotFoundError(ThreadsError):
    def __init__(self, message: str):
        super().__init__(message, exit_code=3)


class LoginWallError(ThreadsError):
    def __init__(self, message: str = "content is private or requires login"):
        super().__init__(message, exit_code=4)


class RateLimitError(ThreadsError):
    def __init__(self, message: str = "rate limited"):
        super().__init__(message, exit_code=5)


class NetworkError(ThreadsError):
    def __init__(self, message: str):
        super().__init__(message, exit_code=6)
