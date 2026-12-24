# D-001 — before and after

Lines marked `-` are 0.3.0, `+` are this delta, and the rest did not change. The screens come from
both programs run against a local stand-in.

## Setup: the recipe's questions

The questions about the project and the key did not change.

```diff
 Prompt mode
-Instructions file
+Prompt file
 Add user suffix file?
-Choose CSV fields for each prompt
+Choose the columns to send
 Which columns hold files to attach?
-Per-row provider options column
+Extra settings column
 Customize generation settings?
 API format
-Structured JSON output?
+Structured output?
 Schema mode
 Schema file
 Model
 Base URL
 Max output tokens
 Thinking level
 Media resolution
 Concurrency
 Retry count
-Seconds to wait for each answer
+Seconds to wait for each response
 API key environment variable
 Save this recipe?
```

## A recipe, as `recipe show` prints it

```diff
 ◆ GenMaster · Recipe
 ◉ Recipe
-  Project                  review
-  Recipe                   v2
-  Prompt mode              customized
-  Instructions file        system_prompt.txt
-  User template            prompt.txt
-  Fields                   title, abstract
-  Attachment columns       –
-  Provider options column  options
-  Structured               no
-  Schema                   –
+  Project                review
+  Recipe                 v2
+  Prompt mode            customized
+  System prompt file     system_prompt.txt
+  User prompt file       prompt.txt
+  Columns to send        title, abstract
+  Attachment columns     –
+  Extra settings column  options
+  Structured output      no
+  Schema                 –
 ⚙ Generation
-  API format            openai-chat
-  Model                 stub
-  Base URL              http://127.0.0.1:8765/v1
-  API key variable      OPENAI_API_KEY
-  Max output tokens     –
-  Thinking level        –
-  Media resolution      –
-  Concurrency           1
-  Retries               0
-  Wait for each answer  120 s
-  Strict schema         no
-  Extra body            {'seed': 4}
-  Assets                prompt.txt, system_prompt.txt
+  API format              openai-chat
+  Model                   stub
+  Base URL                http://127.0.0.1:8765/v1
+  API key variable        OPENAI_API_KEY
+  Max output tokens       –
+  Thinking level          –
+  Media resolution        –
+  Concurrency             1
+  Retries                 0
+  Wait for each response  120 s
+  Strict schema           no
+  Extra settings          {'seed': 4}
+  Assets                  prompt.txt, system_prompt.txt
```

## A preview with structured output, and one finished request

```diff
 ◆ GenMaster · Run Preview
 ▶ Run
   Sending  6 of 6 rows from source.csv
   Run      v1-production-20261224-120000 (new)
 ◉ Recipe · v1
   To        openai-chat · stub · http://127.0.0.1:8765/v1
   Key       ✓ OPENAI_API_KEY found in your environment
-  Sends     fields title, abstract · no files
-  Asking    instructions system_prompt.txt
+  Sends     columns title, abstract · no files
+  Prompt    system_prompt.txt
             then suffix user_suffix.txt
-  Answer    JSON, checked against the schema
+  Response  structured output, checked against the schema
   Settings  1 at a time · up to 0 retries
   Request   response_format=json_schema (schema: schema.json)
 ▣ Request · row 0001 of 6, as v1 would send it
-  Instructions
+  Prompt
   │ Decide include, exclude or maybe, with a reason.
   Message  from title, abstract
   │ <TITLE>
   │ Caffeine and memory
   │ </TITLE>
   │
   │ <ABSTRACT>
   │ An RCT of 240 adults.
   │ </ABSTRACT>
   │
   │ Be brief.
-  Answer must match  the schema, in the request
+  Response must match  the schema, in the request
   │ decision: string
   │ reason: string
   Files  none
   Not sent  id = 1, options = (blank)
 ◆ GenMaster · Dry Run
   Dry run — nothing was executed.
 Spending requires the user's approval of this plan. To run exactly this:
 genmaster --workspace genmaster run apply --id ID --yes
```

## A preview in customised mode, with extra settings

