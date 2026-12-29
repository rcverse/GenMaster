"""Build the GenMaster website (English and Simplified Chinese) into site/public.

Usage: python3 site/build.py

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
SAVED = json.loads((HERE / "data/recipes.json").read_text())
COMMANDS = REC["commands"]
MODEL = "gemini-helium"
NAMES = {"caffeine-review", "abstracts", "paper-screener", "screening", "abstracts.csv", "prompt.txt", "schema.json"}
PDF = "08-shift-workers.pdf"
BAR = "━" * 24

EN_LOCALE = {
    "meta": {
        "lang": "en-GB",
        "title": "GenMaster: batch LLM jobs without writing another script",
        "description": "Save your prompt, model and structured output as a recipe. GenMaster runs it on every item in your spreadsheet or folder of files.",
        "canonical": "https://rcverse.github.io/GenMaster/",
        "og_title": "Batch LLM jobs without writing another script",
        "og_description": "Save your prompt, model and structured output as a recipe. GenMaster runs it on every item in your spreadsheet or folder of files.",
        "og_image_alt": "GenMaster: batch LLM jobs without writing another script",
    },
    "nav": {
        "skip": "Skip to how it works",
        "nav_aria": "On this page",
        "agent_full": "With your agent",
        "agent_short": "Agent",
        "recipe": "Recipes",
        "build": "Customise",
        "compare_full": "Compare prompts",
        "compare_short": "Compare",
        "record_full": "Errors and records",
        "record_short": "Records",
        "docs": "Docs",
        "github": "GitHub",
        "lang_switch": "简体中文",
        "lang_switch_aria": "切换到简体中文",
        "hop_prev": "Previous view",
        "hop_next": "Next view",
    },
    "controls": {
        "pause": "Pause",
        "play": "Play",
        "replay": "Replay",
    },
    "hero": {
        "h1_lines": ["Batch LLM jobs", "without writing", "another script."],
        "stand_html": 'Screen papers, code survey answers or sort support tickets. <b class="g">GenMaster</b> is a Python CLI that runs the same LLM task on every row of a spreadsheet or every file in a folder, controlled by one reusable <mark>recipe</mark>. <mark>Preview and test a few rows before you pay</mark>, enforce <mark>structured output</mark>, and get every row back with its answer or the reason it has none.',
        "start_heading": "Get started with GenMaster",
        "way_agent_heading": "With your coding agent",
        "way_agent_desc": "Paste this as a prompt to your coding agent, and let it set up GenMaster for you.",
        "way_agent_prompt": "Read https://github.com/<wbr>rcverse/<wbr>GenMaster/<wbr>blob/<wbr>main/<wbr>docs/<wbr>for-agents.md\nand help me install and set up GenMaster.",
        "way_agent_copy_aria": "Copy the message for your coding agent",
        "way_cli_heading": "In the terminal",
        "way_cli_desc": "Prefer to type it yourself? Guided setup configures your data, prompt and model, previews what will be sent, and lets you test a few rows first.",
        "way_cli_copy_aria": "Copy the install and setup commands",
        "copy": "Copy",
        "tabs_aria": "Two ways to use GenMaster",
        "tab_agent": "With your agent",
        "tab_cli": "In the terminal",
        "agent_bar": "Your coding agent",
        "agent_log_aria": "Conversation with a coding agent",
        "cli_bar": "Terminal",
        "cli_log_aria": "Terminal session",
        "demo_end": "End of the demo",
        "send_btn": "Send",
        "send_hint": "send it to see how it works",
        "acts_aria": "Steps in the demo",
        "agent_acts": [
            "Let it read your data",
            "Discuss and confirm your recipe",
            "Try a few papers first",
            "Check those responses",
            "Run the rest and export",
        ],
        "cli_acts": [
            "Choose your spreadsheet",
            "Set up your recipe",
            "Try a few papers first",
            "Check those responses",
            "Run the rest and export",
        ],
        "demo_note": "Running example on this page: screening 12 papers for a review of caffeine and cognition (made-up data, real GenMaster commands and output).",
    },
    "chat": {
        "running": "Running",
        "more_lines": "… +{n} lines",
        "act0_user": "/genmaster Which papers in abstracts.csv belong in our caffeine review? Adult studies with a control group only.",
        "act0_skill_got": "Loaded",
        "act0_topic": "Choose what to read",
        "act0_body": "I see abstracts.csv, with 12 papers. May I read the first five? Anything I open here goes to my model provider.",
        "act1_user_read": "Yes, read those",
        "act1_read_got": "Read 5 papers",
        "act1_write_got": "Wrote 2 files",
        "act1_topic_recipe": "Agree the recipe",
        "act1_recipe_intro": "I’ll send each title and abstract to the model, with this prompt:",
        "act1_recipe_outro_1": "I’d ask for structured output, so each paper comes back with a decision and a reason.",
        "act1_recipe_outro_2": "Does that fit? And which provider and model would you like to use?",
        "act1_user_model": "That fits. Gemini, with gemini-helium",
        "act1_topic_key": "Add your key",
        "act1_key_body": "Please run this in your own terminal. It asks for your API key there, so the key never appears in this chat.",
        "act1_user_key_done": "Key entered",
        "act2_topic": "Send 4 papers",
        "act2_dl": {
            "papers_dt": "Papers",
            "papers_dd": "1 to 4, of 12",
            "columns_dt": "Columns sent",
            "columns_dd": "title, abstract",
            "to_dt": "To",
            "to_dd": "{model} at Gemini",
            "cost_dt": "Cost",
            "cost_dd": "your provider’s price; GenMaster does not estimate it",
        },
        "act2_ask": "Shall I send these four, so you can see how the responses look?",
        "act3_user": "Yes, send them",
        "act3_topic": "Check the responses",
        "act3_intro": "Four responses, and all of them fit the schema.",
        "act3_table_paper": "Paper",
        "act3_ask": "Do these look right to you, or would you change something first?",
        "act4_user_rest": "They look right. Run the rest",
        "act4_topic_rest": "Send the other 8 papers",
        "act4_rest_body": "Same recipe, papers 5 to 12. The first four won’t be sent again. Shall I go ahead?",
        "act4_user_go": "Go ahead",
        "act4_topic_done": "Results are ready",
        "act4_done_body": "All 12 papers have a response: {include} include, {exclude} exclude, {maybe} maybe. The Excel file has them beside your original data.",
    },
    "cli_notes": {
        "step0": "Answer six questions. First, your spreadsheet",
        "step1": "Then your prompt, what comes back, and your key",
        "step2": "Setup shows what it would send. This command sends it",
        "step3": "Read the responses beside your data",
        "step4_resume": "Send the rest. The first five aren’t sent again",
        "step4_export": "Save everything as an Excel file",
    },
    "agent_section": {
        "heading": "Designed for your coding agent",
        "intro_html": "The skill that comes with GenMaster teaches your agent how to run a job properly, and to <mark>ask before it sends anything</mark>.",
        "why_heading": "Why not just ask your agent?",
        "why_intro_html": "For ten rows, ask it. For hundreds, it has to read them all in one long chat, or write you another script. With GenMaster every row gets the <mark>same prompt in a request of its own</mark>, you see what will be sent before you pay, and no row goes missing. Stop halfway, and finished rows aren’t sent again.",
        "helps": [
            {"title": "Helps prepare your spreadsheet", "desc": "Describe your data or show the raw files. Your agent tells you what is missing, and offers to help you fix it."},
            {"title": "Drafts the recipe with you", "desc": "It works back from the result you need, and shows you the prompt and settings before saving them."},
            {"title": "Tests before the full run", "desc": "You see a few responses beside your data, then decide."},
            {"title": "Notices planted instructions", "desc": "If something it reads in your data is addressed to an AI, it tells you and carries on with your task."},
            {"title": "Explains failures", "desc": "It tells you what went wrong, and whether sending an item again could be charged twice."},
            {"title": "Writes down what you agreed", "desc": "Your decisions go in GENMASTER.md, so another session can carry on."},
        ],
    },
    "recipe_section": {
        "heading_html": "Set up a recipe. <br>Skip the script.",
        "intro_html": "In GenMaster, every task starts with a recipe. It’s your <mark>saved setup</mark>: the prompt, the data to send, the model, and how to run it. It lives in your project as plain files you can read.",
        "make_heading": "Two ways to make one",
        "make_tabs_aria": "Two ways to make a recipe",
        "make_tab_agent": "With your agent",
        "make_tab_cli": "In the terminal",
        "make_saved_heading": "Each recipe is stored locally in your project",
        "blank_empty": "No recipes yet",
        "agree": {
            "user_1": "/genmaster Set up a recipe to screen these papers",
            "topic": "Agree the recipe",
            "p1_before_data": "For each paper, I’ll send the ",
            "data_text": "title and abstract",
            "p1_between": " to ",
            "p1_after_model": " at Gemini, with this prompt:",
            "p2_before_run": "I recommend ",
            "run_text": "5 at a time, with up to 3 retries",
            "p2_after_run": ". Does that fit?",
            "user_2": "Yes, save it",
        },
        "first_notes": {
            "selected_fields": "columns to send",
            "system_prompt_file": "your prompt, above",
            "model": "or any other model",
            "concurrency": "concurrency & retries (customisable)",
        },
        "rest_heading": "GenMaster does the rest, so you don’t script it again",
        "stages": [
            {"title": "Fills in the prompt", "desc": "with the chosen columns from each row"},
            {"title": "Sends requests in parallel", "desc": "up to the limit you set"},
            {"title": "Backs off and retries", "desc": "waiting longer when the provider is busy, up to your retry limit"},
            {"title": "Checks structured output", "desc": "against your schema, and sets bad ones aside"},
            {"title": "Records everything", "desc": "so a stopped run can carry on"},
            {"title": "Exports the results", "desc": "to a new file, beside your own columns"},
        ],
    },
    "build_section": {
        "heading": "Add to your recipe as you need",
        "intro": "Start with a small recipe, and add to it when the task needs more. Here, you’re deciding which papers belong in a review of caffeine and thinking.",
        "steps": [
            {"tab": "Ask a question", "desc_html": "At minimum, a recipe needs <mark>your prompt, the columns to send, and a model/API</mark> — concurrency and retry count can stay on their defaults. GenMaster sends each row on its own, and the model’s plain-text responses become a new column when you export."},
            {"tab": "Attach files", "desc_html": "When spreadsheet text isn’t enough (like an abstract alone), add <mark>a column of file paths</mark>, and the model reads the files too. Name that column in the recipe, and each file is sent with its row. PDFs, images and recordings all work if your model can read them, and rows without a file are fine."},
            {"tab": "Get structured output", "desc_html": "Plain text is easy to read but hard to sort or count. Add <mark>a schema</mark> (standard JSON Schema) naming the fields you want, such as a decision and a reason, and each becomes its own column when you export. Responses that fail schema validation are marked as failed so you can send those rows again. Supported JSON Schema features vary by provider — check your provider’s docs."},
            {"tab": "Take more control", "desc_html": "By default, GenMaster lays out each request for you. You can also <mark>write the whole prompt yourself</mark> and choose where the title and abstract go, or <mark>pass further settings to your provider</mark>, such as a higher thinking level or priority service."},
            {"tab": "Mix recipes in one run", "desc_html": "Some rows need more than others. Save <mark>a second recipe</mark>, then add a column that says which one each row uses. Here, paper 8 uses one that reads the full paper, and blank rows use your default. It’s still one run and one export."},
        ],
        "sheets_heading": "Your spreadsheet",
        "folder_aria": "Recipe files",
        "request_tab_aria": "Paper 8",
        "request_tab_req": "Request for paper 8",
        "request_tab_ans": "Response",
        "request_aria": "Request for paper 8",
        "request_to": "POST to the Gemini API",
        "waiting_model": "Waiting for the model",
        "yaml_notes": [
            {"selected_fields": "columns to send"},
            {"attachment_path_fields": "a column of files"},
            {"schema": "asks for your schema"},
            {"prompt_file": "your own layout", "extra_body": "extra settings"},
        ],
        "mixed_notes": {"default_recipe": "if blank", "recipe_field": "your column"},
        "mixed_desc_default": "Sends the title and abstract.",
        "mixed_desc_full": "Also attaches the paper, with a higher thinking level.",
        "request_notes": {
            "prompt_same": "your prompt, the same every time",
            "paper8_cols": "paper 8, from the two columns",
            "prompt_filled": "your prompt, with paper&nbsp;8 filled in",
            "full_paper_uploaded": "the full paper, uploaded for you",
            "full_paper_mixed": "sent because this row says full-paper-screener",
            "schema_allowed": "your schema: the only responses allowed",
            "extra_passed": "passed on just as you wrote them",
        },
        "came_back_notes": {
            "answer_note": "what the model sent back",
            "export_note": "puts every response in a file",
        },
        "back_notes": [
            "the response, added when you export",
            "with the PDF attached, paper 8 turns into Include",
            "one column for each field",
            "the same columns, from your own prompt",
            "one export, two recipes",
        ],
    },
    "compare_section": {
        "heading": "Compare prompts on the same data",
        "intro_html": "Your first prompt is rarely the one you keep. Save each version as a recipe, run them on the same papers, and <mark>see which responses change</mark> before you run everything.",
        "recipe_badge": "recipe",
        "same_settings": "the same settings",
        "paper8_note": "abstract only — still uncertain",
        "figcaption": "With stricter criteria in the second prompt, seven of the twelve decisions change (in bold).",
    },
    "record_section": {
        "heading": "Errors handled, every attempt recorded",
        "intro": "Busy provider, schema mismatch, dropped connection, or stopping halfway — none of it breaks the run. GenMaster records why each row failed, retries safe errors for you, and resumes the rest without paying twice.",
        "track_first_pass": "First pass",
        "track_resumed": "Resumed",
        "track_only_four": "only the unfinished four were sent",
        "say_status": {
            "done": "received",
            "again": "sent again",
            "bad": "schema mismatch",
            "gone": "no response",
            "left": "not sent",
            "kept": "kept",
        },
        "track_notes": {
            "at4": "the provider was busy, so it waited and tried again",
            "at6": "schema mismatch — kept, not used",
            "at9": "dropped — may be billed, asks before resending",
            "at11": "you stopped the run here",
        },
        "choose_paper": "Choose any paper above to see its record.",
        "paper_bar_prefix": "Paper {n}",
        "history": {
            "first_try": "First try",
            "second_try": "Second try, after you resumed",
            "busy_wait": "Provider was busy <code>{code}</code>, so it waited {seconds} second",
            "sent_again": "Sent again",
            "sent": "Sent",
            "tokens": "{input} tokens in, {output} out",
            "ok_schema": "Fits your schema, so it’s in your results",
            "bad_validation": "Schema mismatch: required field “decision” is missing — marked as failed",
            "bad_dropped": "Connection dropped. You may have been charged, so it waits for your decision",
        },
        "run_record": {
            "bar_title": "The whole run",
            "recipe_dt": "Recipe",
            "recipe_dd": "{name}, in its own copy: <code>frozen/{name}/</code>",
            "events_dt": "Every event",
            "events_dd": "<code>events.jsonl</code>, with each request, response and error",
            "data_dt": "Your data",
            "data_dd": "{n} papers {fingerprint}",
            "approved_dt": "You approved",
            "approved_first": "the first pass at {time} {fingerprint}",
            "approved_resume": "the resume at {time} {fingerprint}",
            "fingerprint_cue": "if anything changes, so does its fingerprint",
        },
        "points": [
            {"dt": "Errors are handled for you", "dd_html": "When your provider is busy, GenMaster <mark>waits and retries up to your configured retry count</mark>, doubling the wait each time. After a timeout or a dropped connection, it doesn’t send again until you approve."},
            {"dt": "Every run has its own record", "dd_html": "It keeps the prompt, model and settings, with <mark>fingerprints of your data file and of what you approved</mark>. Change the recipe tomorrow, and this record stays as it was."},
            {"dt": "Nothing is lost, even when it fails", "dd_html": "Failed responses and errors are kept too. Resume a run, and <mark>only the unfinished rows</mark> are sent."},
        ],
    },
    "key_section": {
        "heading": "Works with major APIs and local models",
        "intro_html": "GenMaster works with the <mark>Gemini API</mark>, <mark>any service compatible with OpenAI’s Responses or Chat Completions API</mark>, and <mark>local models</mark> such as Ollama. There is no GenMaster account: requests go straight from your computer to your model service, billed directly under your own provider key.",
        "more_link": "What depends on your provider and model",
        "more_href": "docs/how-to/provider/#settings-and-your-provider",
    },
    "close_section": {
        "heading_html": "Try GenMaster <br>now",
        "sub": "Install with uv, or hand it straight to your coding agent.",
        "cli_desc": "Guided setup walks you through the configuration and previews what will be sent. It sends nothing itself.",
        "no_uv_html": 'No uv? Use <code>pipx install genmaster</code>, or <a href="https://docs.astral.sh/uv/getting-started/installation/">install uv</a> first.',
        "limit_note": "The model sees one item at a time, so GenMaster can’t compare your items, spot duplicates or sum up themes across them.",
        "reqs_note": "You need Python 3.12 or later, on macOS, Linux, or Windows with WSL, and an API key from Gemini or an OpenAI-compatible provider, or a model on your own computer. GenMaster is open source, under the MIT licence.",
    },
    "footer": {
        "back_to_top_aria": "GenMaster, back to the top",
        "made_with_html": 'Made with love… and tokens 💸 by <a href="https://github.com/rcverse">rcverse</a>',
        "read_heading": "Read",
        "read_docs": "Documentation",
        "read_agents": "For coding agents",
        "read_releases": "What’s new",
        "project_heading": "Project",
        "project_source": "Source on GitHub",
        "project_pypi": "Package on PyPI",
        "project_issues": "Report a problem",
        "project_license": "MIT licence",
        "made_up": "The papers, responses and model name are made up for this page. Commands and output come from GenMaster itself, run against a stand-in for the provider, and are shortened.",
    },
    "js": {
        "pause": "Pause",
        "play": "Play",
        "running_progress": "Running, {done} of {total} papers done",
        "shuttle_prompt": "your prompt",
        "shuttle_schema": "schema.json",
        "sending": "Sending…",
        "copy": "Copy",
        "copied": "Copied",
        "selected": "Selected",
    },
}


def esc(text):
    return escape(str(text).replace("'", "’"), quote=False)


def glyph(paths):
    return f'<svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="square">{paths}</svg>'


GLYPHS = {
    "CHATS": glyph('<path d="M2 2.500h12v8.500H8L5 14v-3H2z"/>'.replace("500", "5")),
    "TERMINAL": glyph('<path d="M2 2.5h12v11H2zM5 6l2 2-2 2M9 10.5h2.5"/>'),
    "JSON": glyph('<path d="M6 2.5H4.500V7L3 8l1.500 1v4.500H6M10 2.5h1.500V7L13 8l-1.500 1v4.500H10"/>'.replace("500", "5")),
    "LOG": glyph('<path d="M2.500 4h.01M2.500 8h.01M2.500 12h.01M6 4h7.500M6 8h7.500M6 12h5"/>'.replace("500", "5")),
}


def arrow(d):
    return f'<svg viewBox="0 0 90 60" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"><path d="{d}"/></svg>'


LEFT = arrow("M84 34C60 22 34 22 8 32M23 17L7 32l19 11")
UP = arrow("M8 52C36 52 62 40 72 10M58 22L73 8l9 18")
DOWN = arrow("M14 8C40 6 62 18 66 50M52 38l14 14 12-16")


def icon(paths):
    """Every icon fills the same square, 4 to 28 each way on a 32-unit grid, so they line up and weigh the same."""
    return f'<svg viewBox="0 0 32 32" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="square">{paths}</svg>'


STAGE_ICONS = [
    '<path d="M5 4h22v24H5zM10 9.5h12M10 22.5h7"/><path d="M10 14h12v4H10z" fill="currentColor"/>',
    '<path d="M4 7h23M4 16h23M4 25h23M25 4.5L27.5 7 25 9.5M25 13.5l2.5 2.5-2.5 2.5M25 22.5l2.5 2.5-2.5 2.5"/>',
    '<path d="M26.25 12A11 11 0 1 0 26.25 20M27 5v7h-7M16 10.5V16l4 2.5"/>',
    '<path d="M10 4H4v24h6M22 4h6v24h-6M10.5 16.5l4 4 7-8.5"/>',
    '<path d="M4 9h19v19H4zM9 4h19v19M9 16h9M9 21h5"/>',
    '<path d="M4 5h24v22H4zM4 12h24M12 5v22M20 5v22"/><path d="M20 12h8v15h-8z" fill="currentColor"/>',
]

HELP_ICONS = [
    '<path d="M4 14h24v14H4zM4 21h24M16 14v14M16 4v5M12.5 6.5L16 10l3.5-3.5"/>',
    '<path d="M16 5H4v23h23V16"/><path d="M24 4l4 4-11.5 11.5L11.5 20.5l1-5z"/>',
    '<path d="M4 4h5v5H4zM13.5 4h5v5h-5zM23 4h5v5h-5z" fill="currentColor"/><path d="M4 13.5h5v5H4zM13.5 13.5h5v5h-5zM23 13.5h5v5h-5zM4 23h5v5H4zM13.5 23h5v5h-5zM23 23h5v5h-5z"/>',
    '<circle cx="14" cy="14" r="10"/><path d="M21.5 21.5L28 28M10 12h8M10 16.5h5"/>',
    '<path d="M4 4h24v18H17l-6 6v-6H4zM16 9v4.5M16 17.5v.01"/>',
    '<path d="M5 4h22v24H5zM10 4v24M14.5 16l3 3.5 5-7"/>',
]

FONTS = [
    ("Archivo", "100 900", "font-stretch:62% 125%;", "archivo-latin.woff2"),
    ("STIX Two Text", "400 700", "", "stix-two-text-latin.woff2"),
    ("STIX Two Text", "400", "font-style:italic;", "stix-two-text-italic-latin.woff2"),
    ("JetBrains Mono", "100 800", "", "jetbrains-mono-latin.woff2"),
    ("Pen", "400", "", "nanum-pen-script-latin.woff2"),
]

# ---- Verify recorded data up front so the build stops on any mismatch
def last(step):
    return REC[step][-1]["data"]


def tidy(name):
    text = re.sub(r"^.*\x08", "", REC[name], flags=re.M)
    # In that session Google's address is the stand-in's.
    return re.sub(r"sent to 127\.0\.0\.1:\d+", "sent to Gemini", re.sub(r" · http://127\S+", "", text))


counts = last("apply")["job_counts"]
assert counts == {"completed": 4, "pending": 8}
papers = {row[0]: dict(title=row[1], abstract=row[2], first=(row[3], row[4]), second=(row[5], row[6])) for row in REC["compare"][1:]}
assert len(papers) == 12
tally = {d: sum(p["second"][0] == d for p in papers.values()) for d in ("include", "exclude", "maybe")}
assert last("apply_rest")["job_counts"] == {"completed": 12} and last("export")["export_path"].endswith(".xlsx")
criteria = (ROOT / "demo/prompts/screen-v2.txt").read_text().rstrip().split("\n")
first_criteria = (ROOT / "demo/prompts/screen-v1.txt").read_text().rstrip().split("\n")
assert criteria[:2] == first_criteria
assert REC["compare"][0][3::2] == ["paper-screener:decision", "stricter-screener:decision"]
changed = [k for k, p in papers.items() if p["first"][0] != p["second"][0]]
assert len(changed) == 7 and "2" in changed

SETUP, SIMPLE = tidy("setup"), tidy("one_recipe")
assert "✓ Saved. Nothing has been sent." in SETUP and "✓ Key         to be stored in this project as GEMINI_API_KEY" in SETUP and re.search(r"✓ Model +gemini-helium", SETUP)
assert f"run apply --id {REC['setup_plan']}" in SETUP.replace("\n", "") and re.search(r"decision +exclude 3 · include 2", REC["look"])
assert re.search(r"Model +gemini-helium", SIMPLE) and re.search(r"Assets +system_prompt.txt", SIMPLE)
assert re.search(r"Settings +5 at a time · up to 3 retries", REC["pilot"])
assert last("recipe")["recipe_name"] == "paper-screener"

sent = [next(s for s in step["sent"] if s["paper"] == "8")["payload"] for step in REC["steps"]]
rows = [next(r for r in step["rows"] if r["id"] == "8") for step in REC["steps"]]
assert [not isinstance(s["input"], str) for s in sent[:4]] == [False, True, True, True] and ["response_format" in s for s in sent[:4]] == [False, False, True, True]
assert rows[2]["decision"] == rows[3]["decision"] == "include"
first_ask = sent[0]["system_instruction"].strip()
assert all(s["system_instruction"].strip() == first_ask for s in [*sent[:3], sent[4]])
template = (HERE / "data/template.txt").read_text().rstrip()
assert [s.get("system_prompt.txt", "").strip() for s in SAVED[:3]] == [first_ask] * 3 and SAVED[3]["prompt.txt"].strip() == template
assert rows[0]["response_text"].startswith("Maybe") and rows[1]["response_text"].startswith("Include")

T = REC["trouble"]
stopped, resumed, event = T["stopped"][-1]["data"]["summary"]["job_counts"], T["resumed"][-1]["data"]["summary"]["job_counts"], T["events"]
assert stopped == {"completed": 8, "failed_validation": 1, "failed_request": 1, "pending": 2} and resumed == {"completed": 12}
bad_reply = json.loads(next(e["data"]["raw_response"] for e in event if e["job_id"] == "0006" and e["event"] == "response_received"))
assert list(bad_reply) == ["reason"] and "generation_config" not in sent[2] and "system_instruction" not in sent[3]
assert sent[3]["generation_config"] == {"thinking_level": "high"} and sent[3]["service_tier"] == "priority"


def of(job, name, attempt="attempt_001"):
    return [e["data"] for e in event if e["job_id"] == job and e["event"] == name and e["attempt_id"] == attempt]


busy, bad, gone = of("0004", "dispatched")[1]["retry"], of("0006", "finished")[0]["report"], of("0009", "finished")[0]["report"]
again = next(e["data"] for e in T["preview"] if "plan_id" in e.get("data", {}))
assert busy["status_code"] == 429 and again["target_job_ids"] == ["0006", "0009", "0011", "0012"] and again["possibly_billed_count"] == 2
assert busy["delay_seconds"] == 1

M = T["manifest"]
approvals = [M["approval"], next(e["data"]["approval"] for e in event if e["event"] == "approval_recorded")]
assert [a["command"] for a in approvals] == ["run.start", "run.resume"] and "frozen/paper-screener/recipe.yaml" in T["files"]

ASK = " ".join(esc(first_ask).split())
PLACES = " ".join(re.sub(r"{([a-z]+)}", r"<b>{\1}</b>", esc(template)).split())
SENDS = {"model": "model", "schema_file": "schema", "thinking_level": "thinking", "service_tier": "setting"}
FOLDER_TOP = '<div class="folder">'
PANEL = '"{}" tabindex="0" role="region" aria-label="{}"'
FIRST_STATUS = {4: "again", 6: "bad", 9: "gone", 11: "left", 12: "left"}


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


def says(act, title, inner):
    return item(act, "agent-says", f'<i class="dot"></i><p class="topic">{title}</p>{inner}')


def bash(step, short):
    whole = command("project " + COMMANDS[step]).replace('<span class="sub">project</span>', "--workspace ./genmaster --output jsonl --no-input", 1)
    return f'<details><summary><b>Bash</b>({command(short)})</summary><p class="whole">{whole}</p></details>'


def field(name, value):
    return f'"{name}": <span class="str">{escape(json.dumps(value, ensure_ascii=False), quote=False)}</span>'


def ask(prompt, answer, check=None, session=None):
    """An answered question, as it stays on the screen: a fact with a mark."""
    assert re.search(rf"✓ {re.escape(prompt)} +{re.escape(check or answer)}", session or SETUP), (prompt, answer)
    return f'<span class="ln ask"><span class="ok">✓</span> {prompt:<{17 if session else 10}} <span class="ans">{esc(answer)}</span></span>'


def printed(name, *starts):
    """Lines GenMaster printed in a recorded command, in the order asked for."""
    found = []
    for start in starts:
        line = next(ln for ln in tidy(name).split("\n") if re.match(rf"\s*{re.escape(start)}\s{{2}}", ln)).strip()
        label, rest = re.match(r"(\S+(?: \S+)*?)\s{2,}(.+)", line).groups()
        found.append(f'<span class="ln"><span class="q">  {label:<16}</span>{escape(rest.strip(), quote=False)}</span>')
    return "".join(found)


def said(name, start, tone=""):
    """The sentence of GenMaster's that starts this way."""
    line = next(ln.strip() for ln in tidy(name).split("\n") if ln.strip().startswith(start))
    return f'<span class="ln {tone}">  {esc(line)}</span>'


