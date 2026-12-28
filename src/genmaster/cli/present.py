"""Why a known error matters, what to do next, and the page that says so."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from textwrap import dedent

from genmaster.app.errors import (
    ACTIVE_OR_UNCERTAIN_BATCH,
    AMBIGUOUS_RUN,
    MISSING_KEY,
    PROJECT_NOT_FOUND,
    RECIPE_NOT_FOUND,
    RUN_NOT_FOUND,
    AppError,
)
from genmaster.cli.page import Fact, NextStep, Page
from genmaster.operational import OperationalError
from genmaster.suggest import command, fill_commands, given_names


@dataclass(frozen=True)
class ErrorContext:
    """Why a recognized provider error message matters and what to do next."""

    category: str
    why: str
    next_steps: tuple[str, ...]


def help_examples(*commands: str) -> str:
    return "\b\nExamples:\n" + "\n".join(f"  {command}" for command in commands)


_GEMINI_2_5_LEGACY_404 = ErrorContext(
    category="Gemini 2.5 model not found",
    why=(
        "Gemini 2.5 models are grandfathered to API keys from projects that used them "
        "before; keys created later receive this 404 even though the model still lists."
    ),
    next_steps=("Switch the recipe to a current Gemini 3 model.",),
)

# Each trigger is a tuple of required lowercase substrings; the first entry whose
# substrings all appear wins. Keep triggers specific enough not to fire on a
# neighbouring error family that shares a word.
_ERROR_MESSAGE_TRIGGERS: tuple[tuple[tuple[str, ...], ErrorContext], ...] = (
    (
        ("consecutive row failure limit reached",),
        ErrorContext(
            category="Execution stopped after repeated failures",
            why=("Ten consecutive finished rows failed. In-flight rows finish; "
                 "unstarted rows stay pending."),
            next_steps=(
                "Read the latest error with `genmaster run inspect PROJECT RUN`.",
                "If the recipe caused it, correct the recipe and create a new run. Otherwise "
                "preview a resume with `genmaster run resume PROJECT RUN --dry-run`.",
            ),
        ),
    ),
    (
        ("thinking level", "not supported"),
        ErrorContext(
            category="Unsupported thinking level",
            why=(
                "The provider rejected the recipe's thinking level for this model. "
                "Accepted levels, and whether the field is used at all, depend on the "
                "provider and model; the provider's documentation is the authority."
            ),
            next_steps=(
                "Set thinking_level to a level the provider documents for this model, "
                "or clear it so the provider default applies.",
            ),
        ),
    ),
    (
        ("max_tokens", "max_completion_tokens", "not supported"),
        ErrorContext(
            category="Token limit field rejected",
            why=(
                "The curated output budget is sent as max_tokens on this format, and "
                "the provider rejected it, naming max_completion_tokens instead."
            ),
            next_steps=(
                "Clear generation.max_output_tokens and set max_completion_tokens "
                "under generation.extra_body instead.",
            ),
        ),
    ),
    (("gemini-2.5", "not found"), _GEMINI_2_5_LEGACY_404),
    (("gemini-2.5", "no longer available"), _GEMINI_2_5_LEGACY_404),
    (
        ("moved to generation.extra_body",),
        ErrorContext(
            category="Demoted generation setting",
            why=(
                "seed, cache_enabled, and cache_ttl_seconds left the curated recipe "
                "surface: they are extra settings now, forwarded without "
                "GenMaster owning their meaning."
            ),
            next_steps=(
                "Remove the key from the recipe's generation section; put "
                "provider-specific knobs under generation.extra_body instead.",
            ),
        ),
    ),
    (
        ("unknown", "recipe.yaml"),
        ErrorContext(
            category="Unknown recipe key",
            why=(
                "recipe.yaml is a curated surface: a misspelled or removed key used to "
                "be silently dropped, so the saved recipe never matched the file."
            ),
            next_steps=(
                "Fix or remove the named key in the file.",
            ),
        ),
    ),
    (
        ("is refused for api_format",),
        ErrorContext(
            category="Format does not handle this control",
            why=(
                "Every curated control is either translated exactly for the recipe's "
                "API format or refused; a refused control would otherwise be silently "
                "dropped from the request."
            ),
            next_steps=(
                "Clear the named setting, or choose another API format.",
                "To change the format of a saved recipe: "
                "`genmaster recipe update PROJECT RECIPE --api-format FORMAT --model MODEL "
                "--api-key-env VARIABLE`. If the recipe has a base URL, add --base-url URL "
                "or --clear-base-url.",
            ),
        ),
    ),
    (
        ("schema reference",),
        ErrorContext(
            category="Schema reference that leads nowhere",
            why=(
                "GenMaster checks every response against this schema. With a reference it "
                "cannot follow, the responses would be paid for and could not be checked."
            ),
            next_steps=(
                "Correct the schema file.",
                "Saved recipe: save the corrected file with `genmaster recipe update "
                "PROJECT RECIPE --structured-output --schema FILE`.",
                "Existing run: start a new run after that; a run keeps the schema it was "
                "made with.",
            ),
        ),
    ),
    (
        ("strict_schema requires structured output",),
        ErrorContext(
            category="strict_schema without structured output",
            why=(
                "Strict mode is a property of a structured-output request; without a "
                "schema there is nothing to enforce."
            ),
            next_steps=(
                "Enable structured output with a schema file, or clear strict_schema.",
            ),
        ),
    ),
    (
        ("parameter contract",),
        ErrorContext(
            category="Run predates the current parameter contract",
            why=(
                "A frozen run is never reinterpreted under newer adapter rules; its "
                "artifacts stay readable and exportable."
            ),
            next_steps=("Create a new run from the recipe; the old run stays untouched.",),
        ),
    ),
)


def infer_error_context(message: str) -> ErrorContext | None:
    lowered = message.lower()
    for substrings, context in _ERROR_MESSAGE_TRIGGERS:
        if all(substring in lowered for substring in substrings):
            return context
    return None


def failure_context(
    evidence: OperationalError | None, message: str | None, **known: str | None
) -> ErrorContext | None:
    """Advice on one failure: what its evidence settles, else its own message, else its kind."""
    context = _advice(evidence, message)
    if context is None:
        return None
    if evidence is not None:
        known = {"project": evidence.project, "run": evidence.run, **known}
    return complete_context(context, **known)


def complete_context(context: ErrorContext, **known: str | None) -> ErrorContext:
    """Fill in the commands of this advice; what ``known`` lacks comes from the command line."""
    typed = given_names()
    steps = context.next_steps
    if typed.unsaved_recipe:
        steps = tuple(step for step in steps if " RECIPE" not in step)
    names = {
        "PROJECT": known.get("project") or typed.project,
        "RUN": known.get("run") or typed.run,
        "RECIPE": known.get("recipe") or typed.recipe,
    }
    return replace(context, next_steps=tuple(fill_commands(step, names) for step in steps))


def _advice(evidence: OperationalError | None, message: str | None) -> ErrorContext | None:
    specific = infer_error_context(message or "")
    if evidence is None:
        return specific
    if evidence.kind == "provider_failure" and evidence.required_permission is None:
        if specific is not None:
            return specific
        if evidence.provider_status_code in {401, 403} or "api key not valid" in (
            message or ""
        ).lower():
            return ErrorContext(
                "Provider refused the key",
                "The key is wrong or expired, or it may not use this model or address. A key "
                "saved in the project's .env is used before one in your shell.",
                (
                    "Set the key with "
                    "`genmaster project configure PROJECT --section api-key`.",
                ),
            )
        if (
            evidence.dispatch_certainty == "unknown"
            and evidence.provider_status_code is None
            and "timeout" in (evidence.provider_error_type or "").lower()
        ):
            return ErrorContext(
                "The response did not arrive in time",
                "GenMaster stopped waiting. The provider may have gone on working, so this row "
                "may already be charged.",
                (
                    "To wait longer, preview a resume with "
                    "`genmaster run resume PROJECT RUN --timeout-seconds N --dry-run`. For later "
                    "runs, use `genmaster recipe update PROJECT RECIPE --timeout-seconds N`.",
                ),
            )
    return _operational_error_context(evidence)


def _operational_error_context(evidence: OperationalError) -> ErrorContext | None:
    """Explain ownership and retry evidence without interpreting message substrings."""
    if evidence.kind == "batch_ownership":
        return ErrorContext(
            "Provider batch owns these jobs",
            f"The persisted batch state is {evidence.batch_state}. "
            "Local mutation cannot release provider ownership.",
            (),
        )
    if evidence.kind == "contract_version":
        return ErrorContext(
            "Run predates the current parameter contract",
            "Frozen artifacts stay readable; dispatch requires a new run.",
            ("Create a new run from the corrected recipe.",),
        )
    if evidence.required_permission == "--abandon-batch --yes":
        return ErrorContext(
            "Provider batch ownership",
            "Existing batch work may already be paid for. Recover or reconcile "
            "it before considering the separate abandonment attestation.",
            (),
        )
    if evidence.retry_safety == "resend_safe":
        return ErrorContext(
            "Request did not reach the provider",
            "Connect-stage evidence proves no request bytes were sent.",
            (),
        )
    if evidence.retry_safety == "not_retryable" and evidence.provider_subtype == "permanent":
        return ErrorContext(
            "Provider rejected the request",
            "The request was refused. Correct the named configuration "
            "problem before requesting another execution.",
            (),
        )
    return None


def app_error_context(error: AppError) -> ErrorContext | None:
    known = {name: str(error.details[name]) for name in ("project", "run", "recipe")
             if error.details.get(name)}
    return failure_context(error.operational_error, error.message, **known)


def error_next_steps(error: AppError) -> list[str]:
    if error.next_steps:
        return error.next_steps
    details = error.details
    project = str(details.get("project", "PROJECT"))
    run = str(details.get("run", "RUN"))
    if error.code == PROJECT_NOT_FOUND:
        return [command("project", "list")]
    if error.code == RECIPE_NOT_FOUND:
        return [command("recipe", "list", project)]
    if error.code in {RUN_NOT_FOUND, AMBIGUOUS_RUN}:
        return [command("run", "list", project)]
    if error.code == MISSING_KEY:
        if "project" in details:
            return [command("project", "configure", project, "--section", "api-key")]
        # No project to point at (e.g. a one-shot's project does not exist yet):
        # the message itself names the variable and both remedies.
        return []
    if error.code == ACTIVE_OR_UNCERTAIN_BATCH:
        return [command("run", "batch-collect", project, run)]
    return []


# What the commands that GenMaster suggests are for, by their first words.
_PURPOSES = {
    "project list": "See the projects there are",
    "recipe list": "See the recipes of this project",
    "run list": "See the runs of this project",
    "project configure": "Store the key",
    "run batch-collect": "Collect the batch",
    "run status": "See where the run stands",
    "run inspect": "See what happened",
    "run resolve": "Review the failed rows",
    "run export": "Export the responses",
}


def described(steps: Sequence[str]) -> list[str | NextStep]:
    """Give each bare command the reason to run it."""
    named: list[str | NextStep] = []
    for step in steps:
        if not step.startswith("genmaster "):
            named.append(step)
            continue
        purpose = next((said for words, said in _PURPOSES.items() if f" {words}" in step), None)
        if purpose is None:
            abandoning, resuming = "--abandon-batch" in step, " run resume " in step
            purpose = (
                "Preview giving the batch up" if abandoning
                else "Preview the rows still to send" if resuming
                else "Run this"
            )
        named.append(NextStep(purpose, step))
    return named


def render_app_error(error: AppError) -> None:
    part = Page("Error", error.message, "error")
    context = app_error_context(error)
    steps: list[str | NextStep] = []
    if context is not None:
        rows: list[Fact] = [("Cause", context.category), ("Why it matters", context.why)]
        part.facts("Run", rows)
        steps += context.next_steps
    part.next(steps + described(error_next_steps(error))).show()


def build_root_help_text() -> str:
    return dedent(
        """
        \b
        Repeatable CSV generation follows this model:
          Project -> Recipe -> Sample Set -> Run -> Job -> Attempt

        Guided routes collect input in an interactive terminal: setup, project configure,
        recipe configure, and run resolve. Atomic routes take explicit arguments and flags;
        execution routes use --dry-run to preview provider work, while
        --yes/--force/--allow-partial grant their named permission. JSONL output never grants
        permission.

        \b
        Global options go before the command, for example:
          genmaster --workspace ./genmaster --output jsonl --no-input run start demo --dry-run

        \b
        Start with setup or explicit project and recipe commands. Drill down incrementally:
          genmaster project --help
          genmaster run start --help
        Every action help includes its options and copy-pasteable examples.
        """
    ).strip()
