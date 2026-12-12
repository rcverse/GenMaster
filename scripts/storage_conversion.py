"""Repository-only storage conversion; never imported by product runtime.

The archived pre-storage code computes the historical read projection and plan
fingerprints. It runs read-only, with credential checks disabled and no provider
clients. This avoids keeping directory-format readers in the product package.
"""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path
from shutil import copy2, copytree, rmtree

from genmaster.app import runs
from genmaster.io import read_yaml_file, utc_now
from genmaster.project.models import RecipeConfig
from genmaster.runs.service import fingerprint_intent
from genmaster.runs.storage import RunStorage

BASELINE = "d811865"

_WORKER = r"""
import importlib.util
import json
import sys
from dataclasses import asdict
from pathlib import Path
from types import SimpleNamespace
from genmaster.app import runs, samples
from genmaster.app.serialization import to_json_value
from genmaster.csv_input import read_csv_headers
from genmaster.io import read_json_file
from genmaster.project.paths import RunPaths
from genmaster.runs import service, state, batch
from genmaster.providers import keys

# Planning needs only a presence forecast; conversion uses neither that forecast
# nor credential values. Never inspect project .env or inherited key variables.
keys.is_credential_configured = lambda *a, **k: False
runs.is_credential_configured = keys.is_credential_configured
samples.is_credential_configured = keys.is_credential_configured
inputs = json.load(sys.stdin)
workspace = Path(inputs["workspace"])
if "legacy_plan" in inputs:
    spec = importlib.util.spec_from_file_location("baseline_conversion", inputs["legacy_script"])
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    json.dump({"fingerprint": module.current_unused(workspace, inputs["legacy_plan"])}, sys.stdout)
    sys.exit(0)
output = {"runs": {}, "plans": {}}
manifest_files = ([Path(root) / "run_manifest.json" for root in inputs["run_roots"]]
                  if "run_roots" in inputs else
                  sorted(workspace.glob("projects/*/runs/*/run_manifest.json")))
for manifest_file in manifest_files:
    root = manifest_file.parent
    paths = RunPaths.for_root(root)
    service.validate_run_fingerprint(root)
    frozen = state.load_run_recipe_configs(paths)
    batch_manifest = batch.load_batch_manifest(paths)
    if batch_manifest:
        if message := batch.legacy_uncertain_message(batch_manifest):
            raise ValueError(message)
        batch._validate_persisted_batch_binding(root, SimpleNamespace(
            api_format=frozen[read_json_file(manifest_file)["recipe_name"]].generation.api_format
        ), batch_manifest)
    attempts = []
    jobs = state.project_job_manifests(paths)
    for job in jobs:
        for attempt in sorted((paths.job_root(job.job_id) / "attempts").glob("attempt_*")):
            record = {"job_id": job.job_id, "attempt_id": attempt.name,
                      "report": state.projected_attempt_report(attempt),
                      "terminal_original": (attempt / "validation_report.json").is_file()}
            for name, filename in [("request", "request_payload.json"),
                                   ("dispatch", "dispatch_marker.json"),
                                   ("outcome", "provider_outcome.json"),
                                   ("parsed", "parsed_output.json")]:
                if (attempt / filename).is_file():
                    record[name] = read_json_file(attempt / filename)
            if (attempt / "raw_response.txt").is_file():
                record["raw_response"] = (attempt / "raw_response.txt").read_text()
            attempts.append(record)
    output["runs"][str(root)] = {
        "manifest": read_json_file(manifest_file),
        "jobs": [job.model_dump(mode="json") for job in jobs],
        "attempts": attempts, "headers": read_csv_headers(paths.input_dir / "source.csv"),
        "configs": {name: config.model_dump(mode="json", by_alias=True)
                    for name, config in frozen.items()},
        "batch": batch_manifest.model_dump(mode="json") if batch_manifest else None,
    }
for record in inputs["plans"]:
    command = record["command"]
    values = dict(record["arguments"])
    for key in ("workspace_root", "data_path", "schema_path"):
        if values.get(key) is not None:
            values[key] = Path(values[key])
    if "prompt_paths" in values:
        values["prompt_paths"] = [Path(path) for path in values["prompt_paths"]]
    request_type, planner = {
        "run.start": (runs.StartRunRequest, runs.plan_run_start),
        "run.one-shot": (runs.OneShotRunRequest, runs.plan_one_shot),
        "run.resume": (runs.ResumeRunRequest, runs.plan_resume),
        "sample.run": (samples.SampleRunRequest, samples.plan_sample_run),
    }[command]
    planned = planner(request_type(**values))
    item = {"fingerprint": planned.approval["intent_fingerprint"]}
    if command == "run.resume":
        item.update(run_root=str(planned.run_root), targets=planned.target_job_ids,
                    authorized=planned.authorized_respend_job_ids,
                    batch_action=planned.batch_action)
    output["plans"][record["id"]] = item
json.dump(output, sys.stdout)
"""


