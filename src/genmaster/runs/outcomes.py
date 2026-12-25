"""What a provider's response counts as, for a live run and for one read after a crash."""

from __future__ import annotations

from typing import Any, Literal

from genmaster.errors import RuntimeOutputValidationError
from genmaster.project.models import RecipeConfig
from genmaster.providers.models import OutcomeKind, ProviderOutcome
from genmaster.schema import validate_runtime_output


def attempt_outcome(
    report: dict[str, Any],
) -> Literal["completed", "cancelled", "failed_validation", "failed_request"]:
    if report["ok"] is True:
        return "completed"
    if report["stage"] == "cancelled":
        return "cancelled"
    if report["stage"] == "validation":
        return "failed_validation"
    return "failed_request"


def judge_response(
    raw_response: str,
    provider_outcome: ProviderOutcome | None,
    *,
    config: RecipeConfig,
    schema: dict[str, Any] | None,
) -> dict[str, Any]:
    """Return the data of the event that ends an attempt whose response arrived.

    The provider's own outcome wins over the text: an incomplete or refused answer that
    still carries text is kept as failed_validation evidence, and an outcome without
    usable text is a failed_request.
    """

    structured_output = config.schema_config.structured_output
    if provider_outcome is not None:
        failure = _provider_outcome_failure(
            provider_outcome, raw_response, structured_output=structured_output
        )
        if failure is not None:
            stage, message, retryable = failure
            report: dict[str, Any] = {"ok": False, "stage": stage, "error": message}
            if retryable is not None:
                report["retryable"] = retryable
            return {"report": report}
    try:
        validated = validate_runtime_output(
            raw_response=raw_response, structured_output=structured_output, schema=schema
        )
    except RuntimeOutputValidationError as error:
        data: dict[str, Any] = {
            "report": {"ok": False, "stage": "validation", "error": str(error)}
        }
        extraction = error.extraction
    else:
        data = {
            "report": {"ok": True, "structured_output": structured_output},
            "parsed_output": validated.output if isinstance(validated.output, dict) else None,
        }
        extraction = validated.extraction
    if extraction is not None:
        data["extraction"] = extraction
    return data


def _provider_outcome_failure(
    provider_outcome: ProviderOutcome,
    raw_text: str,
    *,
    structured_output: bool,
) -> tuple[str, str, bool | None] | None:
    """Map a non-ordinary provider outcome to (stage, message, retryable).

    None means an ordinary completion with usable text, which flows through
    local output validation as before. The classification looks only at the
    provider's own metadata and never lets answer text — not even a valid JSON
    fragment — override an incomplete or refused outcome.
    """

    description = _describe_outcome(provider_outcome)
    if provider_outcome.kind is OutcomeKind.UNSUPPORTED:
        return (
            "request",
            f"Provider returned an unsupported result mode ({description}); GenMaster "
            "consumes one completed text response per row and cannot execute tool calls or "
            "non-text results.",
            False,
        )
    if not raw_text.strip():
        return (
            "request",
            f"Provider response contained no usable text ({description}).",
            False,
        )
    structured_remedy = (
        " Resume the job with `genmaster run resume`, skip it with `genmaster run skip`, "
        "or correct the recipe and create a new run. "
        "Structured output requires a validated export payload."
    )
    if provider_outcome.kind is OutcomeKind.INCOMPLETE:
        return (
            "validation",
            f"Provider reported an incomplete response ({description}). The partial text is "
            "kept as evidence and is not exported."
            + (
                structured_remedy
                if structured_output
                else " Accept it with `genmaster run accept` and a reason, or resume the job."
            ),
            None,
        )
    if provider_outcome.kind is OutcomeKind.REFUSED:
        return (
            "validation",
            f"Provider refused the request ({description}). The response is kept as evidence "
            "and is not exported."
            + (
                structured_remedy
                if structured_output
                else " Accept it with `genmaster run accept` and a reason only if "
                "the refusal is the response you want."
            ),
            None,
        )
    return None


def _describe_outcome(provider_outcome: ProviderOutcome) -> str:
    parts = []
    if provider_outcome.status:
        parts.append(f"status: {provider_outcome.status}")
    if provider_outcome.detail:
        parts.append(f"detail: {provider_outcome.detail}")
    if provider_outcome.response_id:
        parts.append(f"response id: {provider_outcome.response_id}")
    return ", ".join(parts) or "no provider outcome details"
