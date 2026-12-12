#!/usr/bin/env python3
"""Convert approval records and directory-format runs. Dry run unless --apply is supplied.

Run from this checkout with: uv run python scripts/legacy_conversion.py WORKSPACE [--apply]
No provider calls or credential reads are made. Approval originals remain under
WORKSPACE/legacy-9.6/; run originals remain in RUN/legacy/; changed authoring/plan
files have backups in WORKSPACE/legacy-9.7/. Requires local Git history at d811865.
"""

from __future__ import annotations

import argparse
import fcntl
import json
import re
import sys
from contextlib import ExitStack
from pathlib import Path
from shutil import copy2

from genmaster.app import plans
from genmaster.io import read_json_file
from genmaster.runs.batch import legacy_uncertain_message
from genmaster.runs.models import BatchManifest

TOKEN = re.compile(r"[0-9a-f]{32}-([0-9a-f]{16})\Z")


def arguments(old):
    return {
        key: value
        for key, value in old.items()
        if key not in {"command", "request_id", "adopt_batch"}
    }


def converted_trace(old):
    token = old.get("token")
    match = TOKEN.fullmatch(token) if token else None
    route = old.get("route")
    result = {
        "plan_id": match[1] if match else None,
        "route": "plan" if match else "interactive" if route == "unbound: interactive" else "yes",
        "command": old["command"],
        "arguments": arguments(old["invocation"]),
        # The original truncated digest cannot be expanded. Keep its bytes in the backup.
        "intent_fingerprint": None,
        "approved_at": old["approved_at"],
    }
    if old["command"] == "sample.run":
        result["run_roots"] = old["run_roots"]
    return result


def applied_record(token, old, *, only=False):
    match = TOKEN.fullmatch(token)
    if match is None:
        raise ValueError("Legacy receipt has an invalid token.")
    result = {
        "event": "applied",
        "id": match[1],
        "at": old["approved_at"],
        "route": "interactive" if old["route"] == "unbound: interactive" else "yes",
        "runs": old["run_roots"],
    }
    if only:
        result.update(
            command=old["command"], arguments=arguments(old["invocation"]), intent_fingerprint=None
        )
    return result


def current_unused(workspace, saved):
    # Historical approval validation belongs to repository maintenance only.
    from scripts.storage_conversion import historical_snapshot

    return historical_snapshot(workspace, [], legacy_plan=saved)["fingerprint"]


def forecast(value, plan_id, path):
    # Preserve the old forecast's facts while removing the retired protocol fields.
    if isinstance(value, list):
        return [forecast(item, plan_id, path) for item in value]
    if not isinstance(value, dict):
        return value
    result = {}
    for key, item in value.items():
        if key in {"confirmation_token", "request_id", "request_scope", "adopt_batch"}:
            continue
        result[key] = forecast(item, plan_id, path)
    if "token" in value and "invocation" in value:
        result = converted_trace(
            {
                **value,
                "approved_at": value.get("approved_at"),
                "run_roots": value.get("run_roots", []),
            }
        )
        if value.get("route") == "pending":
            result["route"] = "pending"
        if "approved_at" not in value:
            result.pop("approved_at", None)
        if "run_roots" not in value:
            result.pop("run_roots", None)
    if "execution_line" in result:
        result.update(
            plan_id=plan_id,
            plan_path=str(path),
            execution_line=plans.apply_line(Path(path).parent.parent, plan_id),
        )
    return result


