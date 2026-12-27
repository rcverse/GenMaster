"""Build the GenMaster website into site/public. Usage: python3 site/build.py

The page is page.html, style.css and page.js, filled with what record.py and save_recipes.py
recorded from GenMaster itself. The assertions stop the build when the page and those
recordings disagree. Needs Python 3.12 or later and nothing else.
"""

import base64
import json
import random
import re
import shutil
from html import escape
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT, OUT = HERE.parent, HERE / "public"
REC = json.loads((HERE / "data/recorded.json").read_text())
COMMANDS = REC["commands"]
MODEL = "gemini-helium"
NAMES = {"caffeine-review", "abstracts", "paper-screener", "screening", "abstracts.csv", "prompt.txt", "schema.json"}


def esc(text):
    return escape(str(text).replace("'", "’"), quote=False)


# ---- windows: anything the software writes sits in a dark window, with a bar that says what it is
def glyph(paths):
    return f'<svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="square">{paths}</svg>'


GLYPHS = {
    "CHATS": glyph('<path d="M2 2.500h12v8.500H8L5 14v-3H2z"/>'.replace("500", "5")),
    "TERMINAL": glyph('<path d="M2 2.5h12v11H2zM5 6l2 2-2 2M9 10.5h2.5"/>'),
    "JSON": glyph('<path d="M6 2.5H4.500V7L3 8l1.500 1v4.500H6M10 2.5h1.500V7L13 8l-1.500 1v4.500H10"/>'.replace("500", "5")),
    "LOG": glyph('<path d="M2.500 4h.01M2.500 8h.01M2.500 12h.01M6 4h7.500M6 8h7.500M6 12h5"/>'.replace("500", "5")),
}


# Two buttons for every animation. The script picks the first one's icon, and its label for screen readers.
PLAY = ('<div class="controls"><button type="button" class="play" data-now="pause" aria-label="Pause" hidden><svg viewBox="0 0 20 20" width="20" height="20" aria-hidden="true" fill="currentColor">'
        '<path class="i-pause" d="M5 3.5h3.5v13H5zM11.500 3.5H15v13h-3.500z"/><path class="i-play" d="M5.500 3l11 7-11 7z"/>'
        '</svg></button><button type="button" class="play replay" aria-label="Replay" title="Replay" hidden><svg viewBox="0 0 20 20" width="20" height="20" aria-hidden="true"><path fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="square" d="M15.700 7.200A6.500 6.500 0 1 0 16.500 10M16.300 3v4.500h-4.500"/></svg></button></div>').replace("500", "5").replace("700", "7").replace("200", "2").replace("300", "3")


# ---- the chat: wording follows the packaged skill's cards, shortened
def command(args):
    out = ['<span class="cmd">genmaster</span>']
    for i, word in enumerate(args.split()):
        kind = "flag" if word.startswith("--") else "sub" if i < 2 else ""
        kind = "name" if word in NAMES else kind
        out.append(f'<span class="{kind}">{escape(word)}</span>' if kind else escape(word))
    return " ".join(out)


def item(act, kind, inner, extra=""):
    return f'<div class="item {kind}" data-a="{act}"{extra}>{inner}</div>'


def you(act, text):
    return item(act, "you", f'<p><span class="q">&gt;</span> <span class="said">{esc(text)}</span></p>')


def tool(act, call, output, busy=900, count=0):
    more = f' data-count="{count}"' if count else ""
    return item(act, "tool", f'<div class="call"><i class="dot"></i>{call}</div><p class="wait" aria-hidden="true"><i class="spin"></i> <span>Running</span></p><p class="got">{output}</p>', f' data-busy="{busy}"{more}')


def says(act, title, inner):
    return item(act, "agent-says", f'<i class="dot"></i><p class="topic">{title}</p>{inner}')


def bash(step, short):
    whole = command("project " + COMMANDS[step]).replace('<span class="sub">project</span>', "--workspace ./genmaster --output jsonl --no-input", 1)
    return f'<details><summary><b>Bash</b>({command(short)})</summary><p class="whole">{whole}</p></details>'


def field(name, value):
    return f'"{name}": <span class="str">{escape(json.dumps(value, ensure_ascii=False), quote=False)}</span>'


def last(step):
    return REC[step][-1]["data"]