def read_beside(n):
    """The first n responses as run inspect --answers prints them: the response, then the row's title."""
    found = re.findall(r"^ +(\d{4})  (\S+) · (.+)\n +(.+)$", tidy("look"), flags=re.M)[:n]
    assert len(found) == n
    return "".join(f'<span class="ln"><span class="q">{job}</span>  <span class="ans">{answer}</span> · {esc(reason.strip())}\n      {esc(title.strip())}</span>' for job, answer, reason, title in found)


PILOT_RUN = re.search(r"run inspect abstracts (\S+) --answers", REC["pilot"])[1]


def typed(args):
    return f'<span class="ln typed"><span class="q">$</span> {command(args)}</span>'


def note(text):
    return f'<span class="ln note"># {text}</span>'


def jobs(name, question, n):
    text = tidy(name)
    assert question + " y" in text and re.search(rf"Rows +━+ {n} / {n}", text) and f"✓ {n} succeeded   ✗ 0 failed" in text
    return (f'<span class="ln asked">{question} <span class="yes">y</span></span><span class="ln jobs-line" data-n="{n}">Rows <span class="pbar">{BAR}<i>{BAR}</i></span> <span class="n">{n}</span> / {n}</span>'
            f'<span class="ln"><span class="ok done">✓ {n} succeeded</span>   ✗ 0 failed</span>')


