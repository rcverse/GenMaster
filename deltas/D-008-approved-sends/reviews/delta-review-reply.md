**Hold D-008 at `202a486`.** The local checks confirmed that ordinary cross-address redirects and a cross-address Gemini upload were blocked. Same-address redirects, normal uploads and batches, and a saved preview from 0.6.0 worked. The release blockers are the gap between flushing keys and displaying the question, the batch connector being built from a different read than the one the fingerprint verifies, and the Gemini exception allowing a change of port.

## Part 1 — Contract and brief

**Must-fix — Some edits to a frozen recipe bypass the promised batch refusal.** Both forms of collection parse the recipe and build a connector before reaching the fingerprint check. A malformed edit stops without provider contact, but the operator gets a parse error instead of the instruction to restore the file. A valid edit that prevents connector construction can also take the configuration-error path. The batch binding checks have separate errors, which should tell the operator which record needs attention. Move the frozen-asset check ahead of parsing and connector construction. Use the same verified snapshot to build the connector, as discussed in Part 2. `src/genmaster/app/runs.py:1534`, `src/genmaster/app/runs.py:1597`, `src/genmaster/runs/batch.py:1041`.

Against the Gemini stand-in, I ran `genmaster --output jsonl --no-input run batch-collect batch RUN` with malformed frozen YAML, with and without `--wait`. `restore_message` records whether the command gave the promised restore instruction.

```text
batch-collect         exit=1 code=invalid_request restore_message=False calls=0 record_unchanged=True
batch-collect --wait  exit=1 code=invalid_request restore_message=False calls=0 record_unchanged=True
```

**Must-fix — The address check rejects a supported spelling of an unchanged address.** The hook compares the recipe’s Unicode hostname with the SDK’s ASCII hostname. In an offline check using `http_client(...).build_request("GET", origin)` followed by `stay_at(origin)(request)`, the initial request was refused. Canonicalise both origins with the HTTP client’s URL rules and retain the original spelling for display. `src/genmaster/providers/contract.py:195`.

```text
https://api.example.test -> https://api.example.test: allowed
https://bücher.example -> https://xn--bcher-kva.example: refused
```

**Must-fix — The written acceptance needs to say what happens to batch rows and account for the advisory.** Judgement from the code and `git diff --name-only 3e32d87..202a486`. Acceptance 4 says the row ends as `failed_request`. That holds for synchronous generation and upload refusals. In batch preparation, an upload refusal sets `submission_failed` on the batch and leaves otherwise runnable rows pending. Keep that existing ownership model and make the distinction explicit in the contract. The brief also promises an updated private advisory, including the limit of the fingerprint check. The working contract covers later publication, and the reviewed commits provide no evidence of the text update. Verify it privately before acceptance. The real Gemini upload is a separate outstanding acceptance check. `src/genmaster/runs/batch.py:991`.

**Noted — The changed pages need a factual pass.** Judgement. `docs/data-and-cost.md` says each request carries one row, although batch uploads can carry many rows and status and cleanup requests carry none. `docs/how-to/provider.md` should state the same Google exception as the data page, with its precise scope. `docs/reference/errors.md` should describe the unchanged local batch record and link to the restore instructions. The terminal promise in `DESIGN.md` and `docs/reference/commands.md` depends on fixing the display boundary below. The maintenance page correctly identifies the installed SDK wiring. The guided key change also drops typeahead when storing a first key. Either limit that change to removal and replacement or include key storage in the agreed scope.

**Compatibility verified locally.** I used `git archive v0.6.0 src` to run the old CLI, then used the corresponding `run status`, `run apply --id ID --yes` and `run batch-collect RUN --wait` commands at `202a486`.

```text
v0.6.0 run on 202a486: complete
v0.6.0 saved preview on 202a486: {'completed': 1} calls: 1
v0.6.0 batch on 202a486 after restore: complete
```

## Part 2 — Security and test evidence

**Must-fix — An approval can still take a key entered before the question appears.** Judgement from the call order. `page.confirm` captures the question, flushes the terminal and then calls Typer, which displays it. Guided confirmation clears prompt_toolkit’s saved keys and the terminal before starting the application’s first render. Each path leaves a window between the flush and the question becoming visible. The direct prompt also flushes only once across invalid answers and re-prompts. Put the input gate at the rendered question for each approval, including a re-prompt. Define when the prompt is ready to accept a key and test that boundary. `src/genmaster/cli/page.py:746`, `src/genmaster/cli/interaction.py:253`.

I traced `require_permission` through start, one-shot, apply, resume, sample runs, project reset and removal, and skill installation and removal. Direct partial export also uses `page.confirm`. Guided resume and replay share the guarded confirmation. Guided export uses a separate confirmation and writes a separate output file.

**Must-fix — A background approval can fail when brought back to the foreground.** I called `colours.drop_early_keys()` in a background process group on a macOS pseudo-terminal, then brought the group to the foreground and continued it. The flush interrupted the process before the question, then raised an error on continuation. Make the approval wait for foreground ownership before changing terminal state. After interruption, re-establish the question and the input gate before accepting an answer. `src/genmaster/cli/colours.py:154`.

```text
background flush stopped with SIGTTOU
termios.error: (4, 'Interrupted system call')
foreground continuation exit: 1
```

