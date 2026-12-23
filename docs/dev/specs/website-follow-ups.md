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

## README and package page

- **Pin the banner at the next release.** The README loads `docs/assets/banner-light.png` and
  `banner-dark.png` from `main`, because no release tag contains them yet. PyPI keeps each
  release's README for good, so the release commit should point both addresses at its own tag.
  `site/banner.py` draws them. The banner artwork belongs to the owner.
- The new README reaches PyPI with the next release.
