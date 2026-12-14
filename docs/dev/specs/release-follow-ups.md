# Release follow-ups

Status: open items from the 0.1.0 release (published to PyPI, tagged `v0.1.0` and released
on GitHub on 2026-12-14). The first item is due before 0.1.1; the rest need their own
approval. Releases go through the `/release` project skill. The
release plan, the 2026-12-06 release audit and the 0.1.0 verification record are in git
history (`git log --diff-filter=D --name-only -- docs/`).

## Before 0.1.1

**Trusted publishing setup (owner).** `.github/workflows/release.yml` publishes through PyPI
trusted publishing, which needs two one-time settings before its first real run:

1. On PyPI, `genmaster` → Publishing → add a GitHub publisher: owner `rcverse`, repository
   `GenMaster`, workflow `release.yml`, environment `pypi`.
2. On GitHub, Settings → Environments → `pypi` → required reviewers: the owner.

Then revoke every PyPI token for the account; 0.1.0 was uploaded with one.

## Not covered by the 0.1.0 live runs

The live runs sent `thinking_level: low` on every format and `media_resolution: low` on one
Gemini PDF part, each at its provider's default endpoint. Not exercised live:

- `media_resolution` values `medium`, `high` and `ultra_high` on PDF parts. GenMaster sends
  the value as an open string on the same field that `low` proved, so what remains is
  Google's acceptance of each value; a refusal fails the row as `failed_request` with the
  provider's message.
- thinking levels other than `low`, customized prompt mode, 429 and cut-off replies, batch,
  and endpoints other than Google's and OpenAI's.

## Loopback proxy bypass

All three formats reach a loopback endpoint directly, past any configured proxy
(`providers/contract.py::loopback_proxy_mounts`); `tests/e2e/test_loopback_proxy.py` pins it
with environment proxies. Open:

- The macOS system-proxy route was not observed after the fix, because the system proxy was
  off at the time. With a proxy app on, run the full suite once.
- A remote endpoint behind a failing proxy reports `Provider message: Error code: 502` with
  no remedy that mentions proxies. A remedy trigger would have to tell a proxy's 502 from a
  provider's own 502 without firing on the latter.

## Packaging

- The sdist built by `uv_build` carries `pyproject.toml.orig`, identical to
  `pyproject.toml`. It is cosmetic; check it again when the build backend changes.
- `[build-system]` pins `uv_build>=0.9.4,<0.10.0`; uv's documentation shows the 0.13 line.
  Whether to move the pin or switch to Hatchling (the more common backend for new PyPI
  projects, and easier for source-based distributions) is an open choice.

## Tests

`tests/e2e/test_walk.py::test_two_processes_apply_one_plan_create_and_dispatch_once` has
failed under parallel load before and passed alone. It has no timing assumption beyond a
30-second budget and passed in every parallel suite run since. If it fails under
`pytest -n auto`, rerun it alone before treating the failure as a regression, and diagnose
it if it recurs.
