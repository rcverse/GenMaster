# D-006 — get started alone
D-006-get-started-alone · depth: normal · 2026-12-27 · source: `docs/dev/specs/improvement-backlog.md`, G7, G8 and the small fixes

The goal, agreed on 2026-12-27: a stranger can use GenMaster without the owner's help, and trust the answers enough to
use them. This delta is the first half. Setup asks about 16 questions, wants the prompt as a file, never asks for the
model, and ends without an answer.

## The brief

**What you will get**
- `genmaster setup` asks a newcomer six things, some with a short follow-up: the table, the prompt, the columns, what
  should come back, the model, the key. It chooses the rest and shows what it chose. It ends with the exact preview of
  the first five rows and one command to paste, which sends them. Setup itself sends nothing.
- A newcomer who works through a coding agent gets the same short way in the conversation: the same six things, asked
  one at a time with choices to pick from, then the preview of the first five rows of their own table. The agent still
  asks before it reads the data and before anything is sent.
- The prompt can be typed in setup. No file has to be made first.
- What comes back is free text, or structured output from a JSON Schema file, the same two kinds as everywhere else in
  GenMaster.
- A model on your own computer, such as one in Ollama, works without a key. One short page shows how, what it is good
  for, and what can still leave the computer.
- The home page keeps its headline, "Batch LLM jobs without writing another script". The text under it, and the README's
  opening, add what sets GenMaster apart: you see what will be sent before you pay, and every row comes back with its
  answer or the reason it has none. Both say why not to just ask an agent.
- The README and the tutorial start with the quick way: setup, and `run one-shot` for one command. The saved steps follow.
- The home page is linked from the README and PyPI. "Agent-native" goes. The opening is no longer three times
  as tall without animation, and nothing is cut off on a phone.

**What it will not do**
- Setup sends nothing, as today. Sending stays a separate command that you give yourself.
- The agent's rules about reading data, spending money and handling keys stay as strict as they are.
- GenMaster does not promise that data stays on the computer. It says which address the rows go to. What a coding agent
  reads, and what Ollama does with its own cloud models, are outside its control.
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
- Setup stopped at each question: nothing sent, and what was saved is named.
- A conversation with a real coding agent, from "help me sort this table" to five answers, before and after.

**Your calls**
1. Which opening for the home page: the present one; "Ask one question of every row in your table"; or "Every row gets an
   answer or a reason", with a table? — I recommended the last. **Ruled:** the present headline, because "batch LLM job"
   is the most accurate description. Shown: `opening-a`, `-b` and `-c.html`.
2. May setup offer to send the first five rows? — I recommended yes, then no when the owner asked whether it goes beyond
   setup. **Ruled:** no, sending stays a separate command.
3. Is "one answer from a list" part of this? — I recommend yes. Sorting is a very common job, and few newcomers can write
   a JSON Schema. The other answer leaves free text, which is hard to count. **Ruled:** yes; then no, after the owner's
   first try-out: it does the same as a schema file, and solves a problem that nobody has reported.
4. May I install Ollama and one small model on this Mac to test it, and remove both at the end? — I recommend yes, with
   `qwen3.5:2b`, a 2.7 GB download of the 7.6 GB free. The other answer is a page about Ollama that nobody has tried.
   **Ruled:** yes.
5. A line about where GenMaster came from? — **Ruled:** no line.
6. May I set the website link, the description and the topics on the GitHub page? — **Ruled:** later.

7. May I test the agent's way with a real coding agent, once before and once after? It uses some of your subscription. — I
   recommend yes, because the skill's text has never been tried on a newcomer's way in. The other answer checks the text
   alone. **Ruled:** yes.

## The working contract

### Acceptance
1. In a terminal, setup asks for: the table or a folder; the prompt, typed or from a file; the columns to send; what
   comes back; the service and model; the key when none is found. A follow-up appears only where an answer needs it.
2. The project name comes from the file and the recipe is `default`. A name that is taken gets a number. Both are shown
   before anything is saved, with the other defaults, and `recipe configure` is named for changes.
3. A typed prompt is saved in the recipe as the same text file that a chosen one is.
4. What comes back is free text, or structured output from a JSON Schema file. Both work as they do in any recipe, and
   failed answers follow the present rules.
5. Free text that would fill a column the table has, and a schema file that a recipe or the export would refuse, are
   refused at the question.
6. The service choices are Gemini, OpenAI, a model on this computer, and another service with its address and format. The
   model is always asked; Gemini's default is offered.
7. A recipe whose address is on this computer may name no key: authoring, preview, setup, start, resume and one-shot
   accept it, and the preview says that none is needed. A key that it names is used, and is refused when missing, as
   today. Any other address needs a key as today. No key from the shell is sent to a local address unless the recipe names it. Screens name the address and
   never say that data stays on the computer.
8. After saving, setup makes the ordinary saved preview of the first five rows, or of all when there are fewer, shows it,
   and prints the one command that applies it. It says that this command sends the rows and may cost money. With no key
   found, it says so and prints the command that stores one. The result of that apply names the command that shows the
   answers.
9. For a folder, each file is attached and no column question is asked.
10. Setup makes its recipe the project's default.
11. The message about a missing key reads as a sentence.
12. A page on local models has the exact address and settings, tried with Ollama itself. It says what a small model suits
    and what it does not, that small models may follow the answer format less well, that a coding agent sends what it
    reads to its own provider, and that Ollama can run cloud models through the same local address, with the setting that
    turns them off. The tutorial can be finished with it.
13. The README has the quick way in its first screen of commands, and shows `run one-shot`. The tutorial starts with it.
14. The home page keeps its headline and the crossed-out script names. The text under it makes only claims the product
    keeps. Its terminal
    demonstration is recorded from the new setup. Without animation the opening is at most a third taller than with it;
    at 390 pixels no text is cut off.
15. The home page and README answer "why not just ask my agent".
16. The package's homepage is the website. The change reaches PyPI with the next release.
17. The skill has a short way in for a newcomer with a waiting table: the same six things, one question at a time, each
    with choices and a recommended one, using the app's own choice menu where there is one. What the user has already said
    is not asked again. It ends at the Send card for the first five rows of their table. The separate permissions to
    install, to read and to send stay. It offers a model on this computer, and says that this keeps rows private only
    if the agent does not read them. A user without a table can start with the tutorial's.
18. The reference pages and `docs/commands/workspace.md` describe setup and keyless local addresses as they are.

### Decisions
1. Setup ends in the ordinary saved preview, so the consent and the records are the same as anywhere, and sending keeps
   one owner.
2. Setup takes a schema as a file, the one form a recipe has. Validation, export and comparison need no second rule.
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
- The website link, description and topics on the GitHub page — before promotion, on the owner's go-ahead.
Ledger: G7, G8 and the small fixes settled here; the home page's opening in `website-follow-ups.md` settled by call 1;
"shorten first setup" in `operator-experience-backlog.md` settled here; the rest not due.
