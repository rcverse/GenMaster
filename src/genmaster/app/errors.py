"""Terminal-independent application errors with stable machine codes."""

from __future__ import annotations

from typing import TypeAlias

from genmaster.operational import OperationalError

ErrorDetail: TypeAlias = str | int | float | bool | None | list[str] | dict[str, int]

INTERRUPTED = "interrupted"
INVALID_REQUEST = "invalid_request"
ACTIVE_OR_UNCERTAIN_BATCH = "active_or_uncertain_batch"
AMBIGUOUS_RUN = "ambiguous_run"
MISSING_KEY = "missing_key"
NEEDS_TERMINAL = "needs_terminal"
PARTIAL_EXPORT_REQUIRED = "partial_export_required"
PROVIDER_FAILURE = "provider_failure"
PROJECT_ALREADY_EXISTS = "project_already_exists"
PROJECT_NOT_FOUND = "project_not_found"
RECIPE_ALREADY_EXISTS = "recipe_already_exists"
RECIPE_NOT_FOUND = "recipe_not_found"
RUN_NOT_FOUND = "run_not_found"
SAMPLE_SET_ALREADY_EXISTS = "sample_set_already_exists"
SAMPLE_SET_NOT_FOUND = "sample_set_not_found"
SHEET_REQUIRED = "sheet_required"


class AppError(ValueError):
    """An expected use-case failure suitable for human or machine presentation."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        details: dict[str, ErrorDetail] | None = None,
        operational_error: OperationalError | None = None,
        next_steps: list[str] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details or {}
        self.operational_error = operational_error
        self.next_steps = next_steps or []