def _approval_changes(workspace: Path) -> dict:
    for path in sorted(workspace.glob("projects/*/runs/*/batch/batch_manifest.json")):
        batch = BatchManifest.model_validate(read_json_file(path))
        if message := legacy_uncertain_message(batch):
            raise ValueError(message)
    writes = {}
    retire = set()
    consumption = {}
    manifests = {}
    raw_manifests = {
        path: read_json_file(path)
        for path in sorted(workspace.glob("projects/*/runs/*/run_manifest.json"))
    }
    receipts = {
        path.stem: read_json_file(path)
        for path in sorted((workspace / ".confirmations").glob("*.json"))
    }
    known_tokens = set(receipts)
    consumed_tokens = set(known_tokens)
    known_tokens.update(
        read_json_file(path)["confirmation_token"] for path in (workspace / ".plans").glob("*.json")
    )
    for manifest in raw_manifests.values():
        for trace in [manifest.get("approval"), *manifest.get("approval_history", [])]:
            if trace and trace.get("token"):
                known_tokens.add(trace["token"])
                consumed_tokens.add(trace["token"])
    if any(TOKEN.fullmatch(token) is None for token in known_tokens):
        raise ValueError("Legacy consumption evidence has an invalid token.")
    reuse_ids = {}
    for saved_path in (workspace / ".plans").glob("*.json"):
        saved = read_json_file(saved_path)
        root = saved["preview"].get("existing_run_root")
        key = saved["invocation"].get("request_id")
        if root and key and saved["confirmation_token"] not in consumed_tokens:
            target = Path(root) / "run_manifest.json"
            original = raw_manifests.get(target)
            if original is None or original.get("request_id") != key:
                raise ValueError(
                    "Previously matched keyed run is missing; conversion cannot replace it."
                )
            if target in reuse_ids:
                raise ValueError(
                    "Multiple unused legacy keyed previews name one run; "
                    "resolve those previews before conversion."
                )
            reuse_ids[target] = saved_path.stem
    for path, value in raw_manifests.items():
        creation_token = (value.get("approval") or {}).get("token")
        changed = False
        for key in ["approval", "approval_history"]:
            entries = value.get(key) or []
            if key == "approval":
                entries = [entries] if entries else []
            updated = []
            for trace in entries:
                if "token" not in trace:
                    updated.append(trace)
                    continue
                token = trace.get("token")
                if token:
                    consumption.setdefault(
                        token,
                        {**trace, "run_roots": trace.get("run_roots", [str(path.parent)])},
                    )
                updated.append(converted_trace(trace))
                changed = True
            value[key] = updated if key == "approval_history" else updated[0] if updated else None
        if "request_id" in value:
            token = value.pop("request_id")
            match = TOKEN.fullmatch(token) if token else None
            receipt = receipts.get(token)
            local_evidence = creation_token == token or (
                receipt is not None
                and receipt["command"] in {"run.start", "run.one-shot"}
                and str(path.parent) in receipt["run_roots"]
            )
            value["plan_id"] = reuse_ids.get(path) or (
                match[1] if match and local_evidence else None
            )
            changed = True
        if "request_scope" in value:
            value.pop("request_scope")
            changed = True
        if changed:
            manifests[path] = value
    for path in sorted((workspace / ".confirmations").glob("*.json")):
        consumption[path.stem] = receipts[path.stem]
        retire.add(path)
    # Legacy confirmed reuse recorded its approval only in the receipt.
    # Add that backup evidence without replacing the original creation trace.
    for token, receipt in consumption.items():
        if receipt["command"] not in {"run.start", "run.one-shot"}:
            continue
        trace = converted_trace(receipt)
        for root in receipt["run_roots"]:
            path = Path(root) / "run_manifest.json"
            value = raw_manifests.get(path)
            if value is None:
                continue
            existing = [value.get("approval"), *value.get("approval_history", [])]
            if any(item and item.get("plan_id") == trace["plan_id"] for item in existing):
                continue
            value.setdefault("approval_history", []).append(trace)
            manifests[path] = value
    saved_by_id = {path.stem: path for path in sorted((workspace / ".plans").glob("*.json"))}
    ids = set(saved_by_id) | {
        TOKEN.fullmatch(token)[1] for token in consumption if TOKEN.fullmatch(token)
    }
    for plan_id in sorted(ids):
        path = plans.plan_path(workspace, plan_id)
        records = []
        old_path = saved_by_id.get(plan_id)
        token = next((token for token in consumption if token.endswith("-" + plan_id)), None)
        if old_path:
            saved = read_json_file(old_path)
            if saved["confirmation_token"].split("-")[-1] != plan_id:
                raise ValueError("Legacy plan ID does not match its token.")
            fingerprint = None if token else current_unused(workspace, saved)
            command = saved["invocation"]["command"]
            records.append(
                {
                    "event": "previewed",
                    "format": 1,
                    "id": plan_id,
                    "created_at": saved["created_at"],
                    "command": command,
                    "arguments": arguments(saved["invocation"]),
                    "intent_fingerprint": fingerprint,
                    "forecast": {
                        "protocol": "genmaster/v2",
                        "command": command,
                        "event": "plan",
                        "data": forecast(saved["preview"], plan_id, path),
                    },
                }
            )
            retire.add(old_path)
        if token:
            old = consumption[token]
            records.append(applied_record(token, old, only=not records))
            if old.get("comparison_root"):
                records.append(
                    {
                        "event": "compared",
                        "id": plan_id,
                        "path": str(Path(old["comparison_root"]) / "comparison.xlsx"),
                    }
                )
        if path.exists():
            raise ValueError(f"Conversion destination already exists: {path}")
        writes[path] = "".join(json.dumps(record) + "\n" for record in records)
    retire.update((workspace / ".confirmations").glob("*.lock"))
    writes.update({path: json.dumps(value, indent=2) + "\n" for path, value in manifests.items()})
    changes = [f"write {path.relative_to(workspace)}" for path in sorted(writes)]
    changes += [f"archive {path.relative_to(workspace)}" for path in sorted(retire)]
    changes += [
        f"backup legacy-9.6/{path.relative_to(workspace)}"
        for path in sorted(set(manifests) | retire)
    ]
    backups = {
        path: workspace / "legacy-9.6" / path.relative_to(workspace)
        for path in set(manifests) | retire
    }
    for backup in backups.values():
        if backup.exists():
            raise ValueError(f"Backup already exists; inspect previous conversion: {backup}")
    return {"writes": writes, "retire": retire, "backups": backups, "changes": changes}


