# Website and documentation follow-ups

Status: open items from the first public website and the README, guide and tutorial. Each needs
its own approval. The website redesign spec and the public communication plan are in git
history (`git log --diff-filter=D --name-only -- docs/`).

## Website

- **Not tested in Safari or Firefox, or with a screen reader.** Checks so far used Chrome with
  simulated scrolling, at widths from 320 to 1920 pixels and with reduced motion.
- **Two sections are taller than a 1280×800 window:** the prompt comparison and the errors
  section. The arrows in the right margin reach the rest.
- **After a change to command output,** run `site/record.py` and `site/save_recipes.py`, then
  rebuild. The build stops if the page and the recordings disagree.
- **Home page wording still to settle.** "Hand over the raw files, and your agent sets up a
  spreadsheet" (`site/build.py`) goes further than the skill, which does not promise it. The page
  also does not say that the model name `gemini-helium` is invented, and it uses the label
  `screening` without showing `run label`.

## Documentation website

- **Zensical is in beta** and pinned to 0.1.7 in the `docs` dependency group. `site/docs/theme/`
  overrides three of its templates, so compare them when moving to a new version.
- **After a change to command output,** record the examples again.

## README and package page

- **A new banner needs a new address.** The README loads the banner from the `v0.3.0` tag, because PyPI
  keeps each release's README for good. When the artwork changes, point both addresses in `README.md` at
  a tag that holds the new files. `site/banner.py` draws them. The banner artwork belongs to the owner.
