"""Saved forecasts, approval traces and append-only consumption evidence."""

from __future__ import annotations

import errno
import fcntl
import hashlib
import json
import os
import re
import shlex
import time
from contextlib import contextmanager
from dataclasses import asdict, replace
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any, Callable

from genmaster.app.errors import INVALID_REQUEST, AppError
from genmaster.app.serialization import to_json_value
from genmaster.io import utc_now
from genmaster.project.models import DEFAULT_TIMEOUT_SECONDS
from genmaster.providers.registry import retired_api_format_message
from genmaster.runs.locking import LocalMutationLockError, project_mutation_lock
from genmaster.runs.models import RunManifest
from genmaster.runs.service import fingerprint_intent
from genmaster.runs.storage import RunPaths, read_run_record, workspace_run_roots, write_run_record

if TYPE_CHECKING:
    from genmaster.app import runs, samples

    SpendPlan = (
        runs.ProductionRunPlan | runs.WrapperRunPlan | runs.ResumeRunPlan | samples.SampleRunPlan
    )


def plan_path(workspace: Path, plan_id: str) -> Path:
    if re.fullmatch(r"[0-9a-f]{16}", plan_id) is None:
        raise ValueError("Invalid plan ID; use the ID printed by a saved --dry-run preview.")
    return workspace / "plans" / f"{plan_id}.jsonl"


def read_records(workspace: Path, plan_id: str) -> list[dict]:
    path = plan_path(workspace, plan_id)
    if not path.is_file():
        raise ValueError(f"Saved plan {plan_id!r} is missing; preview again with --dry-run.")
    result = [json.loads(line) for line in path.read_text().splitlines()]
    if not result or any(item.get("id") != plan_id for item in result):
        raise ValueError("Saved plan record has an invalid identity.")
    if result[0]["event"] not in {"previewed", "applied"}:
        raise ValueError("Saved plan must begin with previewed or applied evidence.")
    if result[0]["event"] == "previewed" and result[0].get("format") != 1:
        raise ValueError("Unsupported saved plan format; preview again with --dry-run.")
    if sum(item["event"] == "applied" for item in result) > 1:
        raise ValueError("Saved plan has duplicate application records.")
    bound_fingerprint(result)
    return result


def bound_fingerprint(records: list[dict]) -> str | None:
    """Use an explicitly recorded storage conversion without changing the forecast."""
    original = records[0].get("intent_fingerprint")
    bindings = [record for record in records if record["event"] == "storage_converted"]
    if not bindings:
        return original
    if len(bindings) != 1:
        raise ValueError("Saved plan has duplicate storage conversion records.")
    binding = bindings[0]
    if (
        records[0]["event"] != "previewed"
        or binding.get("prior_intent_fingerprint") != original
        or binding.get("from_storage_format") != "directory"
        or binding.get("to_storage_format") != 1
        or not binding.get("runs")
        or re.fullmatch(r"[0-9a-f]{64}", str(binding.get("intent_fingerprint"))) is None
    ):
        raise ValueError("Saved plan has an invalid storage conversion binding.")
    return binding["intent_fingerprint"]


@contextmanager
def application_lock(workspace: Path, plan_id: str):
    path = plan_path(workspace, plan_id)
    # Never create a missing plan and never replace/truncate its locked inode.
    with path.open("r+") as handle:
        deadline = time.monotonic() + 10
        while True:
            try:
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError as exc:
                if exc.errno not in {errno.EACCES, errno.EAGAIN}:
                    raise
                if time.monotonic() >= deadline:
                    raise LocalMutationLockError(path, 10) from None
                time.sleep(0.05)
        try:
            yield
        finally:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def append_record(workspace: Path, plan_id: str, record: dict) -> None:
    # Caller holds application_lock throughout the operation.
    with plan_path(workspace, plan_id).open("a") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")
        handle.flush()
        os.fsync(handle.fileno())


def apply_line(workspace: Path, plan_id: str, *, headless: bool) -> str:
    """The command that applies a preview, complete for where it will run.

    A terminal asks for approval. Elsewhere nothing can ask, so the line carries --yes.
    """
    words = ["genmaster", "--workspace", str(workspace.resolve()), "run", "apply", "--id", plan_id]
    return shlex.join([*words, "--yes"] if headless else words)