def settings(i):
    """recipe.yaml at step i, without the settings that are empty or off."""
    kept = [ln for ln in SAVED[i]["recipe.yaml"].splitlines() if "created_at" not in ln and not ln.endswith(("[]", "{}", "false"))]
    depth = lambda ln: len(ln) - len(ln.lstrip(" -"))  # noqa: E731
    kept = [ln for n, ln in enumerate(kept) if not ln.endswith(":") or (n + 1 < len(kept) and depth(kept[n + 1]) > depth(ln))]
    return [ln for ln in kept if i >= 2 or "schema" not in ln]


def yaml_block(i, notes, straight=False):
    now, before, out, part = settings(i), settings(i - 1) if i else [], "", ""
    widest = max(len(ln) for ln in now if ln.strip().split(":")[0] in notes)
    for ln in now:
        name, colon, value = ln.strip().partition(":")
        part = {"recipe": "name", "input": "data", "prompt": "file", "generation": "model", "concurrency": "run"}.get(name, part)
        sends = f' data-from="{SENDS[name]}"' if name in SENDS else ""
        text = f'<span class="k">{name}</span>:' + (f' <span class="v">{value.strip()}</span>' if value else "") if colon else f'- <span class="v">{name[2:]}</span>'
        text = f'<span class="{"new-text" if i and ln not in before else "same"}"{sends}>{text}</span>'
        far = (" far" if len(ln) > 17 else "") + (" own" if name == "system_prompt_file" else "")
        note_html = f'<span class="at{far}" style="--w:{widest if straight else len(ln)};--n:{len(ln)}"><span class="hand cue">{notes[name]}{LEFT}</span></span>' if name in notes else ""
        out += f'<span class="l" data-part="{part}" style="--i:{len(ln) - len(ln.lstrip())}">{text}{note_html}</span>'
    return f'<code class="yaml">{out}</code>'


