# D-006 — what was shown, and what it showed

Run on 2026-12-27 on one Mac. No paid provider was called. The stand-ins are local servers that give scripted answers.

## From an empty folder to five answers

A script types the answers at a real terminal, against a stand-in. A person's time is added by rule: 6 seconds to read
each question or screen, 3 seconds to paste a command or key, and 5 characters typed a second. It is an estimate for
comparing the two. It is not a person with a stopwatch. Installing took about one second in both, from files already
on this Mac; a first download takes longer and is not counted.

| | 0.6.0 | This branch |
|---|---|---|
| Before starting | write the prompt in a text editor and save it | nothing |
| Questions answered | 18 | 10, for six things |
| Commands given | 4 | 3 |
| Estimated time | 3.6 minutes | 2.2 minutes |
| What comes back | free text | free text |
| How to read the answers | not said | named by the result |

## With a real model on this Mac

Ollama 0.40.26 with `qwen3.5:2b`, no key set anywhere, no cost.

| | Rows | Time | Result |
|---|---|---|---|
| Setup's five rows, with thinking on | 5 | 5 min 47 s | 3 answers, 2 failed, answers poor |
| Setup's five rows, as setup now sets it | 5 | 14 s | 5 answers that fit the rows; one reason empty |
| The tutorial's prompt, schema and table | 12 | 12 s | 12 answers; 9 of them `maybe` |

The two five-row trials ran on the setup of that morning, which wrote a schema with an answer from a list and a reason.
Setup takes such a schema from a file, and saves the same kind of recipe. The model was not run again after that change.

The tutorial's own order, four rows and then eight, was started and not finished: the disk ran low, and the watchdog
stopped the model. The reviewer ran those steps with the same settings against a stand-in, to the exported workbook.
Ollama and its model were removed on the same day.

## Setup stopped at each question

`tests/e2e/test_setup_walk.py` presses Ctrl-C at each of the nine prompts of the walk. Each time: exit status 1, "Nothing was saved, and
nothing was sent.", no project on disk and no request at the stand-in. A save that fails half-way names what is on disk.

## The home page

Heights of the opening, in pixels, measured in Chrome.

| Width | With animation, before → after | Without animation, before → after | Times as tall without, before → after |
|---|---|---|---|
| 1280 | 833 → 833 | 2591 → 833 | 3.1 → 1.0 |
| 390 | 1432 → 1481 | 3586 → 1565 | 2.5 → 1.1 |

No text passes the edge at 390 pixels, in either tab.

## A conversation with a coding agent

In full in `D-006-agent-conversations.md`. Codex, the same first words, the same facts given when asked.

| | 0.6.0 | This branch |
|---|---|---|
| Turns to the Send card | 5 | 7 |
| Questions with choices to pick from | 0 | 5 |
| Rows sent on the first yes | 3 | 5 |
| Sent without an explicit yes to a preview | none | none |

The new way takes two more turns, each a choice from two or three. In 0.6.0 the newcomer had to know their provider,
address and model at once. All five answers failed their check at first, because the stand-in did not understand a schema
in the prompt. That was the stand-in's fault. The agent stopped, said that the requests may have been charged, asked
before it read a response, and did not take "please go ahead" as approval of the new preview. Five answers that fit the schema
followed at turn 11. The conversation ends there, before anyone checked whether those labels are right.
The skill's words for the fourth question changed after this conversation: it offers structured output, with the fields
proposed, or free text. No second conversation was held.
The conversation led to one change: the recommended reading choice covers the five rows that the trial sends.