counts = last("apply")["job_counts"]
assert counts == {"completed": 4, "pending": 8}
papers = {row[0]: dict(title=row[1], abstract=row[2], first=(row[3], row[4]), second=(row[5], row[6])) for row in REC["compare"][1:]}
assert len(papers) == 12
tally = {d: sum(p["second"][0] == d for p in papers.values()) for d in ("include", "exclude", "maybe")}
assert last("apply_rest")["job_counts"] == {"completed": 12} and last("export")["export_path"].endswith(".xlsx")
criteria = (ROOT / "demo/prompts/screen-v2.txt").read_text().rstrip().split("\n")
pilot = "".join(f"<tr><td>{esc(p['title'])}</td><td>{p['second'][0]}</td><td>{esc(p['second'][1])}</td></tr>" for p in list(papers.values())[:4])
prompt_file = "".join(f'<p class="prompt-text">{esc(line)}</p>' for line in criteria[:2])
KEY_COMMAND = command("project configure caffeine-review --section api-key").replace("</span> <span", "</span> --workspace ./genmaster <span", 1)
chat = "".join([
    you(0, "/genmaster Which papers in abstracts.csv belong in our caffeine review? Adult studies with a control group only."),
    tool(0, "<b>Skill</b>(genmaster)", "Loaded", 600),
    says(0, "Choose what to read", "<p>I see abstracts.csv, with 12 papers. May I read the first five? Anything I open here goes to my model provider.</p>"),
    you(1, "Yes, read those"),
    tool(1, '<b>Read</b>(<span class="name">abstracts.csv</span>)', "Read 5 papers", 600),
    tool(1, '<b>Write</b>(<span class="name">prompt.txt</span>, <span class="name">schema.json</span>)', "Wrote 2 files", 600),
    says(1, "Agree the recipe", "<p>I’ll send each title and abstract to the model, with this prompt:</p>"
         f'<div class="file"><b>prompt.txt</b>{prompt_file}<p class="more">… +{len(criteria) - 2} lines</p></div>'
         "<p>I’d ask for structured output, so each paper comes back with a decision and a reason.</p><p>Does that fit? And which provider and model would you like to use?</p>"),
    you(1, "That fits. Gemini, with gemini-helium"),
    tool(1, bash("project", "project create caffeine-review"), "{… " + field("project_name", "caffeine-review") + " …}", 600),
    says(1, "Add your key", "<p>Please run this in your own terminal. It asks for your API key there, so the key never appears in this chat.</p>"
         f'<div class="file">{KEY_COMMAND}</div>'),
    you(1, "Key entered"),
    tool(1, bash("recipe", "recipe create caffeine-review paper-screener"), "{… " + field("recipe_name", last("recipe")["recipe_name"]) + " …}", 600),
    tool(2, bash("preview", "run start caffeine-review --limit 4 --dry-run"), "{… " + field("plan_id", REC["plan_id"]) + " …}", 800),
    says(2, "Send 4 papers", f"<dl><dt>Papers</dt><dd>1 to 4, of 12</dd><dt>Columns sent</dt><dd>title, abstract</dd><dt>To</dt><dd>{MODEL} at Gemini</dd>"
         "<dt>Cost</dt><dd>your provider’s price; GenMaster does not estimate it</dd></dl><p>Shall I send these four, so you can see how the responses look?</p>"),
    you(3, "Yes, send them"),
    tool(3, bash("apply", COMMANDS["apply"]), '{… "job_counts": {' + field("completed", 4) + ", " + field("pending", 8) + "} …}", 2200, 4),
    says(3, "Check the responses", f'<p>Four responses, and all of them fit the schema.</p><table><thead><tr><th>Paper</th><th>decision</th><th>reason</th></tr></thead><tbody>{pilot}</tbody></table>'
         "<p>Do these look right to you, or would you change something first?</p>"),
    you(4, "They look right. Run the rest"),
    tool(4, bash("rest", "run resume caffeine-review --scope pending --dry-run"), "{… " + field("plan_id", COMMANDS["apply_rest"].split()[3]) + " …}", 700),
    says(4, "Send the other 8 papers", "<p>Same recipe, papers 5 to 12. The first four won’t be sent again. Shall I go ahead?</p>"),
    you(4, "Go ahead"),
    tool(4, bash("apply_rest", COMMANDS["apply_rest"]), '{… "job_counts": {' + field("completed", 12) + "} …}", 2600, 8),
    tool(4, bash("export", "run export caffeine-review"), "{… " + field("export_path", "….xlsx") + " …}", 600),
    says(4, "Results are ready", f"<p>All 12 papers have a response: {tally['include']} include, {tally['exclude']} exclude, {tally['maybe']} maybe. The Excel file has them beside your original data.</p>"),
])

# ---- the terminal: one recorded session, in the same five steps as the chat
def tidy(name):
    text = re.sub(r"^.*\x08", "", REC[name], flags=re.M)
    # In that session Google's address is the stand-in's.
    return re.sub(r"sent to 127\.0\.0\.1:\d+", "sent to Gemini", re.sub(r" · http://127\S+", "", text))


SETUP, SIMPLE = tidy("setup"), tidy("one_recipe")


def ask(prompt, answer, check=None, session=None):
    assert f"? {prompt} {check or answer}" in (session or SETUP), (prompt, answer)
    return f'<span class="ln ask"><span class="ok">?</span> {prompt} <span class="ans">{esc(answer)}</span></span>'


def printed(name, *starts):
    """Lines GenMaster printed in a recorded command, in the order asked for."""
    found = []
    for start in starts:
        line = next(ln for ln in tidy(name).split("\n") if re.match(rf"\s*{re.escape(start)}\b", ln)).strip()
        label, rest = re.match(r"(\S+(?: \S+)*?)\s{2,}(.+)", line).groups()
        found.append(f'<span class="ln"><span class="q">  {label:<16}</span>{escape(rest.strip(), quote=False)}</span>')
    return "".join(found)


def said(name, start, tone=""):
    """The sentence of GenMaster's that starts this way."""
    line = next(ln.strip() for ln in tidy(name).split("\n") if ln.strip().startswith(start))
    return f'<span class="ln {tone}">  {esc(line)}</span>'


def typed(args):
    return f'<span class="ln typed"><span class="q">$</span> {command(args)}</span>'


def note(text):
    return f'<span class="ln note"># {text}</span>'


def jobs(name, question, n):
    text = tidy(name)
    assert question + ": y" in text and re.search(rf"Rows +━+ {n} / {n}", text) and f"✓ {n} succeeded   ✗ 0 failed" in text
    return (f'<span class="ln asked">{question}: <span class="yes">y</span></span><span class="ln jobs-line" data-n="{n}">Rows <span class="pbar">{BAR}<i>{BAR}</i></span> <span class="n">{n}</span> / {n}</span>'
            f'<span class="ln"><span class="ok done">✓ {n} succeeded</span>   ✗ 0 failed</span>')


BAR = "━" * 24
assert "✓ Saved. Nothing has been sent." in SETUP and "add it later) ********" in " ".join(SETUP.split()) and re.search(r"Google Gemini · gemini-helium", SETUP)
assert f"run apply --id {REC['setup_plan']}" in SETUP.replace("\n", "") and "decision  exclude 3 · include 2" in REC["look"]


def read_beside(n):
    """The first n responses as run inspect --answers prints them: the response, then the row's title."""
    found = re.findall(r"^(\d{4})  (\S+) · (.+)\n +(.+)$", tidy("look"), flags=re.M)[:n]
    assert len(found) == n
    return "".join(f'<span class="ln"><span class="q">{job}</span>  <span class="ans">{answer}</span> · {esc(reason.strip())}\n      {esc(title.strip())}</span>' for job, answer, reason, title in found)


