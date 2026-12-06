"""Exception types. The UI / API layer maps each one to a user-facing message."""


class IntakeError(Exception):
    """Base class for all expected, user-correctable errors."""


class ValidationError(IntakeError):
    """Bad input (wrong number of files, unsupported type, empty file, bad value)."""


class AccessDenied(IntakeError):
    """Role or review-status gate failed. Equivalent to HTTP 403."""


class WorkflowError(IntakeError):
    """Action is not allowed from the matter's current state."""


class LegalAdviceBlocked(IntakeError):
    """Generated text contained legal advice / liability language (NFR-06)."""