def _apply_approval_changes(prepared: dict) -> None:
    for path, backup in prepared["backups"].items():
        backup.parent.mkdir(parents=True, exist_ok=True)
        copy2(path, backup)
    for path, content in prepared["writes"].items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
    for path in prepared["retire"]:
        path.unlink()


def convert(workspace: Path, *, apply: bool = False) -> list[str]:
    # This is a repository maintenance entry point, not an installed command.
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from scripts.storage_conversion import apply_storage_conversion, prepare_storage_conversion

    workspace = workspace.resolve()
    if not workspace.is_dir():
        raise ValueError("Workspace does not exist.")
    with ExitStack() as stack:
        lock_paths = [
            workspace / ".genmaster.lock",
            *workspace.glob("projects/*/.genmaster.lock"),
            *workspace.glob(".confirmations/*.lock"),
            *workspace.glob("projects/*/runs/*/.genmaster.lock"),
            *workspace.glob("plans/*.jsonl"),
        ]
        for path in sorted(path for path in lock_paths if path.is_file()):
            handle = stack.enter_context(path.open("r+"))
            try:
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise ValueError(f"GenMaster lock is held: {path}") from exc
        approval = _approval_changes(workspace)
        storage = prepare_storage_conversion(workspace, approval["writes"])
        if apply:
            _apply_approval_changes(approval)
            apply_storage_conversion(workspace, storage)
        return approval["changes"] + storage["changes"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workspace", type=Path)
    parser.add_argument(
        "--apply", action="store_true", help="Apply the listed conversion; default is dry run."
    )
    args = parser.parse_args()
    try:
        changes = convert(args.workspace, apply=args.apply)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(1, f"Conversion refused: {exc}\n")
    print("\n".join(changes) if changes else "Nothing to convert.")


if __name__ == "__main__":
    main()