PILOT_RUN = re.search(r"run inspect abstracts (\S+) --answers", REC["pilot"])[1]
SESSION = [
    [note("Answer six questions. First, your spreadsheet"), typed("setup"), ask("1 of 6 · Your data", "abstracts.csv")],
    [note("Then your prompt, what comes back, and your key"), ask("2 of 6 · Your prompt", "Use a text file"), ask("Prompt file", "prompt.txt"), ask("3 of 6 · Which columns should the model read?", "title, abstract"),
     ask("4 of 6 · What should come back?", "Structured output"), ask("Schema file", "schema.json"),
     ask("5 of 6 · Which model?", "Google Gemini"), '<span class="ln ask"><span class="ok">?</span> Model name <span class="ans">gemini-helium</span></span>',
     '<span class="ln ask"><span class="ok">?</span> 6 of 6 · Your key for Google Gemini <span class="ans">********</span></span>', '<span class="ln ok">✓ Saved. Nothing has been sent.</span>'],
    [note("Setup shows what it would send. This command sends it"), said("setup", "5 of 12 rows would be sent"), printed("setup", "Rows", "Sends", "To"), typed(f"run apply --id {REC['setup_plan']}"), jobs("pilot", "Apply this saved plan and send its data? [y/N]", 5), typed(f"run label abstracts {PILOT_RUN} screening")],
    [note("Read the responses beside your data"), typed("run inspect abstracts screening --answers"), read_beside(4)],
    [note("Send the rest. The first five aren’t sent again"), typed("run resume abstracts screening --scope pending"), printed("finish", "Rows", "Possibly billed"), jobs("finish", "Resume 7 jobs? 0 jobs may already have cost money. [y/N]", 7),
     note("Save everything as an Excel file"), typed("run export abstracts screening"), printed("save", "Rows", "State")],
]
cli = "".join(f'<div class="part" data-a="{i}">{"".join(part)}</div>' for i, part in enumerate(SESSION))

def arrow(d):
    return f'<svg viewBox="0 0 90 60" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"><path d="{d}"/></svg>'


PDF = "08-shift-workers.pdf"
sent = [next(s for s in step["sent"] if s["paper"] == "8")["payload"] for step in REC["steps"]]
rows = [next(r for r in step["rows"] if r["id"] == "8") for step in REC["steps"]]
assert [not isinstance(s["input"], str) for s in sent[:4]] == [False, True, True, True] and ["response_format" in s for s in sent[:4]] == [False, False, True, True]
assert rows[2]["decision"] == rows[3]["decision"] == "include"
first_ask = sent[0]["system_instruction"].strip()
assert all(s["system_instruction"].strip() == first_ask for s in [*sent[:3], sent[4]])  # every step but the fourth shares one prompt
template = (HERE / "data/template.txt").read_text().rstrip()


def chips(*names):
    return " ".join(f'<span class="chip" data-from="{n}">{n}</span>' for n in names)


bad_reply = json.loads(next(e["data"]["raw_response"] for e in REC["trouble"]["events"] if e["job_id"] == "0006" and e["event"] == "response_received"))
assert list(bad_reply) == ["reason"] and "generation_config" not in sent[2] and "system_instruction" not in sent[3]
assert sent[3]["generation_config"] == {"thinking_level": "high"} and sent[3]["service_tier"] == "priority"
STEPS = [  # the tab, and what it adds to the recipe, with that part marked
    ("Ask a question", "A recipe can be as simple as <mark>a prompt and the columns to send</mark>. GenMaster sends your prompt with each paper’s title and abstract, one paper at a time. The model responds in plain text, and its responses become a new column when you export."),
    ("Attach files", "When the abstract isn’t enough, add <mark>a column of file paths</mark>, and the model reads the files too. Name that column in the recipe, and each file is sent with its row. PDFs, images and recordings all work if your model can read them, and rows without a file are fine."),
    ("Get structured output", "Plain text is easy to read but hard to sort or count. Add <mark>a schema</mark> that names the fields you want, such as a decision and a reason, and each becomes its own column when you export. A response that doesn’t fit is marked as failed, and you can send that paper again."),
    ("Take more control", "By default, GenMaster lays out each request for you. You can also <mark>write the whole prompt yourself</mark> and choose where the title and abstract go, or <mark>pass further settings to your provider</mark>, such as a higher thinking level or priority service."),
    ("Mix recipes in one run", "Some rows need more than others. Save <mark>a second recipe</mark>, then add a column that says which one each row uses. Here, paper 8 uses one that reads the full paper, and blank rows use your default. It’s still one run and one export."),
]
LEFT = arrow("M84 34C60 22 34 22 8 32M23 17L7 32l19 11")
UP = arrow("M8 52C36 52 62 40 72 10M58 22L73 8l9 18")
DOWN = arrow("M14 8C40 6 62 18 66 50M52 38l14 14 12-16")


# ---- a recipe as the files GenMaster saves: the prompt, recipe.yaml with a few notes on it, and the schema
SAVED = json.loads((HERE / "data/recipes.json").read_text())
assert [s.get("system_prompt.txt", "").strip() for s in SAVED[:3]] == [first_ask] * 3 and SAVED[3]["prompt.txt"].strip() == template
ASK, PLACES = " ".join(esc(first_ask).split()), " ".join(re.sub(r"{([a-z]+)}", r"<b>{\1}</b>", esc(template)).split())
FIRST_NOTES = {"selected_fields": "columns to send", "system_prompt_file": "your prompt, above", "model": "or any other model", "concurrency": "how to run it"}
NOTES = [{"selected_fields": "columns to send"}, {"attachment_path_fields": "a column of files"}, {"schema": "asks for your schema"}, {"prompt_file": "your own layout", "extra_body": "extra settings"}]
SENDS = {"model": "model", "schema_file": "schema", "thinking_level": "thinking", "service_tier": "setting"}  # lines whose values travel into the request


def settings(i):
    """recipe.yaml at step i, without the settings that are empty or off."""
    kept = [ln for ln in SAVED[i]["recipe.yaml"].splitlines() if "created_at" not in ln and not ln.endswith(("[]", "{}", "false"))]
    depth = lambda ln: len(ln) - len(ln.lstrip(" -"))  # noqa: E731
    kept = [ln for n, ln in enumerate(kept) if not ln.endswith(":") or (n + 1 < len(kept) and depth(kept[n + 1]) > depth(ln))]
    return [ln for ln in kept if i >= 2 or "schema" not in ln]


