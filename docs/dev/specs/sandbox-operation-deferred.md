# Deferred: operating GenMaster inside agent sandboxes

Status: deferred notes from the phase-10 operator walk triage
(retired to git history: `git show fb83c16:docs/reviews/2026-10-13-phase-10-operator-walk.md`),
written 2026-10-13. Not scheduled.

The walk ran one sandbox profile: Codex CLI `workspace-write` on macOS. It denied `ps`, which
broke `run stop` and liveness until 0.3.2 replaced signals with a stop-request file and made
liveness depend on the held run lock alone. A sweep of `src/genmaster` found no other
sandbox-sensitive calls: the `ps` subprocess and `os.kill` were the only two, and both are off
the stop path; every temporary file is created inside its target directory.

- **`skill` install with a read-only `HOME`.** Observed at 0.3.3 with a temporary read-only
  `HOME`: `skill --agent claude --yes` previews the target, then exits 1 with
  "Could not install the skill at …/.claude/skills/genmaster: [Errno 13] Permission denied".
  The message names the cause but no next step. An agent that cannot write `HOME` can still
  read the skill with `skill --print`; the error, or a remedy in
  `cli/present.py::_infer_error_context()`, could say so.
- **Outbound network blocked.** Not observed. A sandbox that blocks network access fails a
  provider request at connect stage, which GenMaster classifies as non-delivery and may resend
  up to the recipe's retry count. What the operator then reads (the final `failed_request`
  message and any remedy) has not been checked against a sandbox's actual refusal, which may be
  a DNS failure, a refused connection or a proxy error.
- **Other sandboxes.** Claude Code's sandbox and Linux sandboxes (bubblewrap, seccomp-based
  Codex profiles) are untested. Layer A records which profile it ran in its provenance; a
  profile that denies something the walk's profile allowed is a new finding.
