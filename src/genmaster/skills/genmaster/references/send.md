# Show the saved preview and ask for Send

Read this before asking for any provider-send approval: a trial, pilot, full run, resume,
retry or sample comparison. Ask in the user's words, as `conversation.md` describes. A design decision
and acceptance of pilot responses each lead to a preview; the Send card asks about that
preview's requests and transfer of data.

## Show every preview as the Send card

Summarise the saved preview so the user can judge it. Use a short paragraph or bullets for a simple
send and a table when it helps compare recipes or settings. The fields below show what to cover.
Take the request details from the preview's own output. When it lists several recipes, give each its
own rows from Columns sent to Key.

**Rows and requests.** The preview's counts, recipes, files and request fields describe the rows of this
send. When `unsendable_rows` is not empty, those rows will fail before anything is sent for them: say how
many and why in the Rows row, and offer to correct the data first. When you left out file names or recipe
values, give the count and the command that shows the user the rest.

**Prompt and Response** name the prompt and schema files the user agreed at 📋 Agree the task.

- The preview's prompt mode, structured setting, model and relevant settings must match the agreed design.
- Use the preview's role facts to identify each prompt file, user prompt or suffix and its columns, and
  match admitted or frozen filenames to the agreed originals.
- Name each prompt file (system prompt and user text are both sent) by its name and its opening words,
  never the whole prompt.
- When `prompt_roles.schema_block` names a file, disclose that its schema block is appended to the prompt
  part the preview names, the system prompt in customised mode, and carry the schema delivery mode into
  Response. When the recipe has no system prompt, the schema block becomes the system prompt; say so.

**Columns sent** uses the actual sent-column union, not just the authored selection.

**Request fields** is the preview's recipe-level forecast, using the names to check in the chosen
provider's documentation.

**Extra settings.** Approved extra settings from a column may add or replace provider fields per row;
disclose their column and that effect on the card. Leave the row out when the recipe sets no column for
them.

**Schema warnings.** Carry any onto the card with their source and path. They are advisory findings, not
proof that the chosen endpoint or model will reject or enforce the schema. Leave the row out when there
are none.

**Attachments.** Include Attachment timing: files are read when the run executes; keep them unchanged
between preview and execution. The saved preview binds their paths. If their contents change, ask for a
fresh preview and approval before execution. A row that the preview said would not be sent stays behind
even if its missing file appears; it fails unsent, and a resume preview offers it again.

When the chosen API format uploads files to the provider's own file storage, say so too, with how long
they stay: GenMaster asks for their deletion after the request, or for a batch when it is refused or
`run batch-collect` finds that it has ended, and the provider's own limit applies to whatever is left.
GenMaster's page `docs/data-and-cost.md` gives that limit and its source.

**Key** comes from `credential_configured` and `credential_source`. For `not_needed`, write "none needed for an
address on this computer", and in **Cost** that any charge depends on the program at that address, which can
pass a request on to a hosted model. When `missing_keys_outside_send` names
a recipe, only the table's other rows use it, but nothing can run until its key is set; say so.

**Check one finished request.** When the user has allowed you to read every sent column of a row, add
`--show-row N` to the preview command and check it yourself: every placeholder filled, no blank column that
matters, the right files. Offer to show it to them. It prints row text, so leave it out under names-only
or counts-only permission.

For synchronous requests, the Retries row uses each recipe's retry_count: the maximum
additional calls per row for eligible temporary failures. Additional calls may cost money;
request counts name the selected rows, and the retry allowance is part of this approval.
For provider batch, omit that row and state that an uncertain submission is not automatically
resubmitted. Collection retrieves existing work.

```
**Send <n> rows**

| | <This pilot / The full run / This retry> |
|---|---|
| **Rows** | <which rows>, of <total> |
| **Requests** | <n> initial requests, one per row, sent now — or: as a supported provider batch, collected later |
| **Possible charges** | <n distinct selected rows may already have cost money, rows of an ended batch included>; actual billing is unverified — resume previews only |
| **Last failure reasons** | <reason: count>; latest failure for each selected failed row — resume previews only |
| **Columns sent** | <columns>, for each row; <attachment columns>, as the files themselves |
| **Attachment timing** | files are read when the run executes; keep them unchanged between preview and execution — attachments only |
| **Prompt** | <prompt files>, by agreed part: "<the opening words of each>…"; literal text or filled for each row as agreed |
| **Response** | structured output, every response checked against <schema file> — or: free text |
| **Request fields** | <recipe-level forecast from the preview: tuning fields in the request format's own spelling, the schema as its filename, and planned file part types> |
| **Schema warnings** | <every schema warning from the preview, with its source and schema path> |
| **Retries** | <additional-call allowance per row>; eligible temporary failures only; additional calls may cost money — synchronous sends only |
| **Extra settings** | <column>: approved settings may add or replace provider fields per row |
| **To** | <model> at <endpoint> |
| **Key** | <VARIABLE>, found in <this project's key file / your environment> (not shown) — or: not found, so nothing can run yet |
| **Cost** | your provider's price for the selected requests and any additional retry calls; GenMaster does not estimate it |

<what happens after it runs>

<Ask for approval of these requests and their possible charges. For example:
“Shall I send these three rows so you can see how the responses look? If you'd like to
check or change anything first, I'll keep the preview here.”>
```


End the turn with the question. Apply the saved ID only after the user's explicit
approval of that preview, following `SKILL.md`. If they want to wait, record the decision
and leave the preview unused.