```diff
 ◆ GenMaster · Run Preview
 ▶ Run
   Sending  6 of 6 rows from source.csv
   Run      v2-production-20261224-120000 (new)
 ◉ Recipe · v2
   To        openai-chat · stub · http://127.0.0.1:8765/v1
   Key       ✓ OPENAI_API_KEY found in your environment
-  Sends     fields title, abstract · no files
-  Asking    template prompt.txt with title, abstract
-            instructions system_prompt.txt with title
-  Answer    text
-  Settings  1 at a time · up to 0 retries · extra body seed · per-row options from options
+  Sends     columns title, abstract · no files
+  Prompt    user prompt prompt.txt with title, abstract
+            system prompt system_prompt.txt with title
+  Response  free text
+  Settings  1 at a time · up to 0 retries · extra settings seed · extra settings per row from
+            options
   Request   seed=4, rows may add or replace fields from options
 ▣ Request · row 0002 of 6, as v2 would send it
-  Instructions
+  System prompt  from title
   │ Screen "Tea in mice".
   │
-  Message  from title, abstract
+  User prompt  from title, abstract
   │ Title: Tea in mice
   │ A study of mice.
   │
   Files  none
-  Extra fields  {"seed": 4, "temperature": 0.2}
+  Extra settings  {"seed": 4, "temperature": 0.2}
   Not sent  id = 2
 ◆ GenMaster · Dry Run
   Dry run — nothing was executed.
 Spending requires the user's approval of this plan. To run exactly this:
 genmaster --workspace genmaster run apply --id ID --yes
```

## The responses of a run

```diff
-◆ GenMaster · Answers
-  v1-production-20261224-120000: 4 of 6 rows have an answer.
+◆ GenMaster · Responses
+  v1-production-20261224-120000: 4 of 6 rows have a usable response.
-# How the answers fall
+# How the responses fall
   decision  generated::role 4
   reason    generated::role 4
 0001  generated::role · generated::role
       Caffeine and memory
       An RCT of 240 adults.
 0002  generated::role · generated::role
       Tea in mice
       A study of mice.
 0003  [failed_validation]
       A review
       A review ROW-BAD.
 0004  generated::role · generated::role
       Coffee and reaction
       60 adults, crossover.
 0005  generated::role · generated::role
       Decaf
       A case report.
 0006  [failed_request]
       Espresso
       An RCT ROW-FAIL.
```

## One row whose response failed its check

```diff
-◆ GenMaster · Answers
+◆ GenMaster · Responses
   Row 0003 of v1-production-20261224-120000: failed_validation.
 ◇ Your row
   id
   │ 3
   title
   │ A review
   abstract
   │ A review ROW-BAD.
   options
   │
-▣ No answer
+▣ No usable response
   ⚠ Not usable. Structured output is not valid JSON.
   What came back
   │ this is not json at all
```

## The agent's card for settling the recipe

```diff
-**Agree the request**
+**Agree the recipe**
 Each row is <one record>. I’ll keep <key column> to match the results back to your table.
 I’ll send <columns and attached files> to <model> at <service and endpoint>.
-<Which columns stay local>. The answer will contain <fields and what each means>.
+<Which columns stay local>. The response will contain <fields and what each means>.
 <Complete proposed prompt by role, and schema when used>.
 I recommend <relevant settings and execution route> because <reason tied to your task>.
 <Key found in this project's key file / your environment, or how you will enter it>.
-The pilot will check <specific signs of a usable answer>.
+The pilot will check <specific signs of a usable response>.
-Does the proposed wording and answer format fit what you need? If you'd like anything
+Do the proposed prompt and response format fit what you need? If you'd like anything
 changed, tell me which part. <Ask separately for any missing input.>
-Once we agree the design, I'll show a preview and ask before sending rows.
+Once we agree the recipe, I'll show a preview and ask before sending rows.
```

## The agent's Send card

