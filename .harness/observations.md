# Observations

One line per first occurrence: a mistake, a surprise, or an improvement to the harness. The same kind
appearing twice gets a real fix. This file is public.

- 2026-12-24 · `tests/e2e/test_gemini_wire.py::test_batch_lifecycle_over_the_wire[False]` failed in one
  of two full parallel runs (the stand-in answered `batches/2` where the test expects `batches/1`), and
  passed alone. Possibly flaky; cause not found.
- 2026-12-25 · `site/record.py` could not finish: 0.3.0 gave setup a new question and nobody recorded the
  page again, so nothing noticed. No check runs the recorder.
- 2026-12-25 · `tests/cli/test_unexpected_boundary.py::test_console_entrypoint_has_one_unexpected_error_boundary`
  failed once in a parallel run (the message did not reach the captured stderr), and passed in every
  repeat. Possibly flaky; cause not found.
- 2026-12-25 · Editing `docs/how-to/batch.md` broke a test under `tests/cli/` that the task's check had
  left out: it ran `tests/docs` and not every test that names the page. The next full run caught it.
- 2026-12-25 · The local uv wrote `uv.lock` with format revision 3 where the file had 5. The number was put
  back by hand; an up-to-date uv avoids it.
- 2026-12-25 · Cause found for `test_batch_lifecycle_over_the_wire[False]` (2026-12-24, and again in CI on
  D-002): the Gemini stand-in held an interrupted test's batch for 20 seconds and then counted it into the
  test that was running. GenMaster had sent one request. A reset now ends the wait.
- 2026-12-25 · A command that ends in `| tail` reported success for a CI run that had failed. The text was
  read before anything was claimed; `gh pr checks` needs its own exit status.
- 2026-12-25 · Four known faults outside D-002's brief were listed for later, and a new delta was proposed
  for them, without asking the owner whether to fold them in. The harness has no step that asks. The owner
  had to ask why. At acceptance, give each open finding a recommendation: fold or park. Answered by harness
  6.1: a fault joins the open delta, and the owner rules at acceptance on any that is left out.
- 2026-12-25 · A parallel split of the suite put the end-to-end part under a shell `&`, which AGENTS.md warns
  about: three Ctrl-C tests timed out. Separate foreground commands split it safely.
- 2026-12-25 · D-002 T13 was committed after a type check of the changed source file alone, and its test had a
  type error. T14 repaired it. Type-check the whole tree, which takes seconds.
- 2026-12-26 · Again: a background watch of GitHub's checks ended in `; tail`, exited 0 for a failed run, and
  the owner was told that it had passed. Corrected in the same thread; the quirk in `AGENTS.md` covers it.
- 2026-12-26 · `tests/e2e/test_agent_eval.py::test_fixture_starts_in_its_claimed_state` failed once in CI with
  "Address already in use". Cause: `agent_eval._free_port` releases the port it found and binds it later, and
  a parallel test can take it. `operator_walk.py` and `headless_cli_smoke.py` do the same. A port outside the
  system's own range would end it.
- 2026-12-26 · `tests/e2e/test_request_timeout.py::test_the_waiting_time_is_never_sent` failed once in CI: it
  looked for `345` in every header, and the stand-in's port was 43457. It leaves the address out.
- 2026-12-27 · D-005 T6 was committed with an over-long line: lint had run in the same command, and `;` let the
  commit go ahead. The kind of 2026-12-25's type error in D-002 T13. Chain the checks and the commit with `&&`.
- 2026-12-27 · Again in CI: `test_fixture_starts_in_its_claimed_state` met "Address already in use" (2026-12-26).
  `fake_provider.free_port` picks below the range that the system hands out, and the three tools use it.
- 2026-12-27 · A check that work started in the last release goes on in this one was written by hand for 0.5.0 and again
  for D-005, both times in `.harness/staging/`. A third time it belongs in the repo.
- 2026-12-27 · `tests/e2e/test_operator_messages.py::test_rows_waiting_for_an_answer_are_not_counted_as_failures`
  failed once while other heavy work ran: it gave the first answer half a second to be saved. It waits for the
  saved answer.
- 2026-12-27 · A loop that asks again while an answer is refused also caught "this needs a terminal", so `setup` without one
  asked for ever. A test with a short time limit found it. Ask outside the `try`, and check only the answer inside it.
- 2026-12-27 · A review's reply was about to be committed before it was read against the rule on what may be public. Read a
  reply first, and only then file it.
- 2026-12-27 · Again, a suite of its own was written in `.harness/staging/` to run the tests in parts (D-005, D-006). With 16
  workers three timing tests failed; with 8, none did.
- 2026-12-27 · Again: a suite started with a shell `&` failed a Ctrl-C test (2026-12-25). `tests/_terminal.py` starts its
  programs with Ctrl-C in its normal state, so its tests pass either way.
- 2026-12-27 · Two commit messages of D-007 compared the new screens with the released ones on a point that `AGENTS.md` keeps
  out of commits. Before a message says what the old code did less well, ask whether a release still does it.
- 2026-12-27 · Again: D-007's try-out was committed as a records-only commit without lint, which covers `deltas/` too (D-002 T13,
  D-005 T6). The rule is in `AGENTS.md` now.
- 2026-12-27 · Again: `scripts/check.py` was started with a shell `&`, and three Ctrl-C tests failed (2026-12-25, D-007). The written
  rule did not prevent it. The script can put Ctrl-C back to its normal state before it starts the tests, as `tests/_terminal.py` does.
- 2026-12-27 · The colours of D-007 were measured against the background and not against the theme's own text, so answers could not be
  told from questions. Measure a colour against what stands beside it too, and look at the open question, not only at the finished page.
- 2026-12-27 · A change to the layout moved 140 quoted lines in the docs. `.harness/staging/D-007/respace.py` gave them their new spaces from
  the recorded screens. A second time it belongs in `scripts/doc_screens.py`.
- 2026-12-28 · A new test for `batch-collect --wait` ran against the old code without the fake clock of its neighbours, and waited in real time until the
  command's limit. Give a test of a wait its fake clock before the first red run.
- 2026-12-28 · A check that reads a key press right after a question met the instant in which early keys are dropped. Tests wait a moment after the
  question, as `_wait_and_press` in `tests/cli/test_questions.py` does.
