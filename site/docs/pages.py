"""What the documentation site adds to the pages Zensical builds.

Everything here starts from plain Markdown that GitHub also shows well:

- a ```bash or ```console block becomes a terminal window: each command after a `$` that cannot be
  selected, with one button that copies the commands alone, and the recorded output beneath;
- a ```text block that holds only the form of a command, `genmaster run start <project> [OPTIONS]`,
  loses its copy button and its box, because it is not a command to run;
- a table row that begins with a code word, such as an option or a status, gets an address, and in
  the reference an entry of its own in the search;
- the six step pages show where they are in the job;
- every page's Markdown is published at its own path, `how-to/run.md` beside `how-to/run/`.
"""

import html
import json
import re
import shutil
import tomllib
from pathlib import Path
from typing import Any

BLOCK = re.compile(
    r'<div class="language-(bash|console|text)[^"]*">'
    r"<pre>(.*?)</pre></div>", re.DOTALL)
WORDS = re.compile(r"""(\s+|"[^"]*"|'[^']*'|[^\s"']+)""")
GROUPS = {"project", "recipe", "sample", "sample-set", "run"}
FORM = re.compile(
    r"genmaster(?: [a-z-]+)*(?: \[GLOBAL OPTIONS\])?"
    r"(?: \[?<[^>\s]+>\]?)*(?: \[OPTIONS\])?\n?"
)
# Angle-bracket placeholders that the reader replaces with their own value.
PLACEHOLDER = re.compile(r"<[^>\s]+>")
# A name short enough to stay on one line, in a sentence and as the first cell of a table row.
SHORT = re.compile(r"<code>([^\s<]{1,28}|[^<]{1,20})</code>|(?<=<td>)<code>([^<]{1,34})</code>")
OPTION = re.compile(r"(?<![\w-])(--[a-z][a-z-]*)")
WORD = re.compile(r"<tr>\s*<td[^>]*>([^<]+)</td>(.*?)</tr>", re.DOTALL)
ROW = re.compile(r"<tr>\s*<td[^>]*>(<code[^>]*>.*?)</td>(.*?)</tr>", re.DOTALL)
SOURCE = "https://github.com/rcverse/GenMaster/blob/main/"
LEAD = '<strong class="lead">'
# Keep names such as `--limit` or `plan_id` whole while still splitting on CJK/fullwidth punctuation.
SEARCH_SEPARATOR = (
    r"""[\s\u200b\u3000,:!=\[\]()\\"`/"""
    r"""、。，．？！；：（）《》「」『』【】“”‘’—–·]+|\.(?!\d)"""
)

LOCALE_LABELS: dict[str, dict[str, str]] = {
    "en": {
        "steps_group": "The job, step by step",
        "steps_aria": "The six steps",
        "result": "Result.",
        "step_th": "Step",
        "sends_th": "Sends data",
        "copy": "Copy",
        "output_aria": "Output",
        "as_markdown": "This page as Markdown",
    },
    "zh": {
        "steps_group": "按步骤完成任务",
        "steps_aria": "六步流程",
        "result": "结果。",
        "step_th": "步骤",
        "sends_th": "发送数据",
        "copy": "复制",
        "output_aria": "输出",
        "as_markdown": "查看本页 Markdown 原文",
    },
}


ADMONITION_TITLES_ZH: dict[str, str] = {
    "Note": "提示",
    "Tip": "小贴士",
    "Important": "重要",
    "Warning": "注意",
    "Caution": "当心",
}


