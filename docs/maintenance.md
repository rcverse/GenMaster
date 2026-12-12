# Repository maintenance

Use this runbook for an existing workspace that needs legacy-plan or directory-run
conversion. A new workspace already uses the current format and needs no conversion.
This is repository maintenance, not a generation or spending command.

## Before conversion

Use the repository checkout and the absolute path to the workspace directory itself.
Keep the workspace on a local disk. Stop all GenMaster commands before either mode,
review the dry-run output, and keep commands stopped until conversion finishes.
Do not edit frozen user runs to correct a recipe or a parameter contract; create a new run.

## Legacy plans and run storage

These tools convert storage layouts. Supported prompt modes are `default` and `customized`;
the scripts do not convert historical `simple` prompt configurations. Historical inspection,
export, collection and approval recovery have no compatibility guarantee. Preserve the
original artifacts and author a fresh recipe and preview for current work.

Use the repository script when legacy plans or directory-format runs need conversion:

```bash
uv run python scripts/legacy_conversion.py /abs/genmaster
# Run only after reviewing the listed changes:
uv run python scripts/legacy_conversion.py /abs/genmaster --apply
```

The default is a dry run. Conversion preserves unchanged originals under `legacy-9.6/`,
converts saved plans/receipts and run traces, and refuses held workspace, project,
legacy confirmation, or run locks and legacy uncertain batches. Stop all GenMaster commands
before either conversion mode and keep them stopped until it finishes. The converter holds
existing locks through its snapshot and writes; it does not stop processes or prevent new
legacy commands from being launched. Token-shaped caller keys need run-local creation-trace or receipt evidence before they
become plan identities; matching an unrelated workspace token is insufficient. Consumed
historical creation reuse gets a backup history entry without replacing creation provenance.
Caller-chosen keys without a plan are dropped. Token-only receipts become applied-only
recovery records. An unavailable historical full fingerprint is recorded as null, rather than
invented from its old truncated digest. Unused plans with changed inputs refuse conversion.
A second successful conversion reports nothing to do. GenMaster never reads the backup folder.

Storage conversion also writes `run.json`, per-recipe assets under `frozen/`, frozen
rows in `jobs.jsonl`, and durable attempt/decision records in `events.jsonl`. Original
run files remain unchanged under each run's `legacy/`; changed authoring configuration
and current plan files have backups under `WORKSPACE/legacy-9.7/`. Run locks keep their
active inode. The maintenance script needs a Git checkout containing `d811865`, whose
read-only implementation verifies the old projection and unused intent without
credential checks or provider clients. Temporary source/staging files stay outside
the workspace. Every affected unused resume keeps its original forecast and gets an
explicit storage fingerprint binding; that record grants no spending approval.
Known provider batch identities and paid-result collection mappings remain intact.
Converted collection attempts also retain surviving request metadata in their canonical
preparation record after checking shared request fields. Missing historical fields remain
unavailable. If a published conversion has a backed-up resume plan whose binding was
never appended, both conversion modes refuse and name the run, original backup, plan,
and plan backup. A completed conversion remains a no-op, including after fresh previews;
there is no automatic conversion-resume or rebind route.

Directory-format runs require conversion before current commands can use them.
Historical reads preserve unavailable evidence as unavailable. Conversion does not grant
spending approval, invent provider history, or authorize replacement of missing runs.

## Runtime evidence and review concerns

A torn final event line is handled by the next command that takes the run lock, not by
conversion. Read the [run evidence contract](cli-reference.md#run-evidence) for warned
read-only state, kept cut bytes, and refused interior damage.
The [maintenance concerns memo](dev/maintenance-concerns.md) lists review triggers and
unverified provider assumptions. [Saved-plan application](cli-reference.md#saved-previews-and-plan-application)
owns replay, drift refusal, and surviving consumption evidence.