def schema_block(i):
    """schema.json at step i, formatted like yaml_block with keys and values highlighted."""
    out = ""
    for ln in SAVED[i]["schema.json"].strip().splitlines():
        indent = len(ln) - len(ln.lstrip())
        stripped = ln.strip()
        match = re.match(r'^("[^"]+"):\s*(.+)$', stripped)
        if match:
            k_html = f'<span class="k">{escape(match.group(1), quote=False)}</span>'
            v_html = f'<span class="v">{escape(match.group(2), quote=False)}</span>'
            text = f"{k_html}: {v_html}"
        else:
            text = escape(stripped, quote=False)
        out += f'<span class="l" style="--i:{indent}">{text}</span>'
    return f'<code class="yaml schema-json">{out}</code>'


def folder(i, notes, straight=False):
    """The recipe's folder at step i, with the prompt first."""
    name, text = ("prompt.txt", f'<span class="new-text">{PLACES}</span>') if i == 3 else ("system_prompt.txt", ASK)
    shape = "schema.json" if i != 2 else '<span class="new-text">schema.json</span>'
    schema = f'<div class="top sub"><b>{shape}</b><span>decision, reason</span></div>{schema_block(i)}' if i >= 2 else ""
    return (f'<div class="folder"><div class="top" data-part="prompt"><b>{name}</b><span>recipes/paper-screener/</span></div><p class="prompt-text" data-part="prompt" data-from="prompt">{text}</p>'
            f'<div class="top sub" data-part="name"><b>recipe.yaml</b></div>{yaml_block(i, notes, straight)}{schema}</div>')


def line(indent, html_text):
    html_text = re.sub(r'(</span>)([\]},"]+)$', r'\1<span class="p">\2</span>', html_text)
    return f'<span class="l" style="--i:{indent}">{html_text or "&nbsp;"}</span>'


def key(name):
    return f'<span class="k">"{name}"</span>: '


def lands(name, html_text, cls="v", more=""):
    return f'<span class="{cls}" data-to="{name}"{more}>{html_text}</span>'


def entry(lines, note_text="", fresh=False, last_entry=False):
    return f'<div class="entry-of{" fresh" if fresh else ""}{" last" if last_entry else ""}"><code>{"".join(lines)}</code>{f"<p class=\"hand cue\">{note_text}{LEFT}</p>" if note_text and fresh else ""}</div>'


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