```diff
 **Send <n> rows**
 | | <This pilot / The full run / This retry> |
 |---|---|
 | **Rows** | <which rows>, of <total> |
 | **Requests** | <n> initial requests, one per row, sent now — or: as a supported provider batch, collected later |
 | **Possible charges** | <n distinct selected rows may already have cost money>; actual billing is unverified — resume previews only |
 | **Last failure reasons** | <reason: count>; latest failure for each selected failed row — resume previews only |
-| **Sent per row** | <fields>; <attachment columns>, as the files themselves |
+| **Columns sent** | <columns>, for each row; <attachment columns>, as the files themselves |
 | **Attachment timing** | files are read when the run executes; keep them unchanged between preview and execution — attachments only |
-| **Instructions** | <prompt files>, by agreed role: "<the opening words of each>…"; literal text or filled for each row as agreed |
-| **Answer format** | <schema file>, checked on every answer — or: free text |
+| **Prompt** | <prompt files>, by agreed part: "<the opening words of each>…"; literal text or filled for each row as agreed |
+| **Response** | structured output, every response checked against <schema file> — or: free text |
 | **Request fields** | <recipe-level forecast from the preview: tuning fields in the request format's own spelling, the schema as its filename, and planned file part types> |
 | **Schema warnings** | <every schema warning from the preview, with its source and schema path> |
 | **Retries** | <additional-call allowance per row>; eligible temporary failures only; additional calls may cost money — synchronous sends only |
-| **Row options** | <column>: approved settings may add or replace provider fields per row |
+| **Extra settings** | <column>: approved settings may add or replace provider fields per row |
 | **To** | <model> at <endpoint> |
 | **Key** | <VARIABLE>, found in <this project's key file / your environment> (not shown) — or: not found, so nothing can run yet |
 | **Cost** | your provider's price for the selected requests and any additional retry calls; GenMaster does not estimate it |
 <what happens after it runs>
 <Ask for approval of these requests and their possible charges. For example:
-“Shall I send these three rows so you can see how the answers look? If you'd like to
+“Shall I send these three rows so you can see how the responses look? If you'd like to
 check or change anything first, I'll keep the preview here.”>
```

## The agent's Results card

```diff
-**Check the answers**
+**Check the responses**
-The pilot returned <n> answers out of <n> rows; <n> failed, for <reason>.
+The pilot returned <n> usable responses out of <n> rows; <n> failed, for <reason>.
-| Row | Input | Answer |
+| Row | Input | Response |
 |---|---|---|
-| <source key> | <permitted source text or attachment excerpt> | <actual answer or failure> |
+| <source key> | <permitted source text or attachment excerpt> | <actual response or failure> |
 <What meets the agreed criteria, and any observed problem>.
 I recommend <continuing / a specific revision> because <what these results show>.
 This pilot checks these examples; it does not establish accuracy across the table.
-Do these answers look right to you, or would you change something before we continue?
+Do these responses look right to you, or would you change something before we continue?
 If you're happy with them, I'll prepare a preview for the remaining rows for you to review.
```

## The home page: every sentence and label that changed

