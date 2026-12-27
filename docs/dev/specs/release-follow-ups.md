# Release follow-ups

Status: open items from the releases so far: 0.1.0 and 0.2.0 on 2026-12-14, 0.3.0 on 2026-12-24,
0.4.0 on 2026-12-25, 0.5.0 on 2026-12-26 and 0.6.0 on 2026-12-27. Each item needs its own approval. Releases go
through the `/release` project skill and `.github/workflows/release.yml`, which publishes through PyPI trusted
publishing. 0.6.0 was installed from PyPI into a fresh Python 3.12 environment: it printed `0.6.0`, its
skill reported `genmaster-version: "0.6.0"`, and both files' SHA-256 matched the GitHub Release assets and
the files checked before the owner approved. It applied previews that 0.5.0 had saved, for all four commands
that send, against a local stand-in. Earlier plans and verification records are in git history
(`git log --diff-filter=D --name-only -- docs/`).

## Before the next release

- **Settle the draft security advisory** in the repository's private advisories on GitHub.
- **Release now that D-007 is merged.** The website shows the setup of D-006 and the screens of D-007, and 0.6.0 has neither.
- **A `y` typed before the approval question appears counts as its answer**, so a send can be approved before its preview was
  seen. Questions about paying or deleting drop the keys typed before them: `page.confirm` in `cli/page.py`. The owner
  approved this repair on 2026-12-27.
- **Say in the notes** that every screen has a new layout, so a script that reads the screens meant for people sees other text, while
  `--output jsonl` and the exit statuses are the same. Say too that `genmaster setup` asks other questions than in 0.6.0 and ends at a saved preview, that a
  recipe for an address on this computer needs no key, and that no shell key goes to such an address unless the recipe
  names it.

## Due since 0.6.0

- **Try a file that Excel itself saved.** The Excel files tried so far came from openpyxl, and one from LibreOffice.
- **Check that old previews still apply.** `demonstrate.py` in the folder at the tag `archive/D-005` runs previews of
  the last release against a new one: `git show archive/D-005:deltas/D-005-every-row-any-table/demonstrate.py`. It
  was used for 0.6.0; put it, or its like, in the repository when it is next needed.

## Due since 0.5.0

- **Newer libraries.** Google Gen AI, OpenAI, Typer, Zensical and Ruff have newer versions. 0.5.0 and 0.6.0 left
  them out: they get a change of their own, with a check against a real provider. Read
  [the maintenance concerns](../maintenance-concerns.md) first.

## Due since 0.4.0

- **Record the terminal clips again.** `demo/README.md` publishes clips only from a released version, and
  0.6.0 has the present previews and exports. `demo/tapes/` waits for its questions but has not been run
  with them. The screens and setup's questions changed again after 0.6.0, so record them from the release that has those.
  `docs/guide.md` says that the present clips show 0.2.0.
- **No comparison workbook has been opened in Excel itself** since sheet names were made to follow Excel's
  rules. They were read back with openpyxl. Open one made from a recipe called `review?draft` and one from
  two long names that start alike.
- **The agent's cards have not been tried with a live agent** in their 0.5.0 wording. It uses quota, so
  ask first; [operator-experience-backlog.md](operator-experience-backlog.md) says how to compare.

## Found during the 0.3.0 work

- **No live provider call.** Everything new from 0.3.0 to 0.6.0 was checked against local stand-ins. A changed
  waiting time, a batch that Google refuses and a batch that Google no longer has were not tried live.
- **The default model is a generation old.** On 2026-12-24 Google's model page listed
  `gemini-3.8-flash` as stable and called it the previous generation. Choosing another default is a
  product decision.
- **Merging publishes the site before the package.** The site went live when the pull request was
  merged, and the package followed after the release run and the owner's approval. Until then the docs
  describe a version nobody can install.

## Found during the 0.2.0 work

- **CI actions target Node 20.** Every CI and release run warns that `actions/checkout@v4`
  and `astral-sh/setup-uv@v6` target Node 20, which GitHub has deprecated and now runs on Node
  24. Move both to versions that target Node 24.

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
  no remedy that mentions proxies, or only `Connection error`. A remedy trigger would have to tell a
  proxy's 502 from a provider's own 502 without firing on the latter. The owner ruled on 2026-12-26 that
  this waits until a user meets it.

## Packaging

- The sdist built by `uv_build` carries `pyproject.toml.orig`, identical to
  `pyproject.toml`. It is cosmetic; check it again when the build backend changes.
- `[build-system]` pins `uv_build>=0.9.4,<0.10.0`; uv's documentation shows the 0.13 line.
  Whether to move the pin or switch to Hatchling (the more common backend for new PyPI
  projects, and easier for source-based distributions) is an open choice.