def save_preview(plan: SpendPlan, *, headless: bool = False) -> SpendPlan:
    from secrets import token_hex

    assert plan.approval is not None
    workspace = Path(plan.approval["arguments"]["workspace_root"])
    plan_id = token_hex(8)
    path = plan_path(workspace, plan_id)
    saved = replace(
        plan,
        plan_id=plan_id,
        plan_path=path,
        execution_line=apply_line(workspace, plan_id, headless=headless),
    )
    forecast = {
        "protocol": "genmaster/v3",
        "command": plan.approval["command"],
        "event": "plan",
        "data": to_json_value(saved),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x") as handle:
        handle.write(
            json.dumps(
                {
                    "event": "previewed",
                    "format": 1,
                    "id": plan_id,
                    "created_at": utc_now(),
                    "command": plan.approval["command"],
                    "arguments": plan.approval["arguments"],
                    "intent_fingerprint": plan.approval["intent_fingerprint"],
                    "forecast": forecast,
                }
            )
            + "\n"
        )
    return saved


def command_handlers(command: str) -> tuple[type[Any], Callable[..., Any]]:
    from genmaster.app import runs, samples

    if command == "run.start":
        return runs.StartRunRequest, runs.plan_run_start
    if command == "run.one-shot":
        return runs.OneShotRunRequest, runs.plan_one_shot
    if command == "run.resume":
        return runs.ResumeRunRequest, runs.plan_resume
    if command == "sample.run":
        return samples.SampleRunRequest, samples.plan_sample_run
    raise ValueError(f"Unsupported saved-plan command: {command!r}.")


def request_from_evidence(command: str, arguments: dict, plan_id: str | None) -> Any:
    """Reconstruct the same request for saved application and workflow rechecks."""
    if command == "run.one-shot" and "definition" not in arguments:
        raise ValueError(
            "Saved one-shot preview uses a retired request shape; preview again with --dry-run."
        )
    values = dict(arguments)
    for name in ("workspace_root", "data_path", "schema_path"):
        if values.get(name) is not None:
            values[name] = Path(values[name])
    if "prompt_paths" in values:
        values["prompt_paths"] = [Path(item) for item in values["prompt_paths"]]
    if "definition" in values:
        from genmaster.app.recipes import RecipeDefinition

        definition = dict(values["definition"])
        definition["prompt_paths"] = [Path(item) for item in definition["prompt_paths"]]
        if definition.get("schema_path") is not None:
            definition["schema_path"] = Path(definition["schema_path"])
        values["definition"] = RecipeDefinition(**definition)
    values["plan_id"] = plan_id
    request_type, _ = command_handlers(command)
    return request_type(**values)


def application_request(workspace: Path, plan_id: str):
    origin = read_records(workspace, plan_id)[0]
    arguments = origin["arguments"]
    if Path(arguments["workspace_root"]).resolve() != workspace.resolve():
        raise ValueError("Saved plan belongs to a different workspace.")
    request = request_from_evidence(
        origin["command"], {**arguments, "workspace_root": workspace}, plan_id
    )
    return request, origin["command"]


def load_application(
    workspace: Path, plan_id: str, *, headless: bool = False
) -> tuple[SpendPlan, bool]:
    try:
        origin = read_records(workspace, plan_id)[0]
        arguments, command = origin["arguments"], origin["command"]
        if Path(arguments["workspace_root"]).resolve() != workspace.resolve():
            raise ValueError("Saved plan belongs to a different workspace.")
        receipt = lookup_evidence(workspace, plan_id, command, arguments)
        consumed = receipt is not None
        if receipt:
            from genmaster.app import runs, samples

            # A receipt identifies completed work. Read its original arguments without
            # admitting them through the current authoring request constructor.
            values = {**arguments, "plan_id": plan_id}
            for name in ("workspace_root", "data_path", "schema_path"):
                if values.get(name) is not None:
                    values[name] = Path(values[name])
            if "prompt_paths" in values:
                values["prompt_paths"] = [Path(item) for item in values["prompt_paths"]]
            recorded = SimpleNamespace(**values)
            builders = {
                "run.start": runs._replayed_start_plan,
                "run.one-shot": runs._replayed_one_shot_plan,
                "run.resume": runs._replayed_resume_plan,
                "sample.run": samples._replayed_sample_plan,
            }
            plan = builders[command](recorded, receipt)
        else:
            refuse_removed_arguments(arguments)
            request, command = application_request(workspace, plan_id)
            _, planner = command_handlers(command)
            plan = planner(request)
        return replace(
            plan,
            plan_id=plan_id,
            plan_path=plan_path(workspace, plan_id),
            execution_line=apply_line(workspace, plan_id, headless=headless),
        ), consumed
    except (OSError, ValueError, KeyError, TypeError, AttributeError, StopIteration) as exc:
        raise AppError(INVALID_REQUEST, str(exc)) from exc


def execute_application(plan: SpendPlan, progress_callback=None):
    from genmaster.app import runs, samples

    if plan.approval and plan.approval.get("plan_id"):
        approval = plan.approval
        receipt = lookup_evidence(
            Path(approval["arguments"]["workspace_root"]), approval["plan_id"],
            approval["command"], approval["arguments"],
        )
        if receipt:
            return recovered_result(approval["command"], receipt)
    if isinstance(plan, runs.ProductionRunPlan):
        return runs.execute_run_start(plan, progress_callback)
    if isinstance(plan, runs.WrapperRunPlan):
        return runs.execute_one_shot(plan, progress_callback)
    if isinstance(plan, runs.ResumeRunPlan):
        return runs.execute_resume(plan, progress_callback)
    return samples.execute_sample_run(plan, progress_callback=progress_callback)


def recovered_result(command: str, receipt: dict):
    from genmaster.app import runs, samples

    roots = [Path(root) for root in receipt["run_roots"]]
    root = roots[0]
    if command == "sample.run":
        comparison = receipt.get("comparison_root")
        comparison_root = Path(comparison) if comparison else samples._recorded_comparison(roots)
        comparison_path = comparison_root / "comparison.xlsx" if comparison_root else None
        if comparison_path and not comparison_path.is_file():
            comparison_root = comparison_path = None
        manifest = read_run_record(root)
        return samples.SampleRunResult(
            root.parents[1].name, manifest["sample_set_name"],
            [samples._sample_run_item(item) for item in roots],
            comparison_root, comparison_path, request_reused=True,
        )
    result = replace(runs._production_result(root, processed_job_ids=[]), request_reused=True)
    if command == "run.one-shot":
        return runs.WrapperRunResult(root.parents[1].name, root.parents[1], result)
    if command == "run.resume":
        return runs.ResumeRunResult(
            result.project_name, result.run_name, [], result.job_counts, result.run_state,
            result.next_action, result.run_path, result.log_path, executed=False,
            request_reused=True, execution_stop=result.execution_stop,
            empty_target_reason="This plan was already applied; no requests dispatched.",
        )
    return result


def normalized_arguments(request: Any) -> dict[str, Any]:
    """Normalize supported request arguments for creation and approval evidence."""
    data = asdict(request)
    data.pop("plan_id", None)
    # Previews saved before these settings existed do not name them, so ordinary ones are left out.
    definition = data.get("definition")
    if definition and definition["timeout_seconds"] == DEFAULT_TIMEOUT_SECONDS:
        del definition["timeout_seconds"]
    for name in ("timeout_seconds", "sheet"):
        if data.get(name, 0) is None:
            del data[name]

    def normalize(value):
        if isinstance(value, Path):
            return str(value.resolve())
        if isinstance(value, list):
            return [normalize(item) for item in value]
        if isinstance(value, dict):
            return {key: normalize(item) for key, item in value.items()}
        return value

    return {key: normalize(value) for key, value in data.items()}


def lookup(request: Any, command: str) -> dict[str, Any] | None:
    if request.plan_id is None:
        return None
    return lookup_evidence(
        request.workspace_root, request.plan_id, command, normalized_arguments(request)
    )


def refuse_removed_arguments(arguments: dict) -> None:
    if "authorize_respend" in arguments or arguments.get("scope") in {"failed", "all"}:
        raise ValueError(
            "Saved preview uses removed resume arguments; preview again with --dry-run."
        )

    def check(value: Any) -> None:
        if isinstance(value, dict):
            for key, item in value.items():
                if key == "api_format" and (message := retired_api_format_message(item)):
                    raise ValueError(f"Saved preview uses a retired format name. {message}")
                check(item)
        elif isinstance(value, list):
            for item in value:
                check(item)

    check(arguments)


def _run_is_on_disk(workspace: Path, root: Path, command: str) -> bool:
    """Whether a run recorded as made is there.

    A preview is recorded as applied just before its run is published, both under one lock. A
    reader that finds no run waits for that lock and looks again before calling it missing.
    """
    manifest = RunPaths.for_root(root).manifest_file
    if manifest.is_file():
        return True
    # run one-shot makes the project as well, so it holds the workspace's lock instead.
    holder = workspace if command == "run.one-shot" else root.parents[1]
    if holder.is_dir():
        with project_mutation_lock(holder):
            pass
    return manifest.is_file()


def _recorded_root(root: Path) -> Path:
    """The folder a record means. 0.5.0 wrote a run's name with the spaces it was typed with."""

    stripped = root.with_name(root.name.strip())
    return stripped if not root.exists() and stripped.exists() else root


def lookup_evidence(workspace: Path, plan_id: str, command: str, arguments: dict) -> dict | None:
    """Locate receipts or surviving approval traces using original saved identity."""
    saved = read_records(workspace, plan_id)
    preview = next((item for item in saved if item["event"] == "previewed"), None)
    applied = next((item for item in saved if item["event"] == "applied"), None)
    if applied:
        origin = preview or applied
        trace = {
            "plan_id": plan_id,
            "route": "plan",
            "command": origin["command"],
            "arguments": origin["arguments"],
            "intent_fingerprint": origin.get("intent_fingerprint"),
            "approved_at": applied["at"],
            "run_roots": applied["runs"],
        }
        compared = next((item for item in saved if item["event"] == "compared"), None)
        if compared:
            trace["comparison_root"] = str(Path(compared["path"]).parent)
    else:
        trace = None
        # Surviving traces protect a plan whose application record was lost.
        for root in workspace_run_roots(workspace):
            path = RunPaths.for_root(root).manifest_file
            manifest = read_run_record(root)
            for candidate in [manifest.get("approval"), *manifest.get("approval_history", [])]:
                if candidate and candidate.get("plan_id") == plan_id:
                    trace = {
                        **candidate,
                        "run_roots": candidate.get("run_roots", [str(path.parent)]),
                    }
                    break
            if trace:
                break
        if trace is None:
            return None
    trace["run_roots"] = [str(_recorded_root(Path(root))) for root in trace["run_roots"]]
    if trace["command"] != command or trace["arguments"] != arguments:
        raise ValueError("Applied plan arguments changed; preview again with --dry-run.")
    for root in trace["run_roots"]:
        if not _run_is_on_disk(workspace, Path(root), command):
            raise ValueError(
                "Applied plan has missing run artifacts; replay cannot create replacements. "
                "Inspect remaining artifacts, then preview new work separately."
            )
        if command == "run.resume":
            history = read_run_record(Path(root)).get("approval_history", [])
            if plan_id not in {item.get("plan_id") for item in history}:
                # The run keeps the approval before anything is sent under it.
                raise ValueError(
                    f"Preview {plan_id!r} is recorded as applied to run {Path(root).name}, and "
                    "that run has no record of it, so nothing was sent there for it. "
                    "Preview again with --dry-run."
                )
        else:
            record = read_run_record(Path(root))
            owner = record.get("plan_id") or (record.get("approval") or {}).get("plan_id")
            if owner != plan_id:
                raise ValueError(
                    f"Preview {plan_id!r} is recorded as applied to run {Path(root).name}, and "
                    "that run belongs to another preview. This one has no run of its own to show. "
                    "Preview again with --dry-run."
                )
    folders = [Path(root).stat() for root in trace["run_roots"]]
    if len({(folder.st_dev, folder.st_ino) for folder in folders}) < len(folders):
        # 0.5.0 took two spellings of one name for two names, and stopped at the second run.
        raise ValueError(
            f"Preview {plan_id!r} is recorded as applied to two runs in one folder, "
            f"{trace['run_roots'][0]}, so it was not finished. Look at the run that is there, then "
            "preview again with --dry-run."
        )
    return trace


def inputs_digest(*paths: Path | None) -> str:
    """One value for the content of these files, and of every file in these folders."""
    digest = hashlib.sha256()
    for path in paths:
        if path is None:
            continue
        for file in sorted(path.rglob("*")) if path.is_dir() else [path]:
            if file.is_file():
                digest.update(str(file).encode() + b"\0")
                digest.update(hashlib.sha256(file.read_bytes()).digest())
    return digest.hexdigest()


def refuse_changed_inputs(before: str, *paths: Path | None) -> None:
    """A preview and the identity saved with it must come from the same inputs."""
    if inputs_digest(*paths) != before:
        raise ValueError(
            "The data or a recipe changed while this preview was being made; "
            "preview again with --dry-run."
        )


def recheck(plan: SpendPlan, current: SpendPlan, *, changed: str) -> None:
    """Refuse to send when the approved plan and the same plan made now would differ."""
    assert plan.approval is not None and current.approval is not None
    if current.approval["intent_fingerprint"] != plan.approval["intent_fingerprint"]:
        raise ValueError(changed)


def still_approved(
    approval: dict[str, Any] | None, intent: Callable[[Path, dict[str, Any]], str]
) -> Callable[[Path], None] | None:
    """A check of the project folder a run is made from: it holds what was approved."""
    if approval is None:
        return None

    def check(project_root: Path) -> None:
        arguments = approval["arguments"]
        current = fingerprint_intent({
            "arguments": arguments,
            "command": approval["command"],
            "intent": intent(project_root, arguments),
        })
        if current != approval["intent_fingerprint"]:
            raise ValueError(
                "The data or a recipe changed while this was being applied, so nothing was sent; "
                "preview again with --dry-run."
            )

    return check


def held_back(plan: SpendPlan, recipe_name: str | None = None) -> set[str]:
    """The jobs that must not be sent: what was shown for approval said they would stay."""
    return {item.row for item in plan.unsendable_rows if recipe_name in {None, item.recipe_name}}


def told_to_stay(request: Any) -> dict[tuple[str, str], str]:
    """The rows, by job and recipe, that the saved preview being applied said would not be sent.

    They stay behind even when what stopped them is gone, such as a missing file that arrived.
    """
    if not request.plan_id:
        return {}
    told = approved_forecast(request.workspace_root, request.plan_id).get("unsendable_rows")
    if not isinstance(told, list):
        raise ValueError(
            "The saved preview does not say which rows would not be sent; "
            "preview again with --dry-run."
        )
    return {
        (item["row"], item["recipe_name"]): f"{item['reason']}, when this was previewed"
        for item in told
    }


def previewed(request: Any, field: str) -> Any:
    """What the saved preview being applied showed for one field; None without a preview."""

    if not request.plan_id:
        return None
    return approved_forecast(request.workspace_root, request.plan_id).get(field)


def approved_forecast(workspace: Path, plan_id: str) -> dict[str, Any]:
    """What the preview said when it was approved; empty when no preview was recorded."""
    return read_records(workspace, plan_id)[0].get("forecast", {}).get("data", {})


def preview_fields(request: Any, command: str, intent: str) -> dict[str, Any]:
    arguments = normalized_arguments(request)
    fingerprint = fingerprint_intent({"arguments": arguments, "command": command, "intent": intent})
    if request.plan_id:
        saved = read_records(request.workspace_root, request.plan_id)
        checked = bound_fingerprint(saved)
        if checked != fingerprint:
            raise ValueError(
                "Previewed intent changed; preview again with --dry-run before spending."
            )
    return {
        "approval": {
            "plan_id": request.plan_id,
            "route": "plan" if request.plan_id else "pending",
            "command": command,
            "arguments": arguments,
            "intent_fingerprint": fingerprint,
        }
    }


def trace(approval: dict[str, Any], roots: list[Path]) -> dict[str, Any]:
    result = {**approval, "approved_at": approval.get("approved_at") or utc_now()}
    result.pop("application_route", None)
    if result["route"] == "pending":
        result["route"] = "yes"
    if result["command"] == "sample.run":
        result["run_roots"] = [str(root.resolve()) for root in roots]
    return result


def consume(workspace: Path, approval: dict[str, Any], roots: list[Path]) -> dict[str, Any]:
    result = trace(approval, roots)
    if approval["plan_id"]:
        append_record(
            workspace,
            approval["plan_id"],
            {
                "event": "applied",
                "id": approval["plan_id"],
                "at": result["approved_at"],
                "route": approval.get("application_route", "yes"),
                "runs": [str(root.resolve()) for root in roots],
            },
        )
    result.pop("application_route", None)
    return result


def append_run_approval(run_root: Path, trace: dict[str, Any]) -> None:
    """Keep a later approval without replacing creation provenance; caller holds the run lock."""
    manifest = RunManifest.model_validate(read_run_record(run_root))
    manifest.approval_history.append(trace)
    write_run_record(run_root, manifest.model_dump(mode="json"))


def replay_fields(request: Any, command: str, receipt: dict[str, Any]) -> dict[str, Any]:
    return {"approval": receipt}
