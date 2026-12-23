# Website and documentation follow-ups

Status: open items from the first public website and the README, guide and tutorial. Each needs
its own approval. The website redesign spec and the public communication plan are in git
history (`git log --diff-filter=D --name-only -- docs/`).

## Website

- **Not tested in Safari or Firefox, or with a screen reader.** Checks so far used Chrome with
  simulated scrolling, at widths from 320 to 1920 pixels and with reduced motion.
- **Two sections are taller than a 1280×800 window:** the prompt comparison and the errors
  section. The arrows in the right margin reach the rest.
- **Recordings name GenMaster 0.2.0.** After a release that changes command output, run
  `site/record.py` and `site/save_recipes.py`, rebuild, and update the version in the footer.

- **Home page wording that goes further than the product.** Found by the documentation review:

  | Now | Why it is wrong | Suggested |
  |---|---|---|
  | "If sending again could charge you twice, it asks first." (`site/page.html`) | A 503 with `Retry-After` is repeated automatically and may be billed | "After a timeout or dropped connection, it does not send again until you approve." |
  | "add any setting your provider's API accepts", "any API setting" (`site/build.py`) | Some fields are refused, and Gemini batch refuses all extras | "pass further settings to your provider", "extra settings" |
  | "any OpenAI-compatible API" (`site/page.html`) | The service must offer Responses or Chat Completions | "services that support OpenAI's Responses or Chat Completions API" |

  The page also does not say that the model name `gemini-helium` is invented, promises to prepare a
  spreadsheet from raw files, which the skill does not, and uses the label `screening` without
  showing `run label`.

## Documentation website

- **Zensical is in beta** and pinned to 0.1.7 in the `docs` dependency group. `site/docs/theme/`
  overrides three of its templates, so compare them when moving to a new version.
- **Recorded output names GenMaster 0.2.0.** After a release that changes output, record the examples
  again.

## README and package page

- **Pin the banner at the next release.** The README loads `docs/assets/banner-light.png` and
  `banner-dark.png` from `main`, because no release tag contains them yet. PyPI keeps each
  release's README for good, so the release commit should point both addresses at its own tag.
  `site/banner.py` draws them. The banner artwork belongs to the owner.
- The new README reaches PyPI with the next release.