def yaml(i, notes, straight=False):
    now, before, out, part = settings(i), settings(i - 1) if i else [], "", ""
    widest = max(len(ln) for ln in now if ln.strip().split(":")[0] in notes)
    for ln in now:
        name, colon, value = ln.strip().partition(":")
        part = {"recipe": "name", "input": "data", "prompt": "file", "generation": "model", "concurrency": "run"}.get(name, part)
        sends = f' data-from="{SENDS[name]}"' if name in SENDS else ""
        text = f'<span class="k">{name}</span>:' + (f' <span class="v">{value.strip()}</span>' if value else "") if colon else f'- <span class="v">{name[2:]}</span>'
        text = f'<span class="{"new-text" if i and ln not in before else "same"}"{sends}>{text}</span>'
        far = (" far" if len(ln) > 17 else "") + (" own" if name == "system_prompt_file" else "")
        note = f'<span class="at{far}" style="--w:{widest if straight else len(ln)};--n:{len(ln)}"><span class="hand cue">{notes[name]}{LEFT}</span></span>' if name in notes else ""
        out += f'<span class="l" data-part="{part}" style="--i:{len(ln) - len(ln.lstrip())}">{text}{note}</span>'
    return f'<code class="yaml">{out}</code>'


def folder(i, notes=None, straight=False):
    """The recipe's folder at step i, with the prompt first."""
    name, text = ("prompt.txt", f'<span class="new-text">{PLACES}</span>') if i == 3 else ("system_prompt.txt", ASK)
    shape = "schema.json" if i != 2 else '<span class="new-text">schema.json</span>'
    schema = f'<div class="top sub"><b>{shape}</b><span>decision, reason</span></div>' if i >= 2 else ""
    return (f'<div class="folder"><div class="top" data-part="prompt"><b>{name}</b><span>recipes/paper-screener/</span></div><p class="prompt-text" data-part="prompt" data-from="prompt">{text}</p>'
            f'<div class="top sub" data-part="name"><b>recipe.yaml</b></div>{yaml(i, notes or NOTES[i], straight)}{schema}</div>')


def mixed():
    """The project's own setting, and the two recipes it chooses between."""
    kept = [ln for ln in REC["steps"][4]["project"]["project.yaml"].splitlines() if ln in ("project:", "  name: caffeine-review", "  default_recipe: paper-screener", "  recipe_field: recipe")]
    assert len(kept) == 4
    notes, out = {"default_recipe": "if blank", "recipe_field": "your column"}, ""
    for ln in kept:
        name, _, value = ln.strip().partition(":")
        text = f'<span class="k">{name}</span>:' + (f' <span class="v">{value.strip()}</span>' if value else "")
        text = f'<span class="new-text">{text}</span>' if name in notes else text
        note = f'<span class="at{" far" if len(ln) > 17 else ""}" style="--w:{len(ln)};--n:{len(ln)}"><span class="hand cue">{notes[name]}{LEFT}</span></span>' if name in notes else ""
        out += f'<span class="l" style="--i:{len(ln) - len(ln.lstrip())}">{text}{note}</span>'
    return (f'<div class="folder"><div class="top"><b>project.yaml</b><span>caffeine-review/</span></div><code class="yaml">{out}</code>'
            '<div class="top sub"><b>recipes/paper-screener/</b></div><p>Sends the title and abstract.</p>'
            '<div class="top sub"><b><span class="new-text">recipes/full-paper-screener/</span></b></div><p>Also attaches the paper, with a higher thinking level.</p></div>')


def folder_brief(name, prompt):
    return (f'<div class="folder"><div class="top"><b>{name}</b><span>recipe</span></div><p class="prompt-text">{prompt}</p>'
            '<div class="top sub"><b>recipe.yaml</b><span>the same settings</span></div></div>')


# ---- two ways to make the same recipe: agree it with an agent, or answer GenMaster's questions
assert last("recipe")["recipe_name"] == "paper-screener"
gives = lambda part, text: f'<span data-put="{part}">{text}</span>'  # noqa: E731
agree = (f'<p class="you bit"><span class="q">&gt;</span> <span class="said">/genmaster Set up a recipe to screen these papers</span></p>'
         f'<div class="reply bit"><i class="dot"></i><p class="topic">Agree the recipe</p><p>For each paper, I’ll send the {gives("data", "title and abstract")} to {gives("model", MODEL)} at Gemini, with this prompt:</p></div>'
         f'<div class="reply bit"><div class="file"><b>prompt.txt</b><p class="prompt-text" data-put="prompt">{ASK}</p></div></div>'
         f'<div class="reply bit"><p>I recommend {gives("run", "5 at a time, with up to 3 retries")}. Does that fit?</p></div>'
         f'<p class="you bit"><span class="q">&gt;</span> <span class="said">Yes, save it</span></p>'
         f'<div class="tool bit"><div class="call"><i class="dot"></i><b>Bash</b>({command("recipe create caffeine-review paper-screener")})</div><p class="got">{{… "recipe_name": {gives("name", chr(34) + "paper-screener" + chr(34))} …}}</p></div>')


def question(prompt, answer, part="", check=None):
    line_ = ask(prompt, answer, check, SIMPLE).replace('class="ln ask"', 'class="ln ask bit"')
    return line_.replace('<span class="ans">', f'<span class="ans" data-put="{part}">') if part else line_


answer_it = (typed("recipe configure caffeine-review paper-screener").replace("ln typed", "ln bit").replace('<span class="name">paper-screener', '<span class="name" data-put="name">paper-screener') + question("Prompt file", "prompt.txt", "prompt")
             + question("Choose the columns to send", "title, abstract", "data") + question("Structured output?", "No")
             + f'<span class="ln ask bit"><span class="ok">?</span> Model <span class="ans" data-put="model">{MODEL}</span></span>'
             + question("Concurrency", "5") + question("Retry count", "3", "run") + question("Save this recipe?", "Yes"))
