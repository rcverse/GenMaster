"""Draw the README banner, for light and dark pages, into docs/assets.

    python3 site/banner.py

It needs Google Chrome. The rows are from demo/, like the ones on the home page: invented
abstracts and scripted answers.
"""

import base64
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
CHROME = os.environ.get("CHROME", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
WIDTH, HEIGHT = 1280, 420
ROWS = {"1": "Caffeine and working memory", "3": "Espresso and maze performance in rats",
        "4": "Caffeine and reaction time", "8": "Caffeine and attention in shift workers"}
LOOKS = {"light": ("#264263", "#c04a00", "wordmark-dark.svg"),
         "dark": ("#d3e0ee", "#ffb765", "wordmark.svg")}

answers = {a["id"]: a["answer"] for a in map(json.loads, (ROOT / "demo/answers.jsonl").open())
           if a["version"] == "v2"}


def data(path: Path, kind: str) -> str:
    return f"data:{kind};base64,{base64.b64encode(path.read_bytes()).decode()}"


def page(look: str) -> str:
    ink, pen, mark = LOOKS[look]
    face = "".join(
        f"@font-face{{font-family:{name};font-weight:100 900;src:url({data(HERE / 'fonts' / file, 'font/woff2')})}}"
        for name, file in [("Archivo", "archivo-latin.woff2"), ("Pen", "nanum-pen-script-latin.woff2")])
    wordmark = re.sub(r'\s(width|height)="[^"]*"', "", (HERE / mark).read_text(), count=2)
    rows = "".join(
        f'<tr><td>{title}</td><td class="a"><span class="{answers[i]["decision"]}">'
        f'{answers[i]["decision"]}</span></td><td class="a">{answers[i]["reason"]}</td></tr>'
        for i, title in ROWS.items())
    return f"""<!doctype html><meta charset="utf-8"><style>{face}
* {{ box-sizing: border-box; margin: 0 }} body {{ width: {WIDTH}px; height: {HEIGHT}px; position: relative; font-family: Archivo; color: {ink}; overflow: hidden }}
.mark {{ position: absolute; left: 4px; top: 34px }} .mark svg {{ height: 40px; width: auto; display: block }}
h1 {{ position: absolute; left: 0; top: 118px; font-weight: 620; font-size: 76px; line-height: .93; letter-spacing: -.04em }}
.sheet {{ position: absolute; right: 14px; top: 92px; width: 600px; padding: 14px 18px 16px; background: #fff; color: #1d2b3a; clip-path: polygon(0 1px, 22% 0, 48% 1.4px, 74% .2px, 100% 1px, calc(100% - 1px) 38%, 100% 71%, calc(100% - 1.4px) 100%, 63% calc(100% - 1px), 31% 100%, 0 calc(100% - 1.2px), 1px 55%) }}
.lift {{ filter: drop-shadow(0 0 1px rgb(20 35 55 / .5)) drop-shadow(0 6px 12px rgb(20 35 55 / .16)) }}
table {{ width: 100%; border-collapse: collapse; font-size: 17px; line-height: 1.25 }} td, th {{ padding: 9px 10px; text-align: left; border-bottom: 1px solid #e4eaf0; vertical-align: middle }}
th {{ font-weight: 680; color: #264263; border-bottom-color: #8fa6be }} tr:last-child td {{ border-bottom: 0 }} td:first-child {{ width: 41% }} .a {{ background: #e4eefa; border-bottom-color: #cddcec }}
span {{ display: inline-block; min-width: 76px; padding: 1px 8px 2px; text-align: center }} .include {{ background: #b7c5b3; color: #22351e }} .maybe {{ background: #d3c6a2; color: #40330f }} .exclude {{ background: #d2b7b9; color: #53232a }}
.hand {{ position: absolute; right: 96px; top: 42px; font: 400 31px/1 Pen; color: {pen} }} .hand svg {{ position: absolute; left: calc(100% + 8px); top: 6px; width: 46px; height: 44px }}
</style><div class="mark">{wordmark}</div><h1>Batch LLM jobs<br>without writing<br>another script.</h1>
<div class="lift"><div class="sheet"><table><tr><th>title</th><th class="a">decision</th><th class="a">reason</th></tr>{rows}</table></div></div>
<p class="hand">two columns added by the model<svg viewBox="0 0 46 44" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 9c16-5 30 2 31 27M25 29c4 2 7 5 9 8 1-4 4-8 8-10"/></svg></p>"""


for look in LOOKS:
    out = ROOT / "docs/assets" / f"banner-{look}.png"
    with tempfile.TemporaryDirectory() as folder:
        source = Path(folder) / "banner.html"
        source.write_text(page(look))
        subprocess.run(
            [CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--default-background-color=00000000",
             "--force-device-scale-factor=2", f"--window-size={WIDTH},{HEIGHT}", "--virtual-time-budget=1500",
             f"--user-data-dir={folder}/profile", f"--screenshot={out}", source.as_uri()],
            check=True, capture_output=True, timeout=60)
    print(out.relative_to(ROOT), out.stat().st_size // 1024, "KB")
