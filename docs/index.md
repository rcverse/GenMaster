# GenMaster documentation

GenMaster runs the same task on every row of your data with a language model, one request for each
row, and puts the answers back beside the rows. People use it to screen papers, code survey
answers, sort support tickets and pull facts out of documents.

You save the task once as a recipe: the prompt, the columns to send, the model and how to run it.
You try the recipe on a few rows, read the answers, and then run the rest. GenMaster shows you what
it will send before it sends anything, and keeps a record of every request and answer on your own
disk.

You can work in two ways. A coding agent can run GenMaster for you while you describe the task and
make the decisions. Or you can type the commands yourself. Both use the same files, so you can
change over at any point.

## Start here

- [Install and first run](install.md) takes you from nothing to one exported result.
- [The tutorial](tutorial.md) works through a complete task: twelve abstracts, a trial on four, the
  answers checked, the rest run and exported.
- [Work with a coding agent](how-to/agent.md) explains what an agent does with GenMaster and what
  it asks you.

## Find your way around

- **Understand** explains [how the parts fit together](concepts.md) and
  [what is sent, what it costs and what GenMaster cannot do](data-and-cost.md).
- **How to** has one page for each task, such as [writing a recipe](how-to/recipe.md),
  [getting structured answers](how-to/structured-answers.md) or
  [dealing with rows that failed](how-to/failures.md).
- **Look up** lists every command, for [setup](commands/workspace.md),
  [projects](commands/project.md), [recipes](commands/recipe.md), [samples](commands/sample.md) and
  [runs](commands/run.md), and every [setting](reference/settings.md),
  [status](reference/statuses.md), [file](reference/files.md) and
  [error](reference/errors.md).

## About the examples

Most pages use one example: deciding which of twelve invented abstracts belong in a review of
caffeine and cognitive performance. The commands and their output are real. They were recorded with
GenMaster 0.2.0 against a local server that gives scripted answers, which is why some output shows
the address `127.0.0.1`. The answers say nothing about how accurate or fast a model is.

Paths in the output are shortened to `~/caffeine-review`.
