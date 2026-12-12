---
name: mock-e2e
description: Walk GenMaster end to end against a local provider stub at zero cost, and record behavioural evidence. Use when verifying CLI routes, run/retry/export behaviour, or a refactor, without spending money on a real provider.
---

# No-cost end-to-end walk

Verify GenMaster's real code paths against a local stub. **No paid provider call is ever
authorised.** Every request must go to `127.0.0.1`; use dummy keys and disposable workspaces.

This works because `providers/contract.py::validate_endpoint_rules` permits plain HTTP on a
literal loopback host while requiring HTTPS everywhere else. Pointing a recipe at
`http://127.0.0.1:8765/v1` is a supported configuration, not a test hook. Expected admission:

| base_url | result |
|---|---|
| `http://127.0.0.1:8765/v1` | allowed |
| `http://localhost:8765/v1` | allowed |
| `http://example.com/v1` | rejected — must use HTTPS unless its literal host is loopback |

## Start an OpenAI-format stub

Use a fresh disposable directory and record every request:

```bash
WORK=/tmp/genmaster-walk
mkdir -p "$WORK"
```

For Chat Completions:

```bash
uv run python tests/e2e/fake_provider.py --port 8765 --record "$WORK/chat-calls.jsonl" &
CHAT_STUB=$!
```

Point its recipe at:

```text
--api-format openai-chat --base-url http://127.0.0.1:8765/v1 --api-key-env OPENAI_API_KEY --model stub-model
```

For Responses, on a distinct port:

```bash
uv run python tests/e2e/fake_responses.py --port 8767 --record "$WORK/responses-calls.jsonl" &
RESPONSES_STUB=$!
```

Point its recipe at:

```text
--api-format openai-responses --base-url http://127.0.0.1:8767/v1 --api-key-env OPENAI_API_KEY --model stub-model
```

Chat records each request body directly. Responses records an object with `method`, `path`,
`json` and `body`; its successful generation path is `/v1/responses`.

The stubs append to an existing `--record` file across listener restarts. Use a fresh record
path for a separate case. Keep a copy of a completed case's log with its evidence before
changing the fixture's scripted replies.

### Failure injection

Both stubs accept `--script PATH`, a JSON object mapping a marker in the request text to a
behaviour. Put the marker in a CSV cell that reaches the prompt. For example:

```json
{
  "ROW-3": {"kind": "http_error", "status": 500, "message": "boom"},
  "ROW-4": {"kind": "http_error", "status": 429, "headers": {"Retry-After": "1"}},
  "ROW-5": {"kind": "bad_json"}
}
```

Unmatched rows use `kind: "ok"`. Chat also supports `hang`; Responses supports `drop`,
`incomplete`, `refused`, `unsupported` and `unknown_status`. A dropped or hung reply is not
permission for an automatic resend.

## Gotchas that will otherwise cost you an hour

1. **Use only a dummy credential.** A recipe reads its key variable from the project's `.env`,
   then the process environment. `OPENAI_API_KEY=local-dummy-key` in the command's one-off
   environment is enough for these stubs; never read or reuse a real key for a walk.
2. **Spend through saved previews.** Run `run start`, `run one-shot`, `run resume` or
   `sample run` with `--dry-run`, then apply the printed ID with `run apply --id ID --yes`.
   Repeating `run apply --id ID` without `--yes` recovers its result without new requests.
   Direct `--yes` on a spend command is unbound and is not the default walk route.
3. **Headless commands need global options before the command.** Use
   `genmaster --workspace PATH --output jsonl --no-input ...`. JSONL does not grant `--yes`,
   `--force` or `--allow-partial`.
4. **Default prompt mode is not a template.** The instruction file and optional suffix are
   literal; selected fields become labelled blocks in the user message. Use `customized` mode
   for `{field}` interpolation and `{{` / `}}` literal braces.
5. **A stale stub holds its port.** The stub exits with `cannot bind 127.0.0.1:PORT`. Choose
   another `--port` or stop the old process; do not redirect the recipe elsewhere.
6. **Retries change request counts.** Compare stub calls with `dispatched` events, not with the
   number of jobs. Automatic retries stay in one attempt; an approved resume allocates another.

## Route checklist

Tick each route used and record evidence. A route that cannot be reached is itself a finding.
Read each command's installed `--help` before constructing its invocation.

**Setup and authoring:** `workspace`, `project create`, `project configure`, `project show`,
`recipe create`, `recipe update`, `recipe list`, `recipe show`.

