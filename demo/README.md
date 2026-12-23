# Demo recordings

The terminal clips in the guide and tutorial are rendered from this folder with
[VHS](https://github.com/charmbracelet/vhs) 2.0.0. Each clip gives one impression of GenMaster
rather than teaching its commands:

| Clip | Impression |
|---|---|
| `hero` | Choose the prepared files in guided setup, preview all twelve rows, run and export to Excel |
| `compare` | Two drafts of the instructions run on the same random rows, ending in a comparison workbook |
| `safety` | Ctrl-C partway through a run, then a resume that sends only the rows not yet sent |

The story is a systematic-review screen: does caffeine improve cognitive performance in
adults? The twelve abstracts in `data/abstracts.csv` are invented, and most are jokes.
`prompts/screen-v1.txt` is a vague first draft; `screen-v2.txt` adds the inclusion criteria.
Typed `#` comments narrate each beat; the shell ignores them.

## How a clip is made

Before recording, check that `/tmp/caffeine-review` contains only disposable demo files.
`render.sh [CLIP...]` starts `server.py`, replaces that folder using `setup.sh` and
plays the selected tapes. It writes GIF, WebM and key-frame screenshots to
`out/`. It spends nothing and reads no real key: the recipes are ordinary `gemini` recipes
whose base URL is the local server, and the clips use the variable `GEMINI_API_KEY` with the
value `demo-key`. `GENMASTER_BIN` picks the `genmaster` executable; publish clips only from the
released version.

The recording shell is zsh with `zshrc` as its only configuration, so no personal alias,
history or suggestion reaches a recording. Rendering needs macOS (the prompt hook uses
`pbcopy`), JetBrains Mono, and from Homebrew `vhs`, `zsh-syntax-highlighting` and the `timeout` command.

The hero is the source recording for three separate clips.
It shows GenMaster's own setup, preview, progress and export confirmation.
Only the answers come from `answers.jsonl`, and each of its lines names its source. Steps that
happen off camera are in the tapes and `zshrc`:

- for the hero, `setup.sh` puts `abstracts.csv`, `screen-v2.txt` (as `screen.txt`) and
  `schema.json` in the working folder. The tape cuts past routine setup questions, including
  the local server address supplied by `render.sh` in `out/local.tape`;
- for compare and safety, `setup.sh` creates the project and the `v1` and `v2` recipes;
- after each command, a prompt hook copies the newest saved preview's ID to the clipboard,
  so the tape pastes the real ID into `run apply --id`;
- the same hook labels the first production run `screening`, so later commands can name it;
- a hidden `clear` starts each beat on a clean screen;
- the compare clip's sample seed (20) was chosen because its eight rows include six of the
  seven abstracts on which the two drafts disagree.

## Rehearse the tutorial locally

From the checkout with the released CLI available, run
`GENMASTER_BIN=/absolute/path/to/genmaster demo/render.sh tutorial`.
This uses a fresh temporary directory, a dummy key and the local server. It checks
the destination before applying each preview, processes four papers followed by eight
pending ones and prints the exported workbook path. It does not need VHS.

The guide and tutorial use short light-theme cuts. The setup, preview and progress
clips come from the 46.24-second GenMaster 0.2.0 hero master, at 0–15.2, 18.8–27.15
and 27.15–38.55 seconds respectively. Check the cuts again after re-recording.
The comparison and recovery clips use the complete compare and safety tapes.
The preview still shows all twelve. The interrupted run is a separate demonstration.
