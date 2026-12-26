---
name: release
description: Prepare a GenMaster release with the owner, run the release workflow, and verify the published package.
disable-model-invocation: true
---

# Release GenMaster

The release workflow (`.github/workflows/release.yml`) owns the mechanics: version bump in
every place it is written, gate, build, commit, tag, PyPI upload through trusted publishing,
GitHub Release. This skill owns the judgement around it. Every outward action waits for the
owner's yes; the owner approves the `pypi` deployment in GitHub themselves.

Run `genmaster` locally only as `env -u GEMINI_API_KEY -u OPENAI_API_KEY genmaster …`: the
owner's shell exports real keys.

## 1. Orient

Find the last release tag (`git describe --tags --match 'v*' --abbrev=0 origin/main`), fetch, and list the
commits since it on `origin/main`. Read `docs/dev/specs/release-follow-ups.md` for items due
in this release.

Done when: the local tree is clean and equal to `origin/main`, CI is green on that commit
(`gh run list --branch main --limit 1`), and you hold the full commit list since the tag.

## 2. Classify

Mark each commit as an **observable change** (commands, flags, fields, states, remedies, skill
text, anything README or `docs/` describes) or internal. Recommend the bump:
`patch` for fixes and wording, `minor` for new or changed observable behaviour, including any
change an operator must adapt to while the version is below 1.0. `major` is the owner's call.
With no observable change and nothing a user would notice, recommend no release.

Done when: every commit since the tag is classified.

## 3. Release review

Read `docs/dev/maintenance-concerns.md` and check each entry the classified changes touch
against its owning code. Check that README, `docs/commands/`, `docs/reference/`, `llms.txt` and the
packaged skill agree with the behaviour being released (AGENTS.md, "CLI Changes").

Done when: every touched entry and document is checked, and each mismatch is either fixed in
its own commit with the owner's consent and pushed with green CI, or listed for the owner.

## 4. Propose

Draft release notes for people who use GenMaster, in README's voice: what changed for them,
then the install line (`pipx install genmaster`, `uv tool install genmaster` or
`pip install genmaster`). Put to the owner, in one message: the bump with its grounds, the
review result, the notes. Wait for their yes.

Done when: the owner has approved the bump and the notes.

## 5. Run the workflow

When `.github/workflows/release.yml` changed since the last release, rehearse it first:
`gh workflow run release.yml -f bump=BUMP -f dry_run=true`, then `gh run watch RUN --exit-status`.
Otherwise start with the release: `gh workflow run release.yml -f bump=BUMP`. It runs the checks and
builds before it pushes anything.

When the run waits at `publish`, check the files that will go out:

1. Download them: `gh run download RUN -n dist -D DIR`.
2. Install the wheel into a fresh Python 3.12 virtual environment. `genmaster --version` and
   `genmaster skill --print` give the new version.
3. The wheel's `genmaster/` folder equals `src/genmaster` at the new tag.
4. Against a local stand-in, it applies a preview saved by the last published version, and applying it
   again sends nothing.

Then give the owner the run's link and the results. Their approval in the Actions tab publishes to PyPI,
which never accepts the same version twice.

Done when: every job of the release run succeeded.

If a job fails:

- `prepare` before its push step: nothing left GitHub's runner. Fix on `main`, then rerun.
- `publish` or `github-release`: `gh run rerun RUN --failed`. PyPI ignores files it already
  holds.
- A check of the waiting files fails, or the owner declines publishing: `main` already carries the release commit and tag. With the
  owner's consent, delete the tag on both sides and revert the release commit, or approve later.

## 6. Verify and finish

Replace the generated notes with the approved ones: `gh release edit vX.Y.Z --notes-file FILE`.
Install from PyPI into a fresh Python 3.12 virtual environment with `--no-cache`, run
`genmaster --version` and `genmaster skill --print`, and compare the files' SHA-256 on PyPI
with the GitHub Release assets and the files checked before approval. `git pull --ff-only` to bring the release commit home. Update
`release-follow-ups.md`: close what this release did, add what it left open.

Done when: the PyPI install prints the released version, the skill reports it, the hashes
match, the GitHub Release carries the approved notes, and the follow-ups file is committed.