assert re.search(r"Model +gemini-helium", SIMPLE) and re.search(r"Assets +system_prompt.txt", SIMPLE)
FOLDER_TOP = '<div class="folder">'
BLANK = ('<div class="blank" aria-hidden="true"><div class="top"><b>recipes/</b><span>caffeine-review/</span></div><p><svg viewBox="0 0 48 40" width="60" height="50" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"><path d="M3 35V5h15l5 6h22v24z"/></svg>No recipes yet</p></div>')
make = ('<div id="s-make"><div class="made"><h3>Two ways to make one</h3><div class="dark win"><div class="bar"><div class="ways-in" role="tablist" aria-label="Two ways to make a recipe">'
        f'<button type="button" role="tab" id="m-agent" aria-controls="mk-agent" aria-selected="true">{GLYPHS["CHATS"]}With your agent</button>'
        f'<button type="button" role="tab" id="m-cli" aria-controls="mk-cli" aria-selected="false" tabindex="-1">{GLYPHS["TERMINAL"]}In the terminal</button></div>'
        f'{PLAY}</div><div class="way-in show" id="mk-agent" role="tabpanel" aria-labelledby="m-agent">{agree}</div>'
        f'<div class="way-in" id="mk-cli" role="tabpanel" aria-labelledby="m-cli">{answer_it}</div></div></div>'
        f'<div class="saved"><h3>Each recipe is stored locally in your project</h3>{folder(0, FIRST_NOTES, True).replace(FOLDER_TOP, FOLDER_TOP + BLANK, 1)}</div></div>')


# The request, as JSON. Parts are left out, but what is shown is where GenMaster put it.
def line(indent, html):
    html = re.sub(r'(</span>)([\]},"]+)$', r'\1<span class="p">\2</span>', html)  # punctuation arrives with the value before it
    return f'<span class="l" style="--i:{indent}">{html or "&nbsp;"}</span>'


def key(name):
    return f'<span class="k">"{name}"</span>: '


def lands(name, html, cls="v", more=""):
    return f'<span class="{cls}" data-to="{name}"{more}>{html}</span>'


def entry(lines, note="", fresh=False, last=False):
    return f'<div class="entry-of{" fresh" if fresh else ""}{" last" if last else ""}"><code>{"".join(lines)}</code>{f"<p class=\"hand cue\">{note}{LEFT}</p>" if note and fresh else ""}</div>'


def request(i):
    payload, own = sent[i], papers["8"]
    text = payload["input"] if i == 0 else payload["input"][0]["content"][0]["text"]
    title, abstract = (lands(f, esc(own[f]), "fill", f' data-place="{{{f}}}"' if i == 3 else "") for f in ("title", "abstract"))
    assert text.strip() == (template.format(**own) if i == 3 else f"<TITLE>\n{own['title']}\n</TITLE>\n\n<ABSTRACT>\n{own['abstract']}\n</ABSTRACT>")
    assert payload["model"] == MODEL
    out = [entry([line(0, "{"), line(2, key("model") + lands("model", f'"{MODEL}"') + ",")], fresh=i == 0)]
    if i != 3:
        out.append(entry([line(2, key("system_instruction") + lands("prompt", f'"{esc(first_ask)}"', "v prompt-text") + ",")], "your prompt, the same every time", i == 0))
    start, end = (key("input") + '"', '"') if i == 0 else ('{"type": "text", ' + key("text") + '"', '"},')
    deep = 2 if i == 0 else 4
    if i != 3:
        body = [line(deep, start + "&lt;TITLE&gt;"), line(deep + 2, title), line(deep + 2, "&lt;/TITLE&gt;"), line(deep + 2, "&lt;ABSTRACT&gt;"), line(deep + 2, abstract), line(deep + 2, "&lt;/ABSTRACT&gt;" + end)]
    else:
        filled = {"title": title, "abstract": abstract}
        body = []
        for n, words in enumerate(template.split("\n")):
            bits = re.split(r"{([a-z]+)}", words)
            html = "".join(filled[b] if odd else lands("prompt", esc(b), "v prompt-text") if b else "" for b, odd in zip(bits, [False, True] * 3, strict=False))
            body.append(line(deep if n == 0 else deep + 2, (start if n == 0 else "") + html + (end if n == template.count("\n") else "")))
    if i:
        file_part = payload["input"][0]["content"][1]
        assert file_part["type"] == "document" and file_part["mime_type"] == "application/pdf" and file_part["uri"].endswith("/files/one")
        body.insert(0, line(2, key("input") + "["))
    out.append(entry(body, "paper 8, from the two columns" if i == 0 else "your prompt, with paper&nbsp;8 filled in", i in (0, 3)))
    if i:
        out.append(entry([line(4, '{"type": "document", "mime_type": "application/pdf",'), line(6, key("uri") + lands("paper", '"…/files/one"', "fill") + ("}]," if i > 1 else "}]"))], "the full paper, uploaded for you" if i == 1 else "sent because this row says full-paper-screener", i in (1, 4)))
    if i >= 2:
        props = payload["response_format"][0]["schema"]["properties"]
        assert props == {"decision": {"type": "string", "enum": ["include", "exclude", "maybe"]}, "reason": {"type": "string"}}
        out.append(entry([line(2, key("response_format") + '[{"schema": {"properties": {'), line(4, key("decision") + lands("schema", '{"type": "string", "enum": ["include", "exclude", "maybe"]}') + ","),
                          line(4, key("reason") + lands("schema", '{"type": "string"}')), line(2, "}}}]" + ("," if i >= 3 else ""))], "your schema: the only responses allowed", i == 2))
    if i == 3:
        assert payload["generation_config"] == {"thinking_level": "high"} and payload["service_tier"] == "priority"
        out.append(entry([line(2, key("generation_config") + '{"thinking_level": ' + lands("thinking", '"high"') + "},"), line(2, key("service_tier") + lands("setting", '"priority"'))], "passed on just as you wrote them", True))
    if i == 4:
        assert payload["generation_config"] == {"thinking_level": "high"} and "service_tier" not in payload
        out.append(entry([line(2, key("generation_config") + '{"thinking_level": ' + lands("thinking", '"high"') + "}")], fresh=True))
    return "".join(out) + entry([line(0, "}")], last=i == 0)