**Must-fix — The Google exception ignores the target port.** Judgement from `stay_at`. Exact-origin comparison includes scheme, host and port. The Google branch checks HTTPS and the hostname suffix, so it also admits a different port on the same Google host. It enables that exception for any recipe host ending in `.googleapis.com`. Restrict the exception to the approved first-party Gemini origins and the HTTPS port that policy permits. Add a test for a port change within the Google family. `src/genmaster/providers/contract.py:195`, `src/genmaster/providers/gemini.py:540`.

**Must-fix — Batch collection verifies disk contents separately from the connector it uses.** Judgement from the call order. Both collection paths read the recipe before taking the run lock. The check under the lock reads disk again and compares the connector’s API format, so a successful check does not establish that the connector’s endpoint came from the verified bytes. `--wait` keeps that connector through subsequent polls. The repair is to build from the recipe bytes that passed verification under the lock. Apply that invariant to the other saved-run connector factories as well. The run lock coordinates GenMaster processes. It cannot prevent an outside editor from changing the file. `src/genmaster/app/runs.py:1534`, `src/genmaster/app/runs.py:1597`, `src/genmaster/app/runs.py:2562`, `src/genmaster/runs/batch.py:1041`.

I traced the batch routes by state. Missing batches, legacy uncertain submissions, and preparing or prepared batches make no collection call. Submitting and submission-unknown batches can list and then poll. Submitted batches can poll, download and clean up. Collecting and collection-failed batches can recover local results and clean up, and collection-failed can return to polling. Terminal records can retry interrupted cleanup. Those collection branches share the fingerprint check. Status, watch and inspect use local state. Saved apply, resume and guided replay go through execution checks, and the separate batch submission and abandonment paths validate the persisted binding before provider contact.

**Noted — A destination refusal can look transient to batch wait.** Calling `_classify_gemini_error(OtherAddressError("Destination refused."))` and checking its membership in `_BATCH_WAIT_TRANSIENT_ERRORS` gave:

```text
Gemini refusal: ProviderAmbiguousError
Batch wait retries this class: True
```

Preserve the destination refusal as a distinct reason so collection can stop polling and show the remedy. Keep billing and submission ownership conservative for a request that reached the approved endpoint. Cleanup is best-effort and logs individual delete failures. `cleanup_attempted` means the pass ran. It does not establish that each file was deleted. `src/genmaster/providers/gemini.py:1205`, `src/genmaster/app/runs.py:1657`, `src/genmaster/runs/batch.py:716`.

For the refusals exercised by `tests/e2e/test_local_address.py`, I read the saved records with `genmaster --output jsonl --no-input run inspect demo RUN --job 0001`. All four cases contained both addresses and the remedy, and none exposed the dummy key.

| Refused request | Row status | Generation possibly billed | Dispatch certainty |
|---|---|---|---|
| Gemini generation | `failed_request` | Yes | `response_received` |
| Chat generation | `failed_request` | Yes | `unknown` |
| Responses generation | `failed_request` | Yes | `unknown` |
| Gemini upload | `failed_request` | No | `not_sent` |

The upload result describes generation. The approved service had already received the upload initiation. I traced the installed synchronous clients through Chat and Responses generation, Gemini Interactions, file initiation and byte upload, file polling, batch create/get/list and pagination, download and deletion. Those paths use the hooked HTTP clients. The hook governs the request URL. Configured proxies still apply to remote endpoints, as documented, and loopback proxy bypass passed for all three formats.

**Noted — The new tests catch the main faults and leave specific gaps.** Judgement from the assertions, plus the checks above.

- **Address tests.** The 302 and 307 cases fail if any request reaches the second listener, and the upload test also checks the row outcome. The allowed-origin test calls the hook directly, so it would pass if an SDK stopped following redirects altogether. I separately ran `genmaster run start demo --yes` through a same-origin 307 on each stand-in. All three completed one row with one redirect and one successful request. Keep a wire check for this and add a redirected batch or file-management call to cover the SDK’s other request paths. Assert the JSON inspection fields as well as the human output.
- **Batch tests.** The six edit cases count provider calls and compare event files byte for byte, and the restore test checks completion. They exercise a valid `retry_count` edit in `submitted`, `collection_failed` and `submission_unknown`. Add a case for interrupted terminal cleanup and a malformed recipe. Test that connector construction uses the same verified snapshot.
- **Terminal tests.** The current cases catch queued input before startup, during the colour exchange and between guided questions. They also check that a later `y` works. The fixed delay does not exercise the boundary between flushing and rendering, and the guided case covers resume rather than replay. Add checks at that boundary, a job-control test, and coverage for Enter defaulting to No.

I ran the focused suites with the original checkout’s `.venv/bin/python -m pytest` and `PYTHONPATH` pointing to the scratch source. The address, batch, terminal, setup and provider suites reported **813 passed, 9 skipped**. The loopback proxy, Gemini wire and preview-confirmation suites reported **101 passed**. The retry, headless and terminal-result suites reported **38 passed**. I used local stand-ins throughout. I left the reported full suite, lint, types and website checks as supplied evidence. No commit or tracked change was made. The temporary 0.6.0 source copy remains in system temp because its move to Trash was denied.

