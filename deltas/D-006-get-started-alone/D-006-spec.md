# D-006 — get started alone
D-006-get-started-alone · depth: normal · 2026-12-27 · source: `docs/dev/specs/improvement-backlog.md`, G7, G8 and the small fixes

The goal, agreed on 2026-12-27: a stranger can use GenMaster without the owner's help, and trust the answers enough to
use them. This delta is the first half. Setup asks about 16 questions, wants the prompt as a file, never asks for the
model, and ends without an answer.

## The brief

**What you will get**
- `genmaster setup` takes a newcomer from their own table to their first five answers. It asks six things, some with a
  short follow-up: the table, the prompt, the columns, what should come back, the model, the key. It chooses the rest,
  shows what it chose, and shows the exact preview before anything is sent.
- The prompt can be typed there. No file has to be made first.
- "One answer from a list", such as `include, exclude, maybe`, works without a JSON Schema file. An answer outside the
  list is marked as failed.
- A model on your own computer, such as one in Ollama, works without a key, and one short page shows how.
- The home page and the README open with what sets GenMaster apart, say why not to just ask an agent, and say where
  GenMaster came from.
- The README and the tutorial start with the quick way: setup, and `run one-shot` for one command. The saved steps follow.
- The home page is linked from the README, PyPI and GitHub. "Agent-native" goes. The opening is no longer three times
  as tall without animation, and nothing is cut off on a phone.

**What it will not do**
- Nothing is sent without a preview and a yes. The answer is no unless you say yes.
- Every other command, every script, and projects made before keep working as they are.
- Setup no longer asks about rarer choices: named columns, an empty table, templates, speed and retries. The commands for
  them stay, and setup says where they are.
- It does not change the default model, add dark mode to the home page, or translate a page. D-004 stays parked until
  these pages are accepted.
- It does not check quotes, compare prompts by numbers, or estimate cost. Those come after newcomers have tried this.

**How you will be shown that it works**
- A timed walk in an empty folder, from installing to five answers, before and after. The target is five minutes.
- The same walk with a real model in Ollama on this Mac: real answers, no key, no cost.
- The home page before and after, on a computer and a phone, with and without animation.
- Setup stopped at each question, and a no at the send: nothing sent, and what was saved is named.

**Your calls**
1. Which opening for the home page: A, as now; B, "Ask one question of every row in your table"; or C, "Every row gets an
   answer or a reason", with a table that shows it? — I recommend C, because the table explains GenMaster before anyone
   reads. It pushes "Get started" lower on a small screen.
2. May setup offer to send the first five rows, after the preview? Today it promises to send nothing. — I recommend yes,
   because an answer is what a newcomer came for. The other answer keeps the promise, and they copy two more commands.
3. Is "one answer from a list" part of this? — I recommend yes. Sorting is the most common job, and a newcomer cannot
   write a JSON Schema. The other answer leaves free text, which is hard to count.
4. May I install Ollama and one small model on this Mac to test it, about 3 GB of your 7.6 GB free, and remove both at
   the end? — I recommend yes. The other answer is a page about Ollama that nobody has tried.
5. Is this the line about where GenMaster came from? "GenMaster grew out of education research, where every answer has to
   be defended." — I recommend it, or your own words.
6. May I set the website link, the description and the topics on the GitHub page at the end? — I recommend yes. You can
   change them back there at any time.

## The working contract

### Acceptance
1. In a terminal, setup asks for: the table or a folder; the prompt, typed or from a file; the columns to send; what
   comes back; the service and model; the key when none is found. A follow-up appears only where an answer needs it.
2. The project name comes from the file and the recipe is `default`. A name that is taken gets a number. Both are shown
   before anything is saved, with the other defaults, and `recipe configure` is named for changes.
3. A typed prompt is saved in the recipe as the same text file that a chosen one is.
4. "One answer from a list" makes a schema with `answer`, limited to the typed words, and `reason` when asked for. An empty
   list, a repeated word and a blank word are refused at the question. Failed answers follow the present rules.
5. "Several columns" takes a schema file, as today. "Free text" is as today.
6. The service choices are Gemini, OpenAI, a model on this computer, and another service with its address and format. The
   model is always asked; Gemini's default is offered.
7. A recipe whose address is on this computer needs no key: authoring, preview, setup, start, resume and one-shot accept
   it, the preview says that none is needed, and a key that is named and set is still used. Any other address needs a key
   as today. No key from the shell is sent to a local address unless the recipe names it.
8. After saving, setup shows the preview of the first five rows, or of all when there are fewer, and asks to send, with no
   as the default. A yes applies that saved preview by the ordinary route, then shows the answers beside the rows and the
   next commands. A no, a missing key or Ctrl-C sends nothing and prints the command that previews the same rows.
9. For a folder, each file is attached and no column question is asked.
10. Setup makes its recipe the project's default.
11. The message about a missing key reads as a sentence.
12. A page on local models has the exact address and settings, tried with Ollama itself, and says that small models may
    follow the answer format less well. The tutorial can be finished with it.
13. The README has the quick way in its first screen of commands, and shows `run one-shot`. The tutorial starts with it.
14. The home page's opening is the owner's choice in call 1, and its claims are ones the product keeps. Its terminal
    demonstration is recorded from the new setup. Without animation the opening is at most a third taller than with it;
    at 390 pixels no text is cut off.
15. The home page and README answer "why not just ask my agent", and hold the line from call 5.
16. The package's homepage is the website. The change reaches PyPI with the next release.
17. The skill, the reference pages and `docs/commands/workspace.md` describe setup and keyless local addresses as they are.

### Decisions
1. Setup ends in the ordinary saved preview and its application, so the consent and the records are the same as anywhere.
2. The list of answers is a schema like any other. Validation, export and comparison need no second rule.
3. "On this computer" is the loopback rule that already decides where plain `http` is allowed.

### Touched seams
- Guided setup; recipe authoring; key lookup and its preflight; previews; the packaged skill.
- Truth files: `README.md`, `PRODUCT.md` (positioning, setup), `DESIGN.md` (the opening), `docs/install.md`,
  `docs/tutorial.md`, `docs/index.md`, `docs/how-to/provider.md`, `docs/how-to/try.md`, `docs/commands/`,
  `docs/reference/`, the home page and its recordings, `pyproject.toml`'s links.
- Overlap: D-004 has translated the home page, README, `index.md`, `concepts.md` and `tutorial.md`. The owner parked it.

### Deferrals
- G4, then G5 and G6 — after three to five newcomers have tried this. G9 to G11 — after those.
- Dark mode for the home page, and the default model — when the owner asks, or before wide promotion.
- One example with a real provider's answers — with G4.
Ledger: G7, G8 and the small fixes settled here; the home page's opening in `website-follow-ups.md` settled by call 1;
"shorten first setup" in `operator-experience-backlog.md` settled here; the rest not due.