def came_back(i):
    """What the model sent back for paper 8, and the command that puts every response in a file."""
    came = next(s for s in REC["steps"][i]["sent"] if s["paper"] == "8")["answer"]
    return (f'<div class="answer"><code>{esc(came)}</code><p class="hand cue">what the model sent back{LEFT}</p></div>'
            f'<div class="export"><code><span class="q">$</span> {command("run export caffeine-review screening")}</code><p class="hand cue">puts every response in a file{LEFT}</p></div>')


def sheet(i):
    """The reader's spreadsheet, with the columns GenMaster adds at step i."""
    fields = ["decision", "reason"] if i >= 2 else ["response_text"]
    own = ["title", "abstract", "paper"] + (["recipe"] if i == 4 else [])
    pick = lambda f, text: f'<span class="new-text">{text}</span>' if f == "recipe" and text else text  # noqa: E731
    head = "<th>id</th>" + "".join(f'<th class="c-{f}">{pick(f, f)}</th>' for f in own) + "".join(f'<th class="added{"" if n else " first"}"><span>{f}</span></th>' for n, f in enumerate(fields))
    body = ""
    for r in REC["steps"][i]["rows"]:
        follow = r["id"] == "8"
        cells = "".join(f'<td class="c-{f}"' + (f' data-from="{f}"' if follow else "") + f'>{(PDF if r[f] else "") if f == "paper" else pick(f, esc(r[f]))}</td>' for f in own)
        body += f'<tr{" class=follow" if follow else ""}><td>{r["id"]}</td>{cells}' + "".join(f'<td class="added{"" if n else " first"}"><span>{esc(r[f])}</span></td>' for n, f in enumerate(fields)) + "</tr>"
    return f'<div class="lift"><div class="printed small"><table class="g{len(fields)}{" mix" if i == 4 else ""}"><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div></div>'


BACK = ["the response, added when you export", "with the full paper, it can tell", "one column for each field", "the same columns, from your own prompt", "one export, two recipes"]
assert rows[0]["response_text"].startswith("Maybe") and rows[1]["response_text"].startswith("Include")
PANEL = '"{}" tabindex="0" role="region" aria-label="{}"'  # it can scroll, so the keyboard has to reach it
walk = ('<div id="s-build" data-at="0"><div class="picking"><div class="picks">' + "".join(f'<button type="button" data-pick="{i}">{name}</button>' for i, (name, _) in enumerate(STEPS)) + "</div>"
        + '<div class="abouts">' + "".join(f'<p class="state about" data-state="{i}">{adds}</p>' for i, (_, adds) in enumerate(STEPS)) + "</div></div>"
        '<div class="sheets"><h3>Your spreadsheet</h3>'
        + "".join(f'<div class="state" data-state="{i}"><p class="hand cue">{BACK[i]}{DOWN}</p>{sheet(i)}</div>' for i in range(5)) + "</div>"
        '<div class="files">' + "".join(f'<div class="state" data-state="{i}">{(folder(i) if i < 4 else mixed()).replace(chr(34) + "folder" + chr(34), PANEL.format("folder", "Recipe files"), 1)}</div>' for i in range(5)) + "</div>"
        f'<div class="dark win" data-view="request"><div class="bar"><div class="ways-in" role="tablist" aria-label="Paper 8"><button type="button" role="tab" data-view-of="request" aria-selected="true">{GLYPHS["JSON"]}Request for paper 8</button>'
        f'<button type="button" role="tab" data-view-of="answer" aria-selected="false">Response</button></div><span class="status" aria-hidden="true"></span><span class="to">POST to the Gemini API</span>{PLAY}</div>'
        + "".join(f'<div class={PANEL.format("state request", "Request for paper 8")} data-state="{i}">{request(i)}</div><div class="state came" data-state="{i}">{came_back(i)}</div>' for i in range(5)) + '<p class="between" aria-hidden="true"><i></i><i></i><i></i>Waiting for the model</p></div></div>')

# ---- one recorded run that met four problems, then was resumed
T = REC["trouble"]
stopped, resumed, event = T["stopped"][-1]["data"]["summary"]["job_counts"], T["resumed"][-1]["data"]["summary"]["job_counts"], T["events"]
assert stopped == {"completed": 8, "failed_validation": 1, "failed_request": 1, "pending": 2} and resumed == {"completed": 12}


def of(job, name, attempt="attempt_001"):
    return [e["data"] for e in event if e["job_id"] == job and e["event"] == name and e["attempt_id"] == attempt]


busy, bad, gone = of("0004", "dispatched")[1]["retry"], of("0006", "finished")[0]["report"], of("0009", "finished")[0]["report"]
again = next(e["data"] for e in T["preview"] if "plan_id" in e.get("data", {}))
assert busy["status_code"] == 429 and again["target_job_ids"] == ["0006", "0009", "0011", "0012"] and again["possibly_billed_count"] == 2
FIRST = {4: "again", 6: "bad", 9: "gone", 11: "left", 12: "left"}
SAY = {"done": "received", "again": "sent again", "bad": "field missing", "gone": "no response", "left": "not sent", "kept": "kept"}
cells = lambda kinds: "".join(f'<li class="{k}"><button type="button" data-paper="{n}"><b>{n}</b><span>{SAY[k]}</span></button></li>' for n, k in kinds)  # noqa: E731
NOTES = [(4, 6, "the provider was busy, so it waited and tried again"), (6, 9, "“decision” is missing, so it’s kept but not used"), (9, 11, "no response, so it asks before resending"), (11, 13, "you stopped the run here")]
track = ('<div class="track" id="s-track"><div class="notes">' + "".join(f'<p class="hand cue" data-at="{a}" style="grid-column:{a}/{b}">{text}</p>' for a, b, text in NOTES)
         + "</div><h3>First pass</h3><ol>" + cells((n, FIRST.get(n, "done")) for n in range(1, 13)) + "</ol><h3>Resumed</h3><ol>"
         + cells((n, "done" if f"{n:04d}" in again["target_job_ids"] else "kept") for n in range(1, 13)) + f'</ol>{PLAY}<p class="hand n-only cue">'
         'only the unfinished four were sent' + arrow("M12 50C30 52 60 44 76 14M60 22L77 12l4 20") + '</p></div>')