```diff
-Agree the request
+Agree the recipe
-Sent for each
+Columns sent
-Shall I send these four, so you can see how the answers look?
+Shall I send these four, so you can see how the responses look?
-Check the answers
-Four answers, and all of them fit the schema.
+Check the responses
+Four responses, and all of them fit the schema.
-All 12 papers have an answer: 3 include, 7 exclude, 2 maybe. The Excel file has them beside your original data.
+All 12 papers have a response: 3 include, 7 exclude, 2 maybe. The Excel file has them beside your original data.
-Check those answers
+Check those responses
-# Set up a recipe, and add your key? Recipe name paper-screener? Instructions file prompt.txt? Choose CSV fields for each prompt title, abstract? Structured JSON output? Yes? Schema file schema.json? Model gemini-helium? Store an API key for this project now? Yes? GEMINI_API_KEY ********✓ Setup complete
-# Try four papers. It shows what it will send, then asks$ genmaster run start caffeine-review --limit 4 Sending 4 of 12 rows from source.csv (the first 4) To gemini · gemini-helium Key ✓ GEMINI_API_KEY found in the project's .env Sends fields title, abstract · no filesRun 4 jobs? [y/N]: yJobs ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ 4 / 4✓ 4 succeeded ✗ 0 failed
-# Save those four answers, and read them beside your data$ genmaster run export caffeine-review screening --allow-partial --format csv Rows completed 4 · pending 8
+# Set up a recipe, and add your key? Recipe name paper-screener? Prompt file prompt.txt? Choose the columns to send title, abstract? Structured output? Yes? Schema file schema.json? Model gemini-helium? Store an API key for this project now? Yes? GEMINI_API_KEY ********✓ Setup complete
+# Try four papers. It shows what it will send, then asks$ genmaster run start caffeine-review --limit 4 Sending 4 of 12 rows from source.csv (the first 4) To gemini · gemini-helium Key ✓ GEMINI_API_KEY found in the project's .env Sends columns title, abstract · no filesRun 4 jobs? [y/N]: yJobs ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ 4 / 4✓ 4 succeeded ✗ 0 failed
+# Save those four responses, and read them beside your data$ genmaster run export caffeine-review screening --allow-partial --format csv Rows completed 4 · pending 8
-Check those answers
+Check those responses
-You see a few answers beside your data, then decide.
+You see a few responses beside your data, then decide.
-Agree the request
+Agree the recipe
-$ genmaster setup? Recipe name paper-screener? Instructions file prompt.txt? Choose CSV fields for each prompt title, abstract? Structured JSON output? No? Model gemini-helium? Concurrency 5? Retry count 3? Save this recipe? Yes
+$ genmaster setup? Recipe name paper-screener? Prompt file prompt.txt? Choose the columns to send title, abstract? Structured output? No? Model gemini-helium? Concurrency 5? Retry count 3? Save this recipe? Yes
-Checks structured outputagainst your schema, and sets bad answers aside
+Checks structured outputagainst your schema, and sets bad ones aside
-A recipe can be as simple as a prompt and the columns to send. GenMaster sends your prompt with each paper’s title and abstract, one paper at a time. The model replies in plain text, and its replies become a new column when you export.
+A recipe can be as simple as a prompt and the columns to send. GenMaster sends your prompt with each paper’s title and abstract, one paper at a time. The model responds in plain text, and its responses become a new column when you export.
-Plain text is easy to read but hard to sort or count. Add a schema that names the fields you want, such as a decision and a reason, and each becomes its own column when you export. An answer that doesn’t fit is marked as failed, and you can send that paper again.
+Plain text is easy to read but hard to sort or count. Add a schema that names the fields you want, such as a decision and a reason, and each becomes its own column when you export. A response that doesn’t fit is marked as failed, and you can send that paper again.
-the answer, added when you export
+the response, added when you export
-Answer
+Response
-puts every answer in a file
+puts every response in a file
-puts every answer in a file
+puts every response in a file
-your schema: the only answers allowed
+your schema: the only responses allowed
-puts every answer in a file
+puts every response in a file
-puts every answer in a file
+puts every response in a file
-puts every answer in a file
+puts every response in a file
-Your first prompt is rarely the one you keep. Save each version as a recipe, run them on the same papers, and see which answers change before you run everything.
+Your first prompt is rarely the one you keep. Save each version as a recipe, run them on the same papers, and see which responses change before you run everything.
-This run of twelve papers met a busy provider, an answer with a field missing and a dropped connection, and was then stopped. One resume finished it.
+This run of twelve papers met a busy provider, a response with a field missing and a dropped connection, and was then stopped. One resume finished it.
-no reply, so it asks before resending
+no response, so it asks before resending
-1answered
-2answered
-3answered
+1received
+2received
+3received
-5answered
+5received
-7answered
-8answered
-9no reply
-10answered
+7received
+8received
+9no response
+10received
-6answered
+6received
-9answered
+9received
-11answered
-12answered
+11received
+12received
-events.jsonl, with each request, answer and error
+events.jsonl, with each request, response and error
-Failed answers and errors are kept too. Resume a run, and only the unfinished papers are sent.
+Failed responses and errors are kept too. Resume a run, and only the unfinished papers are sent.
-Start with a few items, check the answers, then run the rest.
+Start with a few items, check the responses, then run the rest.
-The papers and answers are made up for this page. Commands and output come from GenMaster itself, run against a stand-in for the provider, and are shortened.
+The papers and responses are made up for this page. Commands and output come from GenMaster itself, run against a stand-in for the provider, and are shortened.
```
