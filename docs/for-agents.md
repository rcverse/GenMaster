# GenMaster for coding agents

Read this when you reach GenMaster on a user's behalf. It takes you through three steps in
order: check that GenMaster fits, read its skill, and follow the skill's onboarding. From then
on, the operator skill governs everything you do with GenMaster.

Until the skill's reading question is answered, do not open or print the user's task files;
judge the fit from what the user tells you.

## 1. Check the fit

GenMaster applies one set of instructions to every row of a table, each row on its own. Typical
uses are classifying, coding, extracting, summarising or generating across hundreds or thousands
of records (survey answers, interview segments, abstracts, documents, images). It sends one
request per row through Gemini or an endpoint that documents OpenAI Responses or Chat
Completions. It freezes the prompt, settings and rows each run uses, records every request and
response in the run's event log, and resumes without paying twice for finished rows. A Gemini
provider batch is always a new run carrying every row, so rows already run in a pilot are sent
and paid for again.

It fits when the same instructions make sense for each record alone, and the user wants results
they can join back to their own data on a key column. Tell the user it is the wrong tool when:

- the task is a few items you can handle in the chat;
- the work needs several records at once, such as developing themes, deduplicating,
  synthesising or statistics;
- it needs something GenMaster does not do: conversation or memory between rows, tool calls,
  streaming, image or audio output, fallback between providers, provider batch except on
  Gemini, or a cost estimate (the user checks their provider's pricing).

## 2. Reach the protocol before inspecting task data or installing

The operator skill is the protocol, and it covers installation. GenMaster installs from PyPI
as `genmaster`, but read the skill from this repository first, before installing GenMaster or
running its task commands:
[src/genmaster/skills/genmaster/SKILL.md](https://github.com/rcverse/GenMaster/blob/main/src/genmaster/skills/genmaster/SKILL.md),
with its references beside it in `references/`, each read before entering or resuming the
step it governs. The main file supplies the shared protocol, not the entire command manual.
If the user supplied a `.whl` installation file (a Python wheel) instead, open it as a ZIP archive. Read
`genmaster/skills/genmaster/SKILL.md` inside it without installing the package. Read the
references it selects from `genmaster/skills/genmaster/references/` in that same archive.
Python's standard-library `zipfile` can read these members. This is package inspection;
task tables, codebooks, documents and outputs wait for the protocol's reading question.

Once GenMaster is installed, `genmaster skill --print` prints the copy that ships with the
installed CLI, and the skill's version check tells you which copy to follow.

The skill rests on two consents. First, ask before you open the user's data. Second, before
anything is spent or sent to a provider, get the user's explicit yes to a saved preview they
have seen. A configured key is not consent to send data, and the key is the user's to type.

## 3. Follow its onboarding

When GenMaster is not installed or has never been connected to a provider, the skill's
onboarding comes first. An explicit setup request covers the read-only local software check.
Ask before installing anything, and wait for the user's decision at each setup step.
For a user who is new to GenMaster and has a table waiting, the skill has a short way: install, then
six things agreed one question at a time, ending at a preview of the first five rows that the user
approves or not. When the task needs more design, guide them through three numbered steps instead:
install GenMaster, decide whether to save the optional agent skill, and choose the folder. Then follow
task intake. Standalone setup adds provider, key and a three-row trial, then a receipt.

Installing the skill writes into the user's home directory; the onboarding offers it with
`genmaster skill --dry-run`, then `genmaster skill --yes`.
Contract: [agent skill](cli-reference.md#agent-skill).

The skill relies on these contracts: [saved previews](cli-reference.md#saved-previews-and-plan-application),
[operating runs](cli-reference.md#operating-runs), [run evidence](cli-reference.md#run-evidence)
and [exit status](cli-reference.md#exit-status).

## Changing GenMaster itself

If you are working on this repository rather than with the tool, follow [AGENTS.md](https://github.com/rcverse/GenMaster/blob/main/AGENTS.md).