assert busy["delay_seconds"] == 1

# ---- the records kept for that run: what GenMaster wrote down about each paper, and about the run itself
M = T["manifest"]
approvals = [M["approval"], next(e["data"]["approval"] for e in event if e["event"] == "approval_recorded")]
assert [a["command"] for a in approvals] == ["run.start", "run.resume"] and "frozen/paper-screener/recipe.yaml" in T["files"]
clock = lambda stamp: stamp[11:19]  # noqa: E731


def history(n):
    """One paper's record: every request, response and check, in order."""
    out, job, attempts = [], f"{n:04d}", []
    for e in (e for e in event if e["job_id"] == job):
        data, when = e["data"], clock(e["recorded_at"])
        if e["attempt_id"] not in attempts:
            attempts.append(e["attempt_id"])
            out.append(f"<li class=try>{'First try' if len(attempts) == 1 else 'Second try, after you resumed'}</li>")
        if e["event"] == "dispatched":
            again_after = data.get("retry")
            if again_after:
                out.append(("bad", when, f"Provider was busy <code>{again_after['status_code']}</code>, so it waited {again_after['delay_seconds']:g} second"))
            out.append(("", when, "Sent again" if again_after else "Sent"))
        elif e["event"] == "response_received":
            usage = data["provider_report"]["usage"]
            out.append(("", when, f"<code>{esc(data['raw_response'])}</code> <small>{usage['input_tokens']} tokens in, {usage['output_tokens']} out</small>"))
        elif e["event"] == "finished":
            report = data["report"]
            if report["ok"]:
                out.append(("ok", when, "Fits your schema, so it’s in your results"))
            elif report["stage"] == "validation":
                assert "'decision' is a required property" in report["error"]
                out.append(("bad", when, "“decision” is missing, so it’s marked as failed"))
            else:
                assert report["operational_error"]["dispatch_certainty"] == "unknown"
                out.append(("bad", when, "Connection dropped. You may have been charged, so it waits for your decision"))
    return "".join(x if isinstance(x, str) else f'<li class="{x[0]}"><time>{x[1]}</time><span>{x[2]}</span></li>' for x in out)


paper_records = "".join(f'<div class="paper-record{" on" if n == 6 else ""}" data-record="{n}"><div class="bar"><b>{GLYPHS["LOG"]}Paper {n}</b><span>{esc(papers[str(n)]["title"])}</span></div><ol>{history(n)}</ol></div>' for n in range(1, 13))
print_of = lambda value: f'<code class="print">{value[:8]} {value[8:16]}…</code>'  # noqa: E731
run_record = (f'<div class="dark win run-record"><div class="bar"><b>{GLYPHS["JSON"]}The whole run</b><span>run.json</span></div><dl>'
              f'<div><dt>Recipe</dt><dd>{M["recipe_name"]}, in its own copy: <code>frozen/{M["recipe_name"]}/</code></dd></div>'
              '<div><dt>Every event</dt><dd><code>events.jsonl</code>, with each request, response and error</dd></div>'
              f'<div><dt>Your data</dt><dd>{M["total_source_rows"]} papers {print_of(M["source_file_hash"])}</dd></div>'
              f'<div><dt>You approved</dt><dd>the first pass at {clock(approvals[0]["approved_at"])} {print_of(approvals[0]["intent_fingerprint"])}</dd></div>'
              f'<div><dt></dt><dd>the resume at {clock(approvals[1]["approved_at"])} {print_of(approvals[1]["intent_fingerprint"])}</dd></div>'
              '</dl>'
              '<p class="hand" data-in>if anything changes, so does its fingerprint' + arrow("M78 50C60 52 30 44 14 14M10 30L13 12l17 8") + "</p></div>")
record = f'<div class="dark win papers" id="s-papers" aria-live="polite">{paper_records}</div>{run_record}'

# ---- what GenMaster handles: each icon draws what happens to the requests
def icon(paths):
    """Every icon fills the same square, 4 to 28 each way on a 32-unit grid, so they line up and weigh the same."""
    return f'<svg viewBox="0 0 32 32" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="square">{paths}</svg>'


assert re.search(r"Settings +5 at a time · up to 3 retries", REC["pilot"])  # GenMaster's defaults
STAGES = [
    ("Fills in the prompt", "with each paper’s title and abstract", '<path d="M5 4h22v24H5zM10 9.5h12M10 22.5h7"/><path d="M10 14h12v4H10z" fill="currentColor"/>'),
    ("Sends requests in parallel", "up to the limit you set", '<path d="M4 7h23M4 16h23M4 25h23M25 4.5L27.5 7 25 9.5M25 13.5l2.5 2.5-2.5 2.5M25 22.5l2.5 2.5-2.5 2.5"/>'),
    ("Backs off and retries", "waiting longer each time the provider is busy", '<path d="M26.25 12A11 11 0 1 0 26.25 20M27 5v7h-7M16 10.5V16l4 2.5"/>'),
    ("Checks structured output", "against your schema, and sets bad ones aside", '<path d="M10 4H4v24h6M22 4h6v24h-6M10.5 16.5l4 4 7-8.5"/>'),
    ("Records everything", "so a stopped run can carry on", '<path d="M4 9h19v19H4zM9 4h19v19M9 16h9M9 21h5"/>'),
    ("Exports the results", "to a new file, beside your own columns", '<path d="M4 5h24v22H4zM4 12h24M12 5v22M20 5v22"/><path d="M20 12h8v15h-8z" fill="currentColor"/>'),
]
stages = "".join(f"<li>{icon(paths)}<b>{name}</b><span>{text}</span></li>" for name, text, paths in STAGES)

