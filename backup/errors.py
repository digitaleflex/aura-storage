"""Backup domain errors."""


class BackupError(Exception):
    def __init__(self, message: str, *, code: str = "BACKUP_ERROR") -> None:
        super().__init__(message)
        self.code = code


class NotFoundError(BackupError):
    def __init__(self, message: str, *, code: str = "NOT_FOUND") -> None:
        super().__init__(message, code=code)


class ConflictError(BackupError):
    def __init__(self, message: str, *, code: str = "CONFLICT") -> None:
        super().__init__(message, code=code)


class ValidationError(BackupError):
    def __init__(self, message: str, *, code: str = "VALIDATION_ERROR") -> None:
        super().__init__(message, code=code)