def _text(markup: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", markup))


def _slug(text: str) -> str:
    return re.sub(r"[^\w-]+", "-", text.lower().replace("--", "-")).strip("-")


def _mark_placeholders(text: str) -> str:
    """Escape text and wrap any `<placeholder>` tokens in `<span class="own">`."""
    out: list[str] = []
    at = 0
    for match in PLACEHOLDER.finditer(text):
        out.append(html.escape(text[at:match.start()]))
        out.append(f'<span class="own">{html.escape(match[0])}</span>')
        at = match.end()
    out.append(html.escape(text[at:]))
    return "".join(out)


def _command(line: str, first: bool) -> str:
    """One typed line with its parts marked: command, options, quoted text, the reader's words."""
    out, position, named = [], 0, not first
    for word in WORDS.findall(line):
        kind = ""
        if not word.isspace():
            position += 1
            if first and position == 1:
                kind = "cmd"
            elif word.startswith("--"):
                if "=" in word and PLACEHOLDER.search(word):
                    flag, _, value = word.partition("=")
                    out.append(
                        f'<span class="flag">{html.escape(flag)}=</span>'
                        f"{_mark_placeholders(value)}"
                    )
                    continue
                kind = "flag"
            elif word[0] in "\"'":
                if PLACEHOLDER.search(word):
                    out.append(f'<span class="str">{_mark_placeholders(word)}</span>')
                    continue
                kind = "str"
            elif PLACEHOLDER.fullmatch(word):
                kind = "own"
            elif PLACEHOLDER.search(word):
                out.append(_mark_placeholders(word))
                continue
            elif not named and line.startswith("genmaster"):
                kind, named = "sub", word not in GROUPS
        word = html.escape(word)
        out.append(f'<span class="{kind}">{word}</span>' if kind else word)
    return "".join(out)


def _split(language: str, text: str) -> tuple[list[tuple[str, str]], list[str]]:
    """The typed lines, each with its kind, and the printed ones."""
    typed: list[tuple[str, str]] = []
    printed: list[str] = []
    until, more = "", False
    for line in text.rstrip("\n").split("\n"):
        if until or more:
            typed.append(("more", line))
        elif language == "console":
            if not line.startswith("$ "):
                printed.append(line)
                continue
            line = line[2:]
            typed.append(("first", line))
        elif not line.strip():
            typed.append(("blank", line))
        else:
            typed.append(("note" if line.lstrip().startswith("#") else "first", line))
        if until:
            until = "" if line.strip() == until else until
        elif document := re.search(r"<<-?'?(\w+)'?", line):
            until = document[1]
        more = not until and line.endswith("\\")
    return typed, printed


TERM_HEAD_MARKS = ("▤ ", "◉ ", "⇄ ", "▶ ", "▣ ", "→ ", "⚙ ")
TERM_STATUS_MARKS = {
    "✓ ": "t-ok",
    "⚠ ": "t-warn",
    "✗ ": "t-fail",
}
TERM_ALL_MARKS = ("❯ GenMaster.", *TERM_HEAD_MARKS, *TERM_STATUS_MARKS)
TERM_INLINE_STATUS = re.compile(r"([✓✗○⊘] [^\s]+(?: \d+)?)")
TERM_FACT_LINE = re.compile(r"^(  )([A-Za-z][A-Za-z0-9_ ·/()-]*?)( {2,})(.+)$")
TERM_TITLE_LINE = re.compile(r"^(❯)( )(GenMaster)(\.)(.*)$")


def _inline_status(text: str) -> str:
    """Colourise inline status tokens inside a fact value while preserving every character."""
    out: list[str] = []
    at = 0
    for match in TERM_INLINE_STATUS.finditer(text):
        out.append(html.escape(text[at:match.start()]))
        token = match[1]
        if token.startswith("✓ "):
            cls = "t-ok"
        elif token.startswith("✗ "):
            cls = "t-fail"
        else:
            cls = "t-label"
        out.append(f'<span class="{cls}">{html.escape(token)}</span>')
        at = match.end()
    out.append(html.escape(text[at:]))
    return "".join(out)


def _printed(lines: list[str], is_genmaster: bool) -> str:
    """Render `.printed` console output using GenMaster's dark terminal palette."""
    raw_lines = "\n".join(lines).strip("\n").split("\n")
    if not is_genmaster:
        return html.escape("\n".join(raw_lines))
    rendered: list[str] = []
    for line in raw_lines:
        if title := TERM_TITLE_LINE.match(line):
            chevron, space, word, dot, rest = title.groups()
            rendered.append(
                '<span class="t-bar">'
                f'<span class="t-daidai">{html.escape(chevron)}</span>'
                f"{html.escape(space + word)}"
                f'<span class="t-daidai">{html.escape(dot)}</span>'
                f"{html.escape(rest)}</span>"
            )
        elif line.strip() == "[...]":
            rendered.append(f'<span class="t-ellipsis">{html.escape(line)}</span>')
        elif line.startswith(TERM_HEAD_MARKS):
            rendered.append(f'<span class="t-head">{html.escape(line)}</span>')
        elif status_cls := next(
            (cls for mark, cls in TERM_STATUS_MARKS.items() if line.startswith(mark)),
            "",
        ):
            rendered.append(f'<span class="{status_cls}">{html.escape(line)}</span>')
        elif line.startswith("    genmaster"):
            lead = "    "
            rendered.append(f'{lead}<span class="t-cmd">{html.escape(line[4:])}</span>')
        elif fact := TERM_FACT_LINE.match(line):
            indent, label, gap, value = fact.groups()
            rendered.append(
                f'{indent}<span class="t-label">{html.escape(label + gap)}</span>'
                f"{_inline_status(value)}"
            )
        else:
            rendered.append(_inline_status(line) if TERM_INLINE_STATUS.search(line) else html.escape(line))
    return "\n".join(rendered)


def _window(match: re.Match[str], labels: dict[str, str]) -> str:
    language, text = match[1], _text(match[2])
    if language == "text":
        if not FORM.fullmatch(text):
            return match[0]
        words = [
            f"<b>{html.escape(w)}</b>"
            if re.fullmatch(r"[a-z][a-z-]*", w)
            else _mark_placeholders(w)
            for w in re.split(r"(\s+)", text.strip())
        ]
        return f'<pre class="usage">{"".join(words)}</pre>'
    typed, printed = _split(language, text)
    out = ['<div class="term">']
    if typed:
        lines = "".join(
            f'<span class="{kind}">'
            f'{html.escape(line) if kind == "note" else _command(line, kind == "first")}\n</span>'
            for kind, line in typed)
        copied = "\n".join(line for kind, line in typed if kind in ("first", "more"))
        out.append(f'<div class="typed"><pre>{lines}</pre><button type="button" class="copy" '
                   f'data-copy="{html.escape(copied)}">{html.escape(labels["copy"])}</button></div>')
    if any(line.strip() for line in printed):
        is_genmaster = any(
            kind == "first" and line.startswith("genmaster") for kind, line in typed
        ) or any(line.startswith(TERM_ALL_MARKS) for line in printed)
        shown = _printed(printed, is_genmaster)
        aria = html.escape(labels["output_aria"])
        out.append(f'<pre class="printed" tabindex="0" role="region" aria-label="{aria}">'
                   f"{shown}</pre>")
    return "".join([*out, "</div>"])


def _steps(page: str, nav: list[Any], labels: dict[str, str]) -> str:
    """The strip on a step page: the six steps, with this one marked."""
    steps_key = labels["steps_group"]
    group = next((g[steps_key] for g in nav if steps_key in g), None)
    if group is None:
        return ""
    here = [next(iter(entry.values())) for entry in group]
    if page not in here:
        return ""
    items = []
    for entry in group:
        (title, path), = entry.items()
        number, name = title.split(". ", 1)
        current = ' aria-current="step"' if path == page else ""
        target = "../" + path.removeprefix("how-to/").removesuffix(".md") + "/"
        items.append(f'<li><a href="{target}"{current}><b>{number}</b> '
                     f"<span>{name}</span></a></li>")
    aria = html.escape(labels["steps_aria"])
    return (f'<nav class="steps-strip" aria-label="{aria}"><ol>'
            f'{"".join(items)}</ol></nav>')


def _rows(body: str, page: str, items: list[dict[str, Any]]) -> str:
    """Give each row that begins with a code word an address, and the search an entry for it."""
    entry = next((i for i in items if i["location"] == page), None)
    taken = set(re.findall(r'id="([^"]+)"', body))
    section, title, out, at = "", "", [], 0
    row = WORD if page == "reference/glossary/" else ROW
    for match in re.finditer(r'<h[2-4] id="([^"]+)">(.*?)</h[2-4]>|' + row.pattern, body, re.DOTALL):
        if match[1]:
            section, title = match[1], _text(match[2]).replace("\xb6", "").strip()
            continue
        term = " ".join(_text(match[3]).split())
        if len(term) > 90 or "<a " in match[3] or term.split()[0] in {*GROUPS, "genmaster"}:
            continue
        base = section.removeprefix("genmaster-")
        name = f"{base}-{_slug(term.split()[0] if term.startswith('-') else term)}".strip("-")
        name = name.replace(f"{base}-", f"{base}--", 1) if term.startswith("--") and base else name
        if name in taken:
            continue
        taken.add(name)
        out += [body[at:match.start()], f'<tr id="{name}">', body[match.start() + 4:match.end()]]
        at = match.end()
        # Only the reference answers a search: elsewhere the same word is being used, not defined.
        if entry and page.startswith("reference/"):
            items.append({**entry, "location": f"{page}#{name}", "level": 3, "title": term,
                          "text": f"<p>{html.escape(_text(match[4]).strip())}</p>",
                          "path": [*entry["path"], *([title] if title else [])]})
    return "".join([*out, body[at:]])


def _label(match: re.Match[str], step_th: str) -> str:
    """Name each cell's column, for narrow screens, where a table is shown as a list."""
    names = [_text(n) for n in re.findall(r"<th[^>]*>(.*?)</th>", match[0], re.DOTALL)]
    if len(names) < 3 or names[0] == step_th:
        return match[0]

    def row(found: re.Match[str]) -> str:
        cells = iter(names)
        return re.sub(
            r"<td>", lambda _: f'<td data-column="{html.escape(next(cells, ""))}">', found[0])

    return re.sub(r"<tr[^>]*>.*?</tr>", row, match[0], flags=re.DOTALL)


def _menu(text: str) -> str:
    """Set the names of commands in the menu as code."""
    return re.sub(r"(<span class=\"md-ellipsis\">\s*)(genmaster [^<]*?)(\s*</span>)",
                  r"\1<code>\2</code>\3", text)


def finish(
    root: Path,
    public: Path,
    *,
    lang: str = "en",
    config_name: str = "zensical.toml",
) -> None:
    """Rework every built page in place, and publish the Markdown beside it."""
    labels = LOCALE_LABELS[lang]
    cfg = tomllib.loads((root / config_name).read_text(encoding="utf-8"))["project"]
    docs = root / cfg["docs_dir"]
    site = public / Path(cfg["site_dir"]).relative_to("site/public")
    nav = cfg["nav"]
    index = site / "search.json"
    search = json.loads(index.read_text(encoding="utf-8"))
    for source in sorted(docs.rglob("*.md")):
        name = source.relative_to(docs)
        if name.parts[0] == "dev":
            continue
        (site / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, site / name)
        address = "" if name.name == "index.md" else f"{name.with_suffix('')}/"
        built = site / address / "index.html"
        text = built.read_text(encoding="utf-8")
        start, end = text.index("<article"), text.index("</article>")
        body = BLOCK.sub(lambda m: _window(m, labels), text[start:end])
        body = SHORT.sub(lambda m: f'<code class="whole">{m[1] or m[2]}</code>', body)
        body = re.sub(r"<code>[^<]*</code>", lambda m: OPTION.sub(
            r'<span class="whole">\1</span>', m[0]), body)
        body = _rows(body, address, search["items"])
        body = re.sub(r"<table>.*?</table>", lambda m: _label(m, labels["step_th"]), body, flags=re.DOTALL)
        result_label = labels["result"]
        body = body.replace(
            f"<p><strong>{result_label}</strong>",
            f"<p>{LEAD}{result_label}</strong>",
        )
        for heading, kind in ((labels["step_th"], "job"), (labels["sends_th"], "facts")):
            body = re.sub(rf"<table>(?=\s*<thead>\s*<tr>\s*<th>{re.escape(heading)}</th>)",
                          f'<table class="{kind}">', body)
        if lang == "zh":
            for en_title, zh_title in ADMONITION_TITLES_ZH.items():
                body = body.replace(
                    f'<p class="admonition-title">{en_title}</p>',
                    f'<p class="admonition-title">{zh_title}</p>',
                )
        body = body.replace("<h1", _steps(str(name), nav, labels) + "<h1", 1)
        copy = f"../{name.name}" if address else name.name
        body += f'<p class="as-text"><a href="{copy}">{html.escape(labels["as_markdown"])}</a></p>'
        head = f'<link rel="alternate" type="text/markdown" href="{copy}"></head>'
        built.write_text(
            _menu(text[:start] + body + text[end:]).replace("</head>", head, 1),
            encoding="utf-8",
        )
    # Adjust relative font URLs in docs.css when the docs site sits deeper than site/public/docs/.
    css_path = site / "assets/docs.css"
    if css_path.is_file():
        depth = len((site / "assets").relative_to(public).parts)
        if depth != 2:
            rel_fonts = "../" * depth + "fonts/"
            css_path.write_text(
                css_path.read_text(encoding="utf-8").replace("url(../../fonts/", f"url({rel_fonts}"),
                encoding="utf-8",
            )
    # Pages kept for old links would answer a search with another page of links.
    old = ("cli-reference/", "guide/")
    search["items"] = [i for i in search["items"] if not i["location"].startswith(old)]
    search["config"]["separator"] = SEARCH_SEPARATOR
    # A word near the start of a title counts for more, and every command starts with the same one.
    for item in search["items"]:
        item["title"] = re.sub(r"</?code[^>]*>", "", item["title"])
        if item["title"].startswith("genmaster ") and item["level"] == 2:
            item["title"] = item["title"].removeprefix("genmaster ")
            item["text"] += f"<p>genmaster {item['title']}</p>"
    index.write_text(json.dumps(search, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    if lang == "en":
        # The index for agents, at the root of the site. Its links to docs/ work there unchanged.
        llms = re.sub(r"\]\((?!docs/(?!dev/)|https:)", f"]({SOURCE}", (root / "llms.txt").read_text())
        (public / "llms.txt").write_text(llms, encoding="utf-8")