**Preview and execution:** `run start --dry-run`, `run one-shot --dry-run`,
`sample-set create`, `sample run --dry-run`, `run resume --dry-run`, then
`run apply --id ID --yes`. Also check applied-ID replay with `run apply --id ID`.

**Local results and decisions:** `run status`, `run inspect`, `run export`, `run accept`,
`run skip`, `sample-set list`, `sample-set show`, `sample compare`.

**Negative:** retired format names, non-loopback HTTP base URL, missing API key, missing prompt
file, invalid schema, zero-row CSV, source deleted between setup and run, injected 500, injected
429 with `Retry-After`, eligible and ineligible 503, malformed JSON, cancellation mid-run
(SIGINT), and batch-plus-limit refusal where applicable.

## Structural checks

Do not trust the CLI's own summary. Check the run artifacts and stub record. Here `WORKSPACE`
is the directory passed to `--workspace`; do not append another `genmaster` component.

```bash
RUN="$WORKSPACE/projects/<name>/runs/<run>"
EVENTS="$RUN/events.jsonl"
```

1. **Attempts are immutable and an explicit resume adds one.** Before a one-job resume, save
   `cp "$EVENTS" "$WORK/events.before.jsonl"`. Afterwards, check that the old log is an
   unchanged prefix and that exactly one `attempt_allocated` identity was added:

   ```bash
   uv run python - "$EVENTS" "$WORK/events.before.jsonl" <<'PY'
   import json
   from pathlib import Path
   import sys

   after_path, before_path = map(Path, sys.argv[1:])
   after = after_path.read_bytes()
   before = before_path.read_bytes()
   assert after.startswith(before), "earlier event bytes changed"
   def attempt_ids(raw):
       return {
           (event["job_id"], event["attempt_id"])
           for line in raw.splitlines()
           if (event := json.loads(line))["event"] == "attempt_allocated"
       }
   old_ids = attempt_ids(before)
   new_ids = attempt_ids(after)
   assert len(new_ids - old_ids) == 1
   assert old_ids <= new_ids
   PY
   ```

   Automatic retries instead add dispatch records inside the existing attempt, so this
   one-allocation check belongs to an explicit resume.

2. **Prepared, received and terminal evidence agree with inspection.** Read `prepared`,
   `response_received` (including `provider_report`) and `finished` events from `events.jsonl`;
   compare their job/attempt identities and outcomes with `run inspect --job`. A failed answer
   keeps its received response and report.

3. **The export carries no formulas.** This is the CSV formula-injection guarantee:

   ```bash
   unzip -p "$RUN"/exports/*.xlsx xl/worksheets/sheet1.xml | grep -c '<f>'   # must be 0
   ```

   Test adversarial CSV cells beginning with `=`, `+`, `-` or `@` (for example
   `=cmd|' /c calc'!A1`). The count must still be zero.

4. **No temp files survive at the project root.**

   ```bash
   ls -a "$WORKSPACE/projects/<name>/" | grep 'tmp-'                # must be empty
   ```

5. **Every generation request went to the stub, once per dispatch.** For the Chat record:

   ```bash
   uv run python - "$EVENTS" "$WORK/chat-calls.jsonl" <<'PY'
   import json
   from pathlib import Path
   import sys

   events = [json.loads(line) for line in Path(sys.argv[1]).read_text().splitlines()]
   calls = [json.loads(line) for line in Path(sys.argv[2]).read_text().splitlines()]
   assert sum(event["event"] == "dispatched" for event in events) == len(calls)
   PY
   ```

   For Responses, use `$WORK/responses-calls.jsonl` and also assert that each recorded
   generation entry has `method == "POST"` and `path == "/v1/responses"`.

## Evidence format

Record findings in a table as you go, one row per observation, whether it passed or failed.

| # | Route / command | Expected | Observed | Verdict |
|---|---|---|---|---|

For anything that fails, additionally record the exact command, exit code, operator-facing
message and whether a Python traceback was printed (a traceback is always a defect). Quote the
artifact that proves it — an event field, plan record, payload line or export path — not a screen
summary. Local stubs establish GenMaster's requests and bookkeeping, not provider behaviour,
billing or retention.

Distinguish clearly:

- **defect** — the tool did the wrong thing;
- **fixture error** — the walk was set up wrong (say so and redo it; do not report it as a defect);
- **residual risk** — nothing observed, but a path is untested.

## Teardown

Stop only the stub processes started by this shell, then remove the disposable directory after
collecting the evidence:

```bash
kill "$CHAT_STUB" "$RESPONSES_STUB" 2>/dev/null || true
rm -rf /tmp/genmaster-walk
```