HELPS = [
    ("Helps prepare your spreadsheet", "Describe your data or show the raw files. Your agent tells you what is missing, and offers to help you fix it.", '<path d="M4 14h24v14H4zM4 21h24M16 14v14M16 4v5M12.5 6.5L16 10l3.5-3.5"/>'),
    ("Drafts the recipe with you", "It works back from the result you need, and shows you the prompt and settings before saving them.", '<path d="M16 5H4v23h23V16"/><path d="M24 4l4 4-11.5 11.5L11.5 20.5l1-5z"/>'),
    ("Tests before the full run", "You see a few responses beside your data, then decide.", '<path d="M4 4h5v5H4zM13.5 4h5v5h-5zM23 4h5v5h-5z" fill="currentColor"/><path d="M4 13.5h5v5H4zM13.5 13.5h5v5h-5zM23 13.5h5v5h-5zM4 23h5v5H4zM13.5 23h5v5h-5zM23 23h5v5h-5z"/>'),
    ("Notices planted instructions", "If something it reads in your data is addressed to an AI, it tells you and carries on with your task.", '<circle cx="14" cy="14" r="10"/><path d="M21.5 21.5L28 28M10 12h8M10 16.5h5"/>'),
    ("Explains failures", "It tells you what went wrong, and whether sending an item again could be charged twice.", '<path d="M4 4h24v18H17l-6 6v-6H4zM16 9v4.5M16 17.5v.01"/>'),
    ("Writes down what you agreed", "Your decisions go in GENMASTER.md, so another session can carry on.", '<path d="M5 4h22v24H5zM10 4v24M14.5 16l3 3.5 5-7"/>'),
]
helps = "".join(f"<div>{icon(paths)}<dt>{name}</dt><dd>{text}</dd></div>" for name, text, paths in HELPS)

first = (ROOT / "demo/prompts/screen-v1.txt").read_text().rstrip().split("\n")
assert criteria[:2] == first
prompts = folder_brief("paper-screener", " ".join(esc(x) for x in first)) + folder_brief("stricter-screener", " ".join(esc(x) for x in first) + " <mark>" + " ".join(esc(x) for x in criteria[2:]) + "</mark>").replace('"folder"', '"folder later"', 1)
assert REC["compare"][0][3::2] == ["paper-screener:decision", "stricter-screener:decision"]

changed = [k for k, p in papers.items() if p["first"][0] != p["second"][0]]
assert len(changed) == 7 and "2" in changed
compare = ('<div class="lift"><div class="printed"><div class="scroll"><table class="versus"><thead><tr><th>title</th><th>paper-screener</th><th><span class="second">stricter-screener</span></th><th><span class="second">reason</span></th></tr></thead><tbody>' + "".join(
    f'<tr{" class=diff" if k in changed else ""} ><td>{esc(p["title"])}{"<span class=hand>abstract only, so still a maybe</span>" if k == "8" else ""}</td><td><span class="d {p["first"][0]}">{p["first"][0]}</span></td><td><span class="d {p["second"][0]}">{p["second"][0]}</span></td><td><span class="why">{esc(p["second"][1])}</span></td></tr>'
    for k, p in papers.items()) + "</tbody></table></div></div></div>")


def edge():
    """A sheet's outline: nearly straight, as paper is when it has been cut by hand."""
    rough, wobble = random.Random(4), lambda: rough.uniform(0, 1.6)
    across, down = [i * 2.5 + rough.uniform(-0.8, 0.8) for i in range(1, 40)], [i * 7 + rough.uniform(-2, 2) for i in range(1, 14)]
    points = [f"{p:.1f}% {wobble():.1f}px" for p in across] + [f"calc(100% - {wobble():.1f}px) {p:.1f}%" for p in down]
    points += [f"{p:.1f}% calc(100% - {wobble():.1f}px)" for p in reversed(across)] + [f"{wobble():.1f}px {p:.1f}%" for p in reversed(down)]
    corners = ["1px 2px", "calc(100% - 2px) 1px", "calc(100% - 1px) calc(100% - 2px)", "2px calc(100% - 1px)"]
    a, b, c = len(across), len(across) + len(down), 2 * len(across) + len(down)
    return ", ".join([corners[0], *points[:a], corners[1], *points[a:b], corners[2], *points[b:c], corners[3], *points[c:]])


def b64(path):
    return base64.b64encode(path.read_bytes()).decode()


FONTS = [
    ("Archivo", "100 900", "font-stretch:62% 125%;", "archivo-latin.woff2"),
    ("STIX Two Text", "400 700", "", "stix-two-text-latin.woff2"),
    ("STIX Two Text", "400", "font-style:italic;", "stix-two-text-italic-latin.woff2"),
    ("JetBrains Mono", "100 800", "", "jetbrains-mono-latin.woff2"),
    ("Pen", "400", "", "nanum-pen-script-latin.woff2"),
]
fonts = "".join(
    f"@font-face{{font-family:'{family}';font-weight:{weights};{extra}font-display:swap;src:url(fonts/{file}) format('woff2')}}\n"
    for family, weights, extra, file in FONTS)
page = (HERE / "page.html").read_text()
for name, value in {
    "WORDMARK": re.sub(r'\s(width|height)="[^"]*"', "", (HERE / "wordmark-dark.svg").read_text(), count=2).strip(),
    **GLYPHS, "PLAY": PLAY, "UP": UP, "CHAT": chat, "CLI": cli, "MAKE": make, "STAGES": stages, "HELPS": helps, "WALK": walk, "COMPARE": compare, "PROMPTS": prompts, "TRACK": track, "RECORD": record,
    "CSS": (HERE / "style.css").read_text().replace("{{EDGE}}", edge()).replace("{{CREASES}}", b64(HERE / "paper.webp")), "JS": (HERE / "page.js").read_text(), "FONTS": fonts,
}.items():
    page = page.replace("{{" + name + "}}", value)
assert "{{" not in page, "a placeholder was not filled"
shutil.copytree(HERE / "static", OUT, dirs_exist_ok=True)
shutil.copytree(HERE / "fonts", OUT / "fonts", dirs_exist_ok=True)
(OUT / "index.html").write_text(page)
print(OUT / "index.html", len(page) // 1024, "KB")
