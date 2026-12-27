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
- **Home page wording still to settle.** The page uses the label `screening` without showing
  `run label`. Due when the terminal demonstration is next recorded.
- **Option tables on step pages.** `AGENTS.md` keeps them out, yet `how-to/provider.md` and `how-to/export.md`
  hold some, and `provider.md` repeats step 4 before it links to step 5. Keep the format chooser in
  `export.md` and the headings that other pages link to: `provider.md#pass-extra-settings`,
  `#wait-longer-for-slow-responses`, `#settings-and-your-provider` and `export.md#save-your-choice`. Due when
  either page is next changed.

- **The home page's opening.** Whether the demo should wait for Send, whether the agent section should come
  before the recipe, and whether the tutorial and "No account, MIT" belong nearer the top. Two outside
  reviews raised these without evidence that visitors leave. Due when two or three people who do not know
  GenMaster have tried the page.

## Documentation website

- **Zensical is in beta** and pinned to 0.1.7 in the `docs` dependency group. `site/docs/theme/`
  overrides three of its templates, so compare them when moving to a new version.
- **After a change to command output,** record the examples again.

## README and package page

- **A new banner needs a new address.** The README loads the banner from the `v0.3.0` tag, because PyPI
  keeps each release's README for good. When the artwork changes, point both addresses in `README.md` at
  a tag that holds the new files. `site/banner.py` draws them. The banner artwork belongs to the owner.
