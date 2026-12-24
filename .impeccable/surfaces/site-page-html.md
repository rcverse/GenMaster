---
version: 1
slug: "site-page-html"
primary_target: "site/page.html"
related_targets: ["site/style.css","site/page.js","site/build.py"]
---

# Surface brief: GenMaster website

Scope: the public home page, https://rcverse.github.io/GenMaster/. Look: `DESIGN.md`.
Mode: Persuade.
Audience: people who know what an API and a coding agent are, and who have the same LLM task to run on many items.
Job: a cold visitor sees what GenMaster replaces (another one-off script), understands that a recipe is their saved setup, watches one work, and starts, with an agent or in the terminal.
Order: headline, how to start and a demonstration; what the agent skill does; two ways to make a recipe; what can be added to one; comparing prompts; errors and records; bringing an API key; how to start again.
Proof: twelve made-up caffeine abstracts with scripted answers from `demo/`, and commands, requests and output recorded from GenMaster by `site/record.py` and `site/save_recipes.py` against a local stand-in. The footer says so. No testimonials, counts, benchmarks or prices.
Constraints: every claim is supported by the README and guide. The setup prompt matches the README word for word. Plain words, British spelling, no slogans. Nothing teaches how LLM calls work.