def historical_snapshot(
    workspace: Path, unused_records: list[dict], *, legacy_plan=None,
    run_roots: list[Path] | None = None,
) -> dict:
    """Read the actual approved directory-format implementation in isolation."""
    repo = Path(__file__).resolve().parents[1]
    archived = subprocess.run(
        ["git", "archive", BASELINE, "src", "scripts/legacy_conversion.py"],
        cwd=repo,
        capture_output=True,
        check=True,
    ).stdout
    with tempfile.TemporaryDirectory(prefix="genmaster-conversion-baseline-") as temporary:
        checkout = Path(temporary)
        with tarfile.open(fileobj=io.BytesIO(archived)) as archive:
            archive.extractall(checkout, filter="data")
        environment = {
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
            "PYTHONPATH": str(checkout / "src"),
            "TERM": "dumb",
        }
        inputs = {"workspace": str(workspace), "plans": unused_records}
        if run_roots is not None:
            inputs["run_roots"] = [str(root) for root in run_roots]
        if legacy_plan is not None:
            inputs.update(
                legacy_plan=legacy_plan,
                legacy_script=str(checkout / "scripts/legacy_conversion.py"),
            )
        result = subprocess.run(
            [sys.executable, "-c", _WORKER],
            env=environment,
            input=json.dumps(inputs),
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode:
            raise ValueError("Historical storage validation refused: " + result.stderr[-3000:])
        return json.loads(result.stdout)


def normalize_attachment_config(raw: dict) -> dict:
    value = json.loads(json.dumps(raw))
    input_config = value.get("input", {})
    singular = input_config.pop("attachment_path_field", None)
    if singular is not None and not input_config.get("attachment_path_fields"):
        input_config["attachment_path_fields"] = [singular]
    return value


def _converted_batch_request(request: dict, attempt: dict | None) -> dict:
    """Keep known collection evidence on its one canonical preparation record."""
    if attempt is None or "request" not in attempt:
        return request
    evidence = attempt["request"]
    for key in (
        "job_id", "request_text", "system_instruction", "parameters", "parameter_contract_version"
    ):
        unavailable = (
            key in {"parameters", "parameter_contract_version"} and request.get(key) is None
        )
        if key in evidence and not unavailable and evidence[key] != request[key]:
            raise ValueError(
                f"Batch collection request differs for job {request['job_id']}: {key}."
            )
    parts = evidence.get("file_parts", request["file_parts"])
    if len(parts) != len(request["file_parts"]):
        raise ValueError(f"Batch collection file parts differ for job {request['job_id']}.")
    for saved, recorded in zip(parts, request["file_parts"], strict=True):
        for key, value in recorded.items():
            if value is not None and saved.get(key) != value:
                raise ValueError(
                    f"Batch collection file part differs for job {request['job_id']}: {key}."
                )
    return {
        **request,
        **{key: value for key, value in evidence.items() if key != "source_row_data"},
    }


def _stage_run(stage: Path, original: Path, historical: dict, manifest: dict) -> RunStorage:
    store = RunStorage(stage)
    old_multi = (original / "configs").is_dir()
    for name in historical["configs"]:
        target = store.frozen_dir / name
        target.mkdir(parents=True, exist_ok=True)
        from genmaster.io import atomic_write_yaml

        source_config = original / "configs" / f"{name}.yaml" if old_multi else (
            original / "config.yaml"
        )
        atomic_write_yaml(
            target / "recipe.yaml", normalize_attachment_config(read_yaml_file(source_config))
        )
        for kind in ("prompts", "schema"):
            source = original / kind / name if old_multi else original / kind
            if source.is_dir() and any(source.iterdir()):
                copytree(source, target / kind)
    metadata = {**manifest, "source_headers": historical["headers"]}
    store.initialize(metadata, historical["jobs"])
    now = utc_now()

    def append(event, data, *, job_id=None, attempt_id=None, key=None, at=None):
        return store.append(
            event,
            data=data,
            job_id=job_id,
            attempt_id=attempt_id,
            key=key,
            origin="converted",
            recorded_at=at or now,
        )

    new_fingerprint = fingerprint_intent(store.frozen_fingerprint_payload())
    if manifest.get("first_execution_at") is not None:
        append(
            "execution_started",
            {"at": manifest["first_execution_at"], "execution_fingerprint": new_fingerprint},
        )
    append(
        "storage_converted",
        {
            "prior_execution_fingerprint": manifest.get("execution_fingerprint"),
            "execution_fingerprint": new_fingerprint
            if manifest.get("execution_fingerprint")
            else None,
            "baseline": BASELINE,
        },
    )
    prepared_sequences = {}
    batch_manifest = historical["batch"]
    if batch_manifest is not None:
        core = {
            key: value
            for key, value in batch_manifest.items()
            if key
            not in {
                "requests",
                "job_keys",
                "uploads",
                "active_upload_resource_names",
                "collection_attempt_ids",
                "collected_job_ids",
                "execution_fingerprint",
            }
        }
        core["execution_fingerprint"] = new_fingerprint
        append("batch_state_changed", core)
        for request in batch_manifest["requests"]:
            attempt_id = batch_manifest["collection_attempt_ids"].get(request["job_id"])
            attempt = next(
                (item for item in historical["attempts"]
                 if item["job_id"] == request["job_id"] and item["attempt_id"] == attempt_id),
                None,
            )
            prepared = _converted_batch_request(request, attempt)
            event = append(
                "batch_request_prepared", prepared, job_id=request["job_id"], key=request["key"]
            )
            prepared_sequences[request["job_id"]] = event.seq
        for upload in batch_manifest["uploads"]:
            append(
                "batch_upload_recorded",
                {"upload": upload, "updated_at": batch_manifest["updated_at"]},
            )
        append(
            "batch_uploads_selected",
            {
                "resource_names": batch_manifest["active_upload_resource_names"],
                "updated_at": batch_manifest["updated_at"],
            },
        )
        for job_id, attempt_id in batch_manifest["collection_attempt_ids"].items():
            append(
                "batch_collection_bound",
                {"updated_at": batch_manifest["updated_at"]},
                job_id=job_id,
                attempt_id=attempt_id,
                key=job_id,
            )
    for attempt in historical["attempts"]:
        job_id, attempt_id = attempt["job_id"], attempt["attempt_id"]
        batch_bound = (
            batch_manifest and batch_manifest["collection_attempt_ids"].get(job_id) == attempt_id
        )
        allocation = {"prepared_seq": prepared_sequences[job_id]} if batch_bound else {}
        append(
            "attempt_allocated",
            allocation,
            job_id=job_id,
            attempt_id=attempt_id,
            key=job_id if batch_bound else None,
        )
        if "request" in attempt and not batch_bound:
            prepared = dict(attempt["request"])
            prepared.pop("source_row_data", None)
            append("prepared", prepared, job_id=job_id, attempt_id=attempt_id)
        if "dispatch" in attempt:
            marker = attempt["dispatch"]
            append(
                "dispatched",
                {"ordinal": 1, "original_marker": marker},
                job_id=job_id,
                attempt_id=attempt_id,
                at=marker.get("recorded_at"),
            )
        if "raw_response" in attempt:
            append(
                "response_received",
                {
                    "raw_response": attempt["raw_response"],
                    "provider_outcome": attempt.get("outcome"),
                },
                job_id=job_id,
                attempt_id=attempt_id,
            )
        append(
            "finished" if attempt["terminal_original"] else "recovered",
            {
                "report": attempt["report"],
                "parsed_output": attempt.get("parsed"),
                "terminal": attempt["terminal_original"],
            },
            job_id=job_id,
            attempt_id=attempt_id,
        )
    for job in historical["jobs"]:
        append(
            "converted_job_state",
            {
                key: job[key]
                for key in (
                    "status",
                    "latest_attempt",
                    "selected_attempt",
                    "override_active",
                    "override_reason",
                    "last_error",
                )
            },
            job_id=job["job_id"],
        )
    if batch_manifest:
        for job_id in batch_manifest["collected_job_ids"]:
            append(
                "batch_state_changed",
                {"collected": True, "updated_at": batch_manifest["updated_at"]},
                job_id=job_id,
                attempt_id=batch_manifest["collection_attempt_ids"].get(job_id),
                key=job_id,
            )
    for approval in manifest.get("approval_history", []):
        append("approval_recorded", {"approval": approval})
    if (original / "export.yaml").is_file():
        append("export_settings_changed", read_yaml_file(original / "export.yaml"))
    return store


def prepare_storage_conversion(workspace: Path, approval_writes: dict[Path, str]) -> dict:
    """Preflight all storage/config/plan changes before touching the workspace."""
    originals = {
        path: json.loads(approval_writes.get(path, path.read_text()))
        for path in sorted(workspace.glob("projects/*/runs/*/run_manifest.json"))
    }
    for path in originals:
        if (path.parent / "legacy").exists() or (path.parent / "run.json").exists():
            raise ValueError(
                f"Interrupted or conflicting storage conversion; inspect {path.parent}."
            )
    records_by_path = {
        path: [json.loads(line) for line in path.read_text().splitlines()]
        for path in sorted((workspace / "plans").glob("*.jsonl"))
    }
    for path, content in approval_writes.items():
        if path.parent == workspace / "plans":
            records_by_path[path] = [json.loads(line) for line in content.splitlines()]
    # The plan backup proves this converter had scheduled a binding. A new preview
    # on an already converted run has no such backup and must not be classified here.
    for path, records in records_by_path.items():
        first = records[0]
        backup = workspace / "legacy-9.7" / path.relative_to(workspace)
        if (
            first["event"] != "previewed" or first["command"] != "run.resume"
            or not backup.is_file()
            or any(item["event"] == "storage_converted" for item in records)
        ):
            continue
        root = Path(first["forecast"]["data"]["run_root"])
        legacy = root / "legacy"
        if (root / "run.json").is_file() and (legacy / "run_manifest.json").is_file():
            raise ValueError(
                "Interrupted storage conversion: missing resume-plan binding; "
                f"inspect run {root}, originals {legacy}, plan {path}, and plan backup {backup}."
            )
    traces = [
        trace
        for manifest in originals.values()
        for trace in [manifest.get("approval"), *manifest.get("approval_history", [])]
        if trace
    ]
    unused = []
    for records in records_by_path.values():
        first = records[0]
        if first["event"] != "previewed" or any(item["event"] == "applied" for item in records):
            continue
        if any(trace.get("plan_id") == first["id"] for trace in traces):
            continue
        if first["command"] == "run.resume":
            root = first["forecast"]["data"].get("run_root")
            if Path(root) / "run_manifest.json" not in originals:
                continue
        unused.append(first)
    result = {"runs": {}, "configs": {}, "bindings": {}, "changes": []}
    for path in sorted(workspace.glob("projects/*/recipes/*/recipe.yaml")):
        raw = read_yaml_file(path)
        normalized = normalize_attachment_config(raw)
        if normalized != raw:
            RecipeConfig.model_validate(normalized)
            result["configs"][path] = normalized
    for path in sorted(workspace.glob("projects/*/project.yaml")):
        raw = read_yaml_file(path)
        if raw.get("logging", {}).get("file_path", "logs/run.log") == "logs/run.log":
            raw.setdefault("logging", {})["file_path"] = "run.log"
            result["configs"][path] = raw
    if not originals and not result["configs"]:
        return result
    baseline = historical_snapshot(workspace, unused)
    for preview in unused:
        if baseline["plans"][preview["id"]]["fingerprint"] != preview["intent_fingerprint"]:
            raise ValueError(
                f"Unused plan {preview['id']} drifted; conversion cannot approve changed intent."
            )

    with tempfile.TemporaryDirectory(prefix="genmaster-storage-stage-") as temporary:
        stages = {}
        for index, (manifest_path, manifest) in enumerate(originals.items()):
            original = manifest_path.parent
            historical = baseline["runs"][str(original)]
            indices = [job["source_row_index"] for job in historical["jobs"]]
            if manifest["selected_row_count"] != len(historical["jobs"]) or (
                "selected_row_indices" in manifest and manifest["selected_row_indices"] != indices
            ):
                raise ValueError(
                    f"Frozen selection disagrees with job records at {original}; "
                    "conversion cannot choose between those records."
                )
            store = _stage_run(Path(temporary) / str(index), original, historical, manifest)
            stages[original] = store
            before = {
                str(path.relative_to(original)): path.read_bytes()
                for path in original.rglob("*")
                if path.is_file()
            }
            files = {
                str(path.relative_to(store.root)): path.read_bytes()
                for path in store.root.rglob("*")
                if path.is_file()
            }
            project = read_yaml_file(original.parents[1] / "project.yaml")
            log_path = project.get("logging", {}).get("file_path", "logs/run.log")
            if log_path == "logs/run.log" and (original / log_path).is_file():
                files["run.log"] = (original / log_path).read_bytes()
            result["runs"][original] = {
                "before": before,
                "stats": {
                    str(path.relative_to(original)): path.stat()
                    for path in original.rglob("*")
                    if path.is_file()
                },
                "files": files,
                "default_log": log_path == "logs/run.log",
            }
            result["changes"].append(
                f"convert run {original.relative_to(workspace)}; backup originals in legacy/"
            )
        for preview in unused:
            if preview["command"] != "run.resume":
                continue
            facts = baseline["plans"][preview["id"]]
            root = Path(facts["run_root"])
            store = stages[root]
            intent = runs.resume_snapshot_intent(
                root,
                store.snapshot(),
                facts["targets"],
                facts["authorized"],
                facts["batch_action"],
                fingerprint_intent(store.frozen_fingerprint_payload()),
            )
            fingerprint = fingerprint_intent(
                {"arguments": preview["arguments"], "command": preview["command"], "intent": intent}
            )
            path = workspace / "plans" / f"{preview['id']}.jsonl"
            result["bindings"][path] = {
                "event": "storage_converted",
                "id": preview["id"],
                "at": utc_now(),
                "from_storage_format": "directory",
                "to_storage_format": 1,
                "prior_intent_fingerprint": preview["intent_fingerprint"],
                "intent_fingerprint": fingerprint,
                "runs": [str(root)],
            }
            result["changes"].append(
                f"append storage binding {path.relative_to(workspace)}; preserve forecast"
            )
    for path in [*result["configs"], *result["bindings"]]:
        backup = workspace / "legacy-9.7" / path.relative_to(workspace)
        if backup.exists():
            raise ValueError(f"Backup already exists; inspect interrupted conversion: {backup}")
    result["changes"].extend(
        f"convert config {path.relative_to(workspace)}; backup in legacy-9.7/"
        for path in result["configs"]
    )
    return result


def apply_storage_conversion(workspace: Path, prepared: dict) -> None:
    """Publish validated log runs, retaining active lock inodes and original bytes."""
    from genmaster.io import atomic_write_yaml

    for path in [*prepared["configs"], *prepared["bindings"]]:
        backup = workspace / "legacy-9.7" / path.relative_to(workspace)
        backup.parent.mkdir(parents=True, exist_ok=True)
        copy2(path, backup)
        with backup.open("rb") as handle:
            os.fsync(handle.fileno())
        RunStorage._sync_directory(backup.parent)
    for root, conversion in prepared["runs"].items():
        legacy = root / "legacy"
        legacy.mkdir()
        for name, content in conversion["before"].items():
            target = legacy / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
            original_stat = conversion["stats"][name]
            target.chmod(original_stat.st_mode & 0o777)
            os.utime(target, ns=(original_stat.st_atime_ns, original_stat.st_mtime_ns))
            with target.open("rb") as handle:
                os.fsync(handle.fileno())
        for directory in reversed([legacy, *sorted(legacy.rglob("*"))]):
            if directory.is_dir():
                RunStorage._sync_directory(directory)
        # run.json is the publication marker and is always written last.
        for name in [name for name in conversion["files"] if name != "run.json"] + ["run.json"]:
            target = root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(mode="wb", dir=target.parent, delete=False) as handle:
                handle.write(conversion["files"][name])
                handle.flush()
                os.fsync(handle.fileno())
                temporary_path = Path(handle.name)
            os.replace(temporary_path, target)
            RunStorage._sync_directory(target.parent)
        for name in ("input", "prompts", "schema", "configs", "jobs"):
            directory = root / name
            if directory.exists():
                rmtree(directory)
        for name in (
            "run_manifest.json",
            "config.yaml",
            "export.yaml",
            "batch/batch_manifest.json",
        ):
            (root / name).unlink(missing_ok=True)
        if conversion["default_log"]:
            (root / "logs/run.log").unlink(missing_ok=True)
            if (root / "logs").is_dir() and not any((root / "logs").iterdir()):
                (root / "logs").rmdir()
        RunStorage._sync_directory(root)
    for path, value in prepared["configs"].items():
        atomic_write_yaml(path, value)
    for path, record in prepared["bindings"].items():
        with path.open("a") as handle:
            handle.write(json.dumps(record) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
