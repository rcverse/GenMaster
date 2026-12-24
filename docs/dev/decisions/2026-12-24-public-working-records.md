# Working records are public and travel by git

A fresh clone from GitHub must hold everything needed to carry on, on any machine. The repository is
public, so briefs, logs, reviews and observations are committed and pushed as work happens, and
everyone can read them. They were not kept private, because the harness reads approvals and progress
from commits, and an ignored file stays on one machine.

## Consequences

- Deleting a record later leaves it in git history, so each commit is checked before it is made.
- A security weakness with no released fix goes in a private GitHub security advisory.
- Maintainers' files live in `docs/dev/`, because the rest of `docs/` is the published website.