def build_page(
    loc: dict,
    *,
    asset_prefix: str = "",
    lang_switch_href: str = "zh/",
    lang_switch_lang: str = "zh-Hans",
    for_agents_href: str = "https://github.com/rcverse/GenMaster/blob/main/docs/for-agents.md",
) -> str:
    """Render the full landing page HTML for one locale dictionary."""
    ctrl = loc["controls"]
    play_html = (
        f'<div class="controls"><button type="button" class="play" data-now="pause" aria-label="{escape(ctrl["pause"])}" hidden><svg viewBox="0 0 20 20" width="20" height="20" aria-hidden="true" fill="currentColor">'
        '<path class="i-pause" d="M5 3.5h3.5v13H5zM11.5 3.5H15v13h-3.5z"/><path class="i-play" d="M5.5 3l11 7-11 7z"/>'
        f'</svg></button><button type="button" class="play replay" aria-label="{escape(ctrl["replay"])}" title="{escape(ctrl["replay"])}" hidden><svg viewBox="0 0 20 20" width="20" height="20" aria-hidden="true"><path fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="square" d="M15.7 7.2A6.5 6.5 0 1 0 16.5 10M16.3 3v4.5h-4.5"/></svg></button></div>'
    )

    ch = loc["chat"]

    def tool(act, call, output, busy=900, count=0):
        more = f' data-count="{count}"' if count else ""
        return item(act, "tool", f'<div class="call"><i class="dot"></i>{call}</div><p class="wait" aria-hidden="true"><i class="spin"></i> <span>{esc(ch["running"])}</span></p><p class="got">{output}</p>', f' data-busy="{busy}"{more}')

    pilot = "".join(f"<tr><td>{esc(p['title'])}</td><td>{p['second'][0]}</td><td>{esc(p['second'][1])}</td></tr>" for p in list(papers.values())[:4])
    prompt_file = "".join(f'<p class="prompt-text">{esc(ln)}</p>' for ln in criteria[:2])
    key_command = command("project configure caffeine-review --section api-key").replace("</span> <span", "</span> --workspace ./genmaster <span", 1)
    dl = ch["act2_dl"]
    chat = "".join([
        you(0, ch["act0_user"]),
        tool(0, "<b>Skill</b>(genmaster)", esc(ch["act0_skill_got"]), 600),
        says(0, esc(ch["act0_topic"]), f"<p>{esc(ch['act0_body'])}</p>"),
        you(1, ch["act1_user_read"]),
        tool(1, '<b>Read</b>(<span class="name">abstracts.csv</span>)', esc(ch["act1_read_got"]), 600),
        tool(1, '<b>Write</b>(<span class="name">prompt.txt</span>, <span class="name">schema.json</span>)', esc(ch["act1_write_got"]), 600),
        says(1, esc(ch["act1_topic_recipe"]), f"<p>{esc(ch['act1_recipe_intro'])}</p>"
             f'<div class="file"><b>prompt.txt</b>{prompt_file}<p class="more">{esc(ch["more_lines"].format(n=len(criteria) - 2))}</p></div>'
             f"<p>{esc(ch['act1_recipe_outro_1'])}</p><p>{esc(ch['act1_recipe_outro_2'])}</p>"),
        you(1, ch["act1_user_model"]),
        tool(1, bash("project", "project create caffeine-review"), "{… " + field("project_name", "caffeine-review") + " …}", 600),
        says(1, esc(ch["act1_topic_key"]), f"<p>{esc(ch['act1_key_body'])}</p>"
             f'<div class="file">{key_command}</div>'),
        you(1, ch["act1_user_key_done"]),
        tool(1, bash("recipe", "recipe create caffeine-review paper-screener"), "{… " + field("recipe_name", last("recipe")["recipe_name"]) + " …}", 600),
        tool(2, bash("preview", "run start caffeine-review --limit 4 --dry-run"), "{… " + field("plan_id", REC["plan_id"]) + " …}", 800),
        says(2, esc(ch["act2_topic"]), f"<dl><dt>{esc(dl['papers_dt'])}</dt><dd>{esc(dl['papers_dd'])}</dd><dt>{esc(dl['columns_dt'])}</dt><dd>{esc(dl['columns_dd'])}</dd><dt>{esc(dl['to_dt'])}</dt><dd>{esc(dl['to_dd'].format(model=MODEL))}</dd>"
             f"<dt>{esc(dl['cost_dt'])}</dt><dd>{esc(dl['cost_dd'])}</dd></dl><p>{esc(ch['act2_ask'])}</p>"),
        you(3, ch["act3_user"]),
        tool(3, bash("apply", COMMANDS["apply"]), '{… "job_counts": {' + field("completed", 4) + ", " + field("pending", 8) + "} …}", 2200, 4),
        says(3, esc(ch["act3_topic"]), f'<p>{esc(ch["act3_intro"])}</p><table><thead><tr><th>{esc(ch["act3_table_paper"])}</th><th>decision</th><th>reason</th></tr></thead><tbody>{pilot}</tbody></table>'
             f"<p>{esc(ch['act3_ask'])}</p>"),
        you(4, ch["act4_user_rest"]),
        tool(4, bash("rest", "run resume caffeine-review --scope pending --dry-run"), "{… " + field("plan_id", COMMANDS["apply_rest"].split()[3]) + " …}", 700),
        says(4, esc(ch["act4_topic_rest"]), f"<p>{esc(ch['act4_rest_body'])}</p>"),
        you(4, ch["act4_user_go"]),
        tool(4, bash("apply_rest", COMMANDS["apply_rest"]), '{… "job_counts": {' + field("completed", 12) + "} …}", 2600, 8),
        tool(4, bash("export", "run export caffeine-review"), "{… " + field("export_path", "….xlsx") + " …}", 600),
        says(4, esc(ch["act4_topic_done"]), f"<p>{esc(ch['act4_done_body'].format(**tally))}</p>"),
    ])

    cn = loc["cli_notes"]
    session = [
        [note(cn["step0"]), typed("setup"), ask("File", "abstracts.csv")],
        [note(cn["step1"]), ask("Prompt", "prompt.txt"), ask("Columns", "title, abstract"), ask("Comes back", "Structured output, schema.json"),
         ask("Service", "Google Gemini"), ask("Model", "gemini-helium"), ask("Key", "to be stored in this project", "to be stored in this project as GEMINI_API_KEY"), '<span class="ln ok">✓ Saved. Nothing has been sent.</span>'],
        [note(cn["step2"]), said("setup", "5 of 12 rows would be sent"), printed("setup", "Rows", "Sends", "To"), typed(f"run apply --id {REC['setup_plan']}"), jobs("pilot", "Apply this saved plan and send its data? (y/N)", 5), typed(f"run label abstracts {PILOT_RUN} screening")],
        [note(cn["step3"]), typed("run inspect abstracts screening --answers"), read_beside(4)],
        [note(cn["step4_resume"]), typed("run resume abstracts screening --scope pending"), printed("finish", "Rows", "Possibly billed"), jobs("finish", "Resume 7 jobs? 0 jobs may already have cost money. (y/N)", 7),
         note(cn["step4_export"]), typed("run export abstracts screening"), printed("save", "Rows", "State")],
    ]
    cli = "".join(f'<div class="part" data-a="{i}">{"".join(part)}</div>' for i, part in enumerate(session))

    rs = loc["recipe_section"]
    ag = rs["agree"]
    gives = lambda part, text: f'<span data-put="{part}">{text}</span>'  # noqa: E731
    agree = (f'<p class="you bit"><span class="q">&gt;</span> <span class="said">{esc(ag["user_1"])}</span></p>'
             f'<div class="reply bit"><i class="dot"></i><p class="topic">{esc(ag["topic"])}</p><p>{esc(ag["p1_before_data"])}{gives("data", esc(ag["data_text"]))}{esc(ag["p1_between"])}{gives("model", MODEL)}{esc(ag["p1_after_model"])}</p></div>'
             f'<div class="reply bit"><div class="file"><b>prompt.txt</b><p class="prompt-text" data-put="prompt">{ASK}</p></div></div>'
             f'<div class="reply bit"><p>{esc(ag["p2_before_run"])}{gives("run", esc(ag["run_text"]))}{esc(ag["p2_after_run"])}</p></div>'
             f'<p class="you bit"><span class="q">&gt;</span> <span class="said">{esc(ag["user_2"])}</span></p>'
             f'<div class="tool bit"><div class="call"><i class="dot"></i><b>Bash</b>({command("recipe create caffeine-review paper-screener")})</div><p class="got">{{… "recipe_name": {gives("name", chr(34) + "paper-screener" + chr(34))} …}}</p></div>')

    def question(prompt_text, answer, part="", check=None):
        line_ = ask(prompt_text, answer, check, SIMPLE).replace('class="ln ask"', 'class="ln ask bit"')
        return line_.replace('<span class="ans">', f'<span class="ans" data-put="{part}">') if part else line_

    answer_it = (typed("recipe configure caffeine-review paper-screener").replace("ln typed", "ln bit").replace('<span class="name">paper-screener', '<span class="name" data-put="name">paper-screener') + question("Prompt file", "prompt.txt", "prompt")
                 + question("Columns to send", "title, abstract", "data") + question("Structured output", "No")
                 + question("Model", MODEL, "model")
                 + question("Concurrency", "5") + question("Retry count", "3", "run") + question("Save this recipe?", "Yes"))
    blank = f'<div class="blank" aria-hidden="true"><div class="top"><b>recipes/</b><span>caffeine-review/</span></div><p><svg viewBox="0 0 48 40" width="60" height="50" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"><path d="M3 35V5h15l5 6h22v24z"/></svg>{esc(rs["blank_empty"])}</p></div>'
    make = (f'<div id="s-make"><div class="made"><h3>{esc(rs["make_heading"])}</h3><div class="dark win"><div class="bar"><div class="ways-in" role="tablist" aria-label="{escape(rs["make_tabs_aria"])}">'
            f'<button type="button" role="tab" id="m-agent" aria-controls="mk-agent" aria-selected="true">{GLYPHS["CHATS"]}{esc(rs["make_tab_agent"])}</button>'
            f'<button type="button" role="tab" id="m-cli" aria-controls="mk-cli" aria-selected="false" tabindex="-1">{GLYPHS["TERMINAL"]}{esc(rs["make_tab_cli"])}</button></div>'
            f'{play_html}</div><div class="way-in show" id="mk-agent" role="tabpanel" aria-labelledby="m-agent">{agree}</div>'
            f'<div class="way-in" id="mk-cli" role="tabpanel" aria-labelledby="m-cli">{answer_it}</div></div></div>'
            f'<div class="saved"><h3>{esc(rs["make_saved_heading"])}</h3>{folder(0, rs["first_notes"], True).replace(FOLDER_TOP, FOLDER_TOP + blank, 1)}</div></div>')

    bs = loc["build_section"]

    def mixed():
        kept = [ln for ln in REC["steps"][4]["project"]["project.yaml"].splitlines() if ln in ("project:", "  name: caffeine-review", "  default_recipe: paper-screener", "  recipe_field: recipe")]
        assert len(kept) == 4
        notes, out = bs["mixed_notes"], ""
        for ln in kept:
            name, _, value = ln.strip().partition(":")
            text = f'<span class="k">{name}</span>:' + (f' <span class="v">{value.strip()}</span>' if value else "")
            text = f'<span class="new-text">{text}</span>' if name in notes else text
            note_html = f'<span class="at{" far" if len(ln) > 17 else ""}" style="--w:{len(ln)};--n:{len(ln)}"><span class="hand cue">{notes[name]}{LEFT}</span></span>' if name in notes else ""
            out += f'<span class="l" style="--i:{len(ln) - len(ln.lstrip())}">{text}{note_html}</span>'
        return (f'<div class="folder"><div class="top"><b>project.yaml</b><span>caffeine-review/</span></div><code class="yaml">{out}</code>'
                f'<div class="top sub"><b>recipes/paper-screener/</b></div><p>{esc(bs["mixed_desc_default"])}</p>'
                f'<div class="top sub"><b><span class="new-text">recipes/full-paper-screener/</span></b></div><p>{esc(bs["mixed_desc_full"])}</p></div>')

    rn = bs["request_notes"]

    def request(i):
        payload, own = sent[i], papers["8"]
        text = payload["input"] if i == 0 else payload["input"][0]["content"][0]["text"]
        title, abstract = (lands(f, esc(own[f]), "fill", f' data-place="{{{f}}}"' if i == 3 else "") for f in ("title", "abstract"))
        assert text.strip() == (template.format(**own) if i == 3 else f"<TITLE>\n{own['title']}\n</TITLE>\n\n<ABSTRACT>\n{own['abstract']}\n</ABSTRACT>")
        assert payload["model"] == MODEL
        out = [entry([line(0, "{"), line(2, key("model") + lands("model", f'"{MODEL}"') + ",")], fresh=i == 0)]
        if i != 3:
            out.append(entry([line(2, key("system_instruction") + lands("prompt", f'"{esc(first_ask)}"', "v prompt-text") + ",")], rn["prompt_same"], i == 0))
        start, end = (key("input") + '"', '"') if i == 0 else ('{"type": "text", ' + key("text") + '"', '"},')
        deep = 2 if i == 0 else 4
        if i != 3:
            body = [line(deep, start + "&lt;TITLE&gt;"), line(deep + 2, title), line(deep + 2, "&lt;/TITLE&gt;"), line(deep + 2, "&lt;ABSTRACT&gt;"), line(deep + 2, abstract), line(deep + 2, "&lt;/ABSTRACT&gt;" + end)]
        else:
            filled = {"title": title, "abstract": abstract}
            body = []
            for n, words in enumerate(template.split("\n")):
                bits = re.split(r"{([a-z]+)}", words)
                html_line = "".join(filled[b] if odd else lands("prompt", esc(b), "v prompt-text") if b else "" for b, odd in zip(bits, [False, True] * 3, strict=False))
                body.append(line(deep if n == 0 else deep + 2, (start if n == 0 else "") + html_line + (end if n == template.count("\n") else "")))
        if i:
            file_part = payload["input"][0]["content"][1]
            assert file_part["type"] == "document" and file_part["mime_type"] == "application/pdf" and file_part["uri"].endswith("/files/one")
            body.insert(0, line(2, key("input") + "["))
        out.append(entry(body, rn["paper8_cols"] if i == 0 else rn["prompt_filled"], i in (0, 3)))
        if i:
            out.append(entry([line(4, '{"type": "document", "mime_type": "application/pdf",'), line(6, key("uri") + lands("paper", '"…/files/one"', "fill") + ("}]," if i > 1 else "}]"))], rn["full_paper_uploaded"] if i == 1 else rn["full_paper_mixed"], i in (1, 4)))
        if i >= 2:
            props = payload["response_format"][0]["schema"]["properties"]
            assert props == {"decision": {"type": "string", "enum": ["include", "exclude", "maybe"]}, "reason": {"type": "string"}}
            out.append(entry([line(2, key("response_format") + '[{"schema": {"properties": {'), line(4, key("decision") + lands("schema", '{"type": "string", "enum": ["include", "exclude", "maybe"]}') + ","),
                              line(4, key("reason") + lands("schema", '{"type": "string"}')), line(2, "}}}]" + ("," if i >= 3 else ""))], rn["schema_allowed"], i == 2))
        if i == 3:
            assert payload["generation_config"] == {"thinking_level": "high"} and payload["service_tier"] == "priority"
            out.append(entry([line(2, key("generation_config") + '{"thinking_level": ' + lands("thinking", '"high"') + "},"), line(2, key("service_tier") + lands("setting", '"priority"'))], rn["extra_passed"], True))
        if i == 4:
            assert payload["generation_config"] == {"thinking_level": "high"} and "service_tier" not in payload
            out.append(entry([line(2, key("generation_config") + '{"thinking_level": ' + lands("thinking", '"high"') + "}")], fresh=True))
        return "".join(out) + entry([line(0, "}")], last_entry=i == 0)

    cbn = bs["came_back_notes"]

    def came_back(i):
        came = next(s for s in REC["steps"][i]["sent"] if s["paper"] == "8")["answer"]
        return (f'<div class="answer"><code>{esc(came)}</code><p class="hand cue">{cbn["answer_note"]}{LEFT}</p></div>'
                f'<div class="export"><code><span class="q">$</span> {command("run export caffeine-review screening")}</code><p class="hand cue">{cbn["export_note"]}{LEFT}</p></div>')

    walk = (
        '<div id="s-build" data-at="0"><div class="picking"><div class="picks">'
        + "".join(f'<button type="button" data-pick="{i}">{esc(step["tab"])}</button>' for i, step in enumerate(bs["steps"])) + "</div>"
        + '<div class="abouts">' + "".join(f'<p class="state about" data-state="{i}">{step["desc_html"]}</p>' for i, step in enumerate(bs["steps"])) + "</div></div>"
        f'<div class="sheets"><h3>{esc(bs["sheets_heading"])}</h3>'
        + "".join(f'<div class="state" data-state="{i}"><p class="hand cue">{bs["back_notes"][i]}{DOWN}</p>{sheet(i)}</div>' for i in range(5)) + "</div>"
        '<div class="files">' + "".join(f'<div class="state" data-state="{i}">{(folder(i, bs["yaml_notes"][i]) if i < 4 else mixed()).replace(chr(34) + "folder" + chr(34), PANEL.format("folder", escape(bs["folder_aria"])), 1)}</div>' for i in range(5)) + "</div>"
        f'<div class="dark win" data-view="request"><div class="bar"><div class="ways-in" role="tablist" aria-label="{escape(bs["request_tab_aria"])}"><button type="button" role="tab" data-view-of="request" aria-selected="true">{GLYPHS["JSON"]}{esc(bs["request_tab_req"])}</button>'
        f'<button type="button" role="tab" data-view-of="answer" aria-selected="false">{esc(bs["request_tab_ans"])}</button></div><span class="status" aria-hidden="true"></span><span class="to">{esc(bs["request_to"])}</span>{play_html}</div>'
        + "".join(f'<div class={PANEL.format("state request", escape(bs["request_aria"]))} data-state="{i}">{request(i)}</div><div class="state came" data-state="{i}">{came_back(i)}</div>' for i in range(5))
        + f'<p class="between" aria-hidden="true"><i></i><i></i><i></i>{esc(bs["waiting_model"])}</p></div></div>'
    )

    rec_s = loc["record_section"]
    say = rec_s["say_status"]
    tn = rec_s["track_notes"]
    cells = lambda kinds: "".join(f'<li class="{k}"><button type="button" data-paper="{n}"><b>{n}</b><span>{esc(say[k])}</span></button></li>' for n, k in kinds)  # noqa: E731
    track_notes = [(4, 6, tn["at4"]), (6, 9, tn["at6"]), (9, 11, tn["at9"]), (11, 13, tn["at11"])]
    track = (
        '<div class="track" id="s-track"><div class="notes">' + "".join(f'<p class="hand cue" data-at="{a}" style="grid-column:{a}/{b}">{text}</p>' for a, b, text in track_notes)
        + f"</div><h3>{esc(rec_s['track_first_pass'])}</h3><ol>" + cells((n, FIRST_STATUS.get(n, "done")) for n in range(1, 13))
        + f"</ol><h3>{esc(rec_s['track_resumed'])}</h3><ol>"
        + cells((n, "done" if f"{n:04d}" in again["target_job_ids"] else "kept") for n in range(1, 13))
        + f'</ol>{play_html}<p class="hand n-only cue">'
        + rec_s["track_only_four"] + arrow("M12 50C30 52 60 44 76 14M60 22L77 12l4 20") + '</p></div>'
    )

    clock = lambda stamp: stamp[11:19]  # noqa: E731
    hist = rec_s["history"]

    def history(n):
        out, job, attempts = [], f"{n:04d}", []
        for e in (e for e in event if e["job_id"] == job):
            data, when = e["data"], clock(e["recorded_at"])
            if e["attempt_id"] not in attempts:
                attempts.append(e["attempt_id"])
                out.append(f"<li class=try>{esc(hist['first_try'] if len(attempts) == 1 else hist['second_try'])}</li>")
            if e["event"] == "dispatched":
                again_after = data.get("retry")
                if again_after:
                    out.append(("bad", when, hist["busy_wait"].format(code=again_after["status_code"], seconds=f"{again_after['delay_seconds']:g}")))
                out.append(("", when, esc(hist["sent_again"] if again_after else hist["sent"])))
            elif e["event"] == "response_received":
                usage = data["provider_report"]["usage"]
                toks = hist["tokens"].format(input=usage["input_tokens"], output=usage["output_tokens"])
                out.append(("", when, f"<code>{esc(data['raw_response'])}</code> <small>{esc(toks)}</small>"))
            elif e["event"] == "finished":
                report = data["report"]
                if report["ok"]:
                    out.append(("ok", when, esc(hist["ok_schema"])))
                elif report["stage"] == "validation":
                    assert "'decision' is a required property" in report["error"]
                    out.append(("bad", when, esc(hist["bad_validation"])))
                else:
                    assert report["operational_error"]["dispatch_certainty"] == "unknown"
                    out.append(("bad", when, esc(hist["bad_dropped"])))
        return "".join(x if isinstance(x, str) else f'<li class="{x[0]}"><time>{x[1]}</time><span>{x[2]}</span></li>' for x in out)

    paper_records = "".join(
        f'<div class="paper-record{" on" if n == 6 else ""}" data-record="{n}"><div class="bar"><b>{GLYPHS["LOG"]}{esc(rec_s["paper_bar_prefix"].format(n=n))}</b><span>{esc(papers[str(n)]["title"])}</span></div><ol>{history(n)}</ol></div>'
        for n in range(1, 13)
    )
    print_of = lambda value: f'<code class="print">{value[:8]} {value[8:16]}…</code>'  # noqa: E731
    rr = rec_s["run_record"]
    run_record = (
        f'<div class="dark win run-record"><div class="bar"><b>{GLYPHS["JSON"]}{esc(rr["bar_title"])}</b><span>run.json</span></div><dl>'
        f'<div><dt>{esc(rr["recipe_dt"])}</dt><dd>{rr["recipe_dd"].format(name=M["recipe_name"])}</dd></div>'
        f'<div><dt>{esc(rr["events_dt"])}</dt><dd>{rr["events_dd"]}</dd></div>'
        f'<div><dt>{esc(rr["data_dt"])}</dt><dd>{rr["data_dd"].format(n=M["total_source_rows"], fingerprint=print_of(M["source_file_hash"]))}</dd></div>'
        f'<div><dt>{esc(rr["approved_dt"])}</dt><dd>{rr["approved_first"].format(time=clock(approvals[0]["approved_at"]), fingerprint=print_of(approvals[0]["intent_fingerprint"]))}</dd></div>'
        f'<div><dt></dt><dd>{rr["approved_resume"].format(time=clock(approvals[1]["approved_at"]), fingerprint=print_of(approvals[1]["intent_fingerprint"]))}</dd></div>'
        '</dl>'
        f'<p class="hand" data-in>{rr["fingerprint_cue"]}' + arrow("M78 50C60 52 30 44 14 14M10 30L13 12l17 8") + "</p></div>"
    )
    record = f'<div class="dark win papers" id="s-papers" aria-live="polite">{paper_records}</div>{run_record}'

    stages = "".join(f"<li>{icon(paths)}<b>{esc(st['title'])}</b><span>{esc(st['desc'])}</span></li>" for st, paths in zip(rs["stages"], STAGE_ICONS, strict=True))
    helps = "".join(f"<div>{icon(paths)}<dt>{esc(hp['title'])}</dt><dd>{esc(hp['desc'])}</dd></div>" for hp, paths in zip(loc["agent_section"]["helps"], HELP_ICONS, strict=True))

    cs = loc["compare_section"]

    def folder_brief(name, prompt_html):
        return (f'<div class="folder"><div class="top"><b>{name}</b><span>{esc(cs["recipe_badge"])}</span></div><p class="prompt-text">{prompt_html}</p>'
                f'<div class="top sub"><b>recipe.yaml</b><span>{esc(cs["same_settings"])}</span></div></div>')

    prompts = folder_brief("paper-screener", " ".join(esc(x) for x in first_criteria)) + folder_brief("stricter-screener", " ".join(esc(x) for x in first_criteria) + " <mark>" + " ".join(esc(x) for x in criteria[2:]) + "</mark>").replace('"folder"', '"folder later"', 1)
    paper8_note = esc(cs["paper8_note"])
    compare = (
        '<div class="lift"><div class="printed"><div class="scroll"><table class="versus"><thead><tr><th>title</th><th>paper-screener</th><th><span class="second">stricter-screener</span></th><th><span class="second">reason</span></th></tr></thead><tbody>'
        + "".join(
            f'<tr{" class=diff" if k in changed else ""} ><td>{esc(p["title"])}{f"<span class=hand>{paper8_note}</span>" if k == "8" else ""}</td><td><span class="d {p["first"][0]}">{p["first"][0]}</span></td><td><span class="d {p["second"][0]}">{p["second"][0]}</span></td><td><span class="why">{esc(p["second"][1])}</span></td></tr>'
            for k, p in papers.items()
        )
        + "</tbody></table></div></div></div>"
    )

    fonts_css = "".join(
        f"@font-face{{font-family:'{family}';font-weight:{weights};{extra}font-display:swap;src:url({asset_prefix}fonts/{file}) format('woff2')}}\n"
        for family, weights, extra, file in FONTS
    )
    meta, nav, hero = loc["meta"], loc["nav"], loc["hero"]
    ks, cl, ft = loc["key_section"], loc["close_section"], loc["footer"]
    acts_html = lambda items: "".join(f'<li><button type="button" data-act="{i}">{esc(label)}</button></li>' for i, label in enumerate(items))  # noqa: E731
    record_points = "".join(f"<div><dt>{esc(p['dt'])}</dt><dd>{p['dd_html']}</dd></div>" for p in rec_s["points"])
    i18n_json = json.dumps(loc["js"], ensure_ascii=False).replace("</", "<\\/")

    page = (HERE / "page.html").read_text()
    replacements = {
        "META_LANG": escape(meta["lang"]),
        "META_TITLE": escape(meta["title"]),
        "META_DESCRIPTION": escape(meta["description"]),
        "META_CANONICAL": escape(meta["canonical"]),
        "META_OG_TITLE": escape(meta["og_title"]),
        "META_OG_DESCRIPTION": escape(meta["og_description"]),
        "META_OG_IMAGE_ALT": escape(meta["og_image_alt"]),
        "ASSETS": asset_prefix,
        "FONTS": fonts_css,
        "CSS": (HERE / "style.css").read_text().replace("{{EDGE}}", edge()).replace("{{CREASES}}", b64(HERE / "paper.webp")),
        "NAV_SKIP": esc(nav["skip"]),
        "WORDMARK": re.sub(r'\s(width|height)="[^"]*"', "", (HERE / "wordmark-dark.svg").read_text(), count=2).strip(),
        "NAV_ARIA": escape(nav["nav_aria"]),
        "NAV_AGENT_FULL": esc(nav["agent_full"]),
        "NAV_AGENT_SHORT": esc(nav["agent_short"]),
        "NAV_RECIPE": esc(nav["recipe"]),
        "NAV_BUILD": esc(nav["build"]),
        "NAV_COMPARE_FULL": esc(nav["compare_full"]),
        "NAV_COMPARE_SHORT": esc(nav["compare_short"]),
        "NAV_RECORD_FULL": esc(nav["record_full"]),
        "NAV_RECORD_SHORT": esc(nav["record_short"]),
        "NAV_DOCS": esc(nav["docs"]),
        "LANG_SWITCH_HREF": lang_switch_href,
        "LANG_SWITCH_LANG": lang_switch_lang,
        "NAV_LANG_SWITCH_ARIA": escape(nav["lang_switch_aria"]),
        "NAV_LANG_SWITCH": esc(nav["lang_switch"]),
        "NAV_GITHUB": esc(nav["github"]),
        "NAV_HOP_PREV": escape(nav["hop_prev"]),
        "NAV_HOP_NEXT": escape(nav["hop_next"]),
        "HERO_H1": " ".join(f"<span>{esc(ln)}</span>" for ln in hero["h1_lines"]),
        "HERO_STAND": hero["stand_html"],
        "HERO_START_HEADING": esc(hero["start_heading"]),
        "HERO_WAY_AGENT_HEADING": esc(hero["way_agent_heading"]),
        "HERO_WAY_AGENT_DESC": esc(hero["way_agent_desc"]),
        "HERO_WAY_AGENT_PROMPT": hero["way_agent_prompt"],
        "HERO_WAY_AGENT_COPY_ARIA": escape(hero["way_agent_copy_aria"]),
        "HERO_COPY": esc(hero["copy"]),
        "HERO_WAY_CLI_HEADING": esc(hero["way_cli_heading"]),
        "HERO_WAY_CLI_DESC": esc(hero["way_cli_desc"]),
        "HERO_WAY_CLI_COPY_ARIA": escape(hero["way_cli_copy_aria"]),
        "HERO_TABS_ARIA": escape(hero["tabs_aria"]),
        "HERO_TAB_AGENT": esc(hero["tab_agent"]),
        "HERO_TAB_CLI": esc(hero["tab_cli"]),
        "PLAY": play_html,
        **GLYPHS,
        "HERO_AGENT_BAR": esc(hero["agent_bar"]),
        "HERO_AGENT_LOG_ARIA": escape(hero["agent_log_aria"]),
        "CHAT": chat,
        "HERO_DEMO_END": esc(hero["demo_end"]),
        "HERO_SEND_BTN": esc(hero["send_btn"]),
        "HERO_SEND_HINT": esc(hero["send_hint"]),
        "UP": UP,
        "HERO_ACTS_ARIA": escape(hero["acts_aria"]),
        "HERO_AGENT_ACTS": acts_html(hero["agent_acts"]),
        "HERO_CLI_BAR": esc(hero["cli_bar"]),
        "HERO_CLI_LOG_ARIA": escape(hero["cli_log_aria"]),
        "CLI": cli,
        "HERO_CLI_ACTS": acts_html(hero["cli_acts"]),
        "HERO_DEMO_NOTE": esc(hero["demo_note"]),
        "AGENT_HEADING": esc(loc["agent_section"]["heading"]),
        "AGENT_INTRO": loc["agent_section"]["intro_html"],
        "AGENT_WHY_HEADING": esc(loc["agent_section"]["why_heading"]),
        "AGENT_WHY_INTRO": loc["agent_section"]["why_intro_html"],
        "HELPS": helps,
        "RECIPE_HEADING": rs["heading_html"],
        "RECIPE_INTRO": rs["intro_html"],
        "MAKE": make,
        "RECIPE_REST_HEADING": esc(rs["rest_heading"]),
        "STAGES": stages,
        "BUILD_HEADING": esc(bs["heading"]),
        "BUILD_INTRO": esc(bs["intro"]),
        "WALK": walk,
        "COMPARE_HEADING": esc(cs["heading"]),
        "COMPARE_INTRO": cs["intro_html"],
        "PROMPTS": prompts,
        "COMPARE": compare,
        "COMPARE_FIGCAPTION": esc(cs["figcaption"]),
        "RECORD_HEADING": esc(rec_s["heading"]).replace("\n", "<br>"),
        "RECORD_INTRO": esc(rec_s["intro"]),
        "TRACK": track,
        "RECORD_CHOOSE": esc(rec_s["choose_paper"]),
        "RECORD": record,
        "RECORD_POINTS": record_points,
        "KEY_HEADING": esc(ks["heading"]),
        "KEY_INTRO": ks["intro_html"],
        "KEY_MORE_HREF": ks["more_href"],
        "KEY_MORE_LINK": esc(ks["more_link"]),
        "CLOSE_HEADING": cl["heading_html"],
        "CLOSE_SUB": esc(cl["sub"]),
        "CLOSE_CLI_DESC": esc(cl["cli_desc"]),
        "CLOSE_NO_UV": cl["no_uv_html"],
        "CLOSE_LIMIT": esc(cl["limit_note"]),
        "CLOSE_REQS": esc(cl["reqs_note"]),
        "FOOTER_TOP_ARIA": escape(ft["back_to_top_aria"]),
        "FOOTER_MADE_WITH": ft["made_with_html"],
        "FOOTER_READ_HEADING": esc(ft["read_heading"]),
        "FOOTER_READ_DOCS": esc(ft["read_docs"]),
        "FOOTER_AGENTS_HREF": for_agents_href,
        "FOOTER_READ_AGENTS": esc(ft["read_agents"]),
        "FOOTER_READ_RELEASES": esc(ft["read_releases"]),
        "FOOTER_PROJECT_HEADING": esc(ft["project_heading"]),
        "FOOTER_PROJECT_SOURCE": esc(ft["project_source"]),
        "FOOTER_PROJECT_PYPI": esc(ft["project_pypi"]),
        "FOOTER_PROJECT_ISSUES": esc(ft["project_issues"]),
        "FOOTER_PROJECT_LICENSE": esc(ft["project_license"]),
        "FOOTER_MADE_UP": esc(ft["made_up"]),
        "I18N_JSON": i18n_json,
        "JS": (HERE / "page.js").read_text(),
    }
    for name, value in replacements.items():
        page = page.replace("{{" + name + "}}", value)
    assert "{{" not in page, "a placeholder was not filled"
    return page


def build_all() -> None:
    zh_locale = json.loads((HERE / "locale_zh.json").read_text(encoding="utf-8"))
    en_page = build_page(
        EN_LOCALE,
        asset_prefix="",
        lang_switch_href="zh/",
        lang_switch_lang="zh-Hans",
        for_agents_href="https://github.com/rcverse/GenMaster/blob/main/docs/for-agents.md",
    )
    zh_page = build_page(
        zh_locale,
        asset_prefix="../",
        lang_switch_href="../",
        lang_switch_lang="en",
        for_agents_href="https://github.com/rcverse/GenMaster/blob/main/docs-zh/for-agents.md",
    )
    shutil.copytree(HERE / "static", OUT, dirs_exist_ok=True)
    shutil.copytree(HERE / "fonts", OUT / "fonts", dirs_exist_ok=True)
    (OUT / "index.html").write_text(en_page, encoding="utf-8")
    (OUT / "zh").mkdir(parents=True, exist_ok=True)
    (OUT / "zh/index.html").write_text(zh_page, encoding="utf-8")
    print(OUT / "index.html", len(en_page) // 1024, "KB")
    print(OUT / "zh/index.html", len(zh_page) // 1024, "KB")


if __name__ == "__main__":
    build_all()
