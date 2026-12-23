# Website and documentation follow-ups

Status: open items from the first public website and the README, guide and tutorial. Each needs
its own approval. The website redesign spec and the public communication plan are in git
history (`git log --diff-filter=D --name-only -- docs/`).

## Website

- **`DESIGN.md` and `.impeccable/` describe an earlier page.** They record the "coding sheet"
  look. The published page uses a different one, which so far is described only in the
  comments of `site/style.css`: shades of Deep Ai on near-white, Archivo and STIX Two Text, dark
  windows for software, a white sheet for the reader's spreadsheet, orange for handwriting and
  the logo.
- **Not tested in Safari or Firefox, or with a screen reader.** Checks so far used Chrome with
  simulated scrolling, at widths from 320 to 1920 pixels and with reduced motion.
- **Two sections are taller than a 1280×800 window:** the prompt comparison and the errors
  section. The arrows in the right margin reach the rest.
- **Recordings name GenMaster 0.2.0.** After a release that changes command output, run
  `site/record.py` and `site/save_recipes.py`, rebuild, and update the version in the footer.

## README and package page

- The README keeps a text heading until a release contains a banner. PyPI needs an absolute
  image address pinned to that release's tag. The banner artwork belongs to the owner.
- The new README reaches PyPI with the next release.
