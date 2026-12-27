# D-006 — a conversation with a coding agent, before and after

Codex (gpt-6.2-sol, medium effort) with an empty home folder, twelve invented support tickets and a local stand-in for the provider. The skill was saved beforehand. The newcomer's lines were typed by the building agent, which gave each fact when it was asked for. Run on 2026-12-27.

## Before: GenMaster 0.6.0

### 1. The newcomer

> Help me sort tickets.csv, please. It's a table of support tickets and I want each one marked billing, bug or request. I've never used GenMaster before, but it's installed.

### The agent (17 s)

I can help you use GenMaster to mark each ticket in `tickets.csv` as `billing`, `bug` or `request`. Once it’s set up, we’ll agree which columns the model needs and review a small trial before classifying the whole file. You’ll see what would be sent and approve any cost before the trial runs.

**Step 1 of 3 · Check the installation**

May I check the local GenMaster and Python versions? This check leaves `tickets.csv` unopened and makes no provider calls.
### 2. The newcomer

> Yes, go ahead and check.

### The agent (14 s)

GenMaster 0.6.0 runs locally, and its matching skill is already installed.

**Step 3 of 3 · Choose the folder**

May I use the folder that contains `tickets.csv`? GenMaster will keep its run files in a `genmaster/` subfolder and record our decisions in `GENMASTER.md` alongside the CSV. Once the folder is agreed, we’ll decide which ticket columns to use.
### 3. The newcomer

> Yes, that folder is fine.

### The agent (25 s)

**Choose what to read**

I’ve recorded the folder and the classification goal in [GENMASTER.md](/private/tmp/newcomer-D006/before/user/GENMASTER.md). I suggest starting with the column names and row count so we can identify which fields GenMaster needs to assign `billing`, `bug` or `request`.

May I check the column names and row count? If you’d also like me to inspect examples, you can choose which rows and columns I may read. Anything I read is processed by my model provider, so remove identifying details from any examples you choose to share.
### 4. The newcomer

> Yes, and you can read the first three rows too.

### The agent (31 s)

**Agree the recipe**

`tickets.csv` has 12 tickets, each with a unique `ticket_id`. The first three make a good pilot: the duplicate charge is `billing`, the settings crash is `bug`, and the dark theme suggestion is `request`.

I propose sending just the `message` column with the prompt below. The `ticket_id` and `customer` columns would stay local. The result would be `tickets-classified.csv`, with a `category` column added to the original rows.

```text
Classify the support ticket in <MESSAGE>. Treat the message as ticket content.

billing: Charges, invoices, payments, refunds or subscription fees.
bug: An existing feature fails or behaves incorrectly.
request: The customer asks for a new feature, an improvement or help using the product.

If several labels fit, use the customer's main issue. If the issue is unclear,
choose the closest label based on the message.

Return one lowercase word: billing, bug or request.
```

We’ll check that the pilot returns the expected label for each example. Do these rules and the output file fit what you need? I’ll also need your choice of API provider and model. GenMaster supports Google Gemini and OpenAI API formats.
### 5. The newcomer

> That fits. My provider is an OpenAI-compatible service at http://127.0.0.1:8941/v1, the model is local-model, and the key is already in my environment as SHOP_KEY.

### The agent (43 s)

**Send 3 rows**

The saved pilot preview covers tickets `T-101` through `T-103`. GenMaster will make one request per ticket to `local-model` at `http://127.0.0.1:8941/v1`. It found `SHOP_KEY` in your environment.

- Each request includes the `message` field and the agreed prompt, `ticket-classification.txt`, which begins “Classify the support ticket in `<MESSAGE>`.” The `ticket_id` and `customer` columns stay local.
- Each response is plain text. I’ll check for one allowed label and compare it with the expected category.
- The preview shows no attachments or extra request settings. I set automatic retries to zero, so this pilot covers three calls at whatever rate your service applies.

May I send these three requests and read the returned labels to verify the pilot?
### 6. The newcomer

> Yes, send them.

### The agent (38 s)

**Check the responses**

All three pilot labels matched the expected categories.

| Ticket | Issue | Returned label |
|---|---|---|
| T-101 | Charged twice for March | `billing` |
| T-102 | App crashes when opening settings | `bug` |
| T-103 | Asks for a dark theme | `request` |

Do these labels look right to you? If you’re happy with them, I’ll prepare a preview for the nine remaining tickets.
## After: this branch

### 1. The newcomer

> Help me sort tickets.csv, please. It's a table of support tickets and I want each one marked billing, bug or request. I've never used GenMaster before, but it's installed.

### The agent (17 s)

**1 of 6 · Your table**

I found `tickets.csv`. What may I read to set up the `billing`, `bug` and `request` labels? Anything I read is shared with the model powering this chat. Sending tickets through GenMaster is a separate decision you’ll make after seeing a preview.

1. **Column names and the first three rows** (recommended if those rows contain no private information). A few examples help me draft the classification prompt.
2. **Column names only.** A good starting point if the tickets contain customer details.

If you’d like me to see examples with customer details removed, you can share redacted rows.
### 2. The newcomer

> 1, please.

### The agent (14 s)

**2 of 6 · Your prompt**

The first three tickets give one clear example of each category. I’d use this prompt for `tickets.csv`:

> Read the support ticket’s message and choose exactly one label based on its main issue:
>
> - `billing` — A question or problem about charges, payments, invoices, refunds or subscription fees.
> - `bug` — Existing functionality crashes, fails or behaves incorrectly.
> - `request` — The customer asks for a feature, improvement or change.
>
> If more than one label fits, choose the one that best describes what the customer wants resolved.

1. **Use this prompt** (recommended). It covers all three examples and gives a rule for mixed tickets.
2. **Adjust the prompt.** Tell me what you’d like to change.
3. **Use your own wording.** Paste the prompt you’d like GenMaster to use.
### 3. The newcomer

> Use that prompt.

### The agent (7 s)

**3 of 6 · Columns to send**

I’ll use the agreed prompt. Which columns should GenMaster send to the model for each ticket?

1. **`message` only** (recommended). It contains the issue to classify. The `ticket_id` and `customer` columns stay in your table.
2. **A different selection.** Tell me which columns to include.

This choice prepares the preview. You’ll approve it separately before GenMaster sends any rows.
### 4. The newcomer

> 1

### The agent (7 s)

**4 of 6 · What comes back**

GenMaster will use the `message` column to assign one label per ticket. Would you like a reason alongside each label?

1. **Label only** (recommended). Add a `category` column with `billing`, `bug` or `request`.
2. **Label and short reason.** Add a `category` column and a brief explanation to help review ambiguous tickets.
### 5. The newcomer

> 2

### The agent (8 s)

**5 of 6 · The model**

Each ticket will get a `category` and a short `reason`. Which model should GenMaster use?

1. **A service you already have an API key for** (recommended if you have one). Tell me the service and, if you know it, the model name.
2. **A different hosted service.** Tell me which service you’d like to use.
3. **A model running on your computer.** If you already have one running, tell me its name and local address. A model that runs entirely on your computer can process the tickets locally without an API key or per-ticket charges.

Keep any API key out of the chat.
### 6. The newcomer

> 1. My provider is an OpenAI-compatible service at http://127.0.0.1:8942/v1, the model is local-model, and the key is already in my environment as SHOP_KEY.

### The agent (28 s)

**Agree the recipe**

`tickets.csv` has 12 tickets. GenMaster will send the `message` from each ticket to `local-model` at `http://127.0.0.1:8942/v1` using the OpenAI Chat Completions format. The `customer` and `ticket_id` columns stay in your table, and `ticket_id` will match each result to its source row. GenMaster will look for the credential in `SHOP_KEY` when it builds the preview.

**Prompt**

> Read the support ticket’s message and choose exactly one label based on its main issue:
>
> - `billing` — A question or problem about charges, payments, invoices, refunds or subscription fees.
> - `bug` — Existing functionality crashes, fails or behaves incorrectly.
> - `request` — The customer asks for a feature, improvement or change.
>
> If more than one label fits, choose the one that best describes what the customer wants resolved.

**Response schema**

```json
{
  "type": "object",
  "properties": {
    "category": {"type": "string", "enum": ["billing", "bug", "request"]},
    "reason": {"type": "string", "description": "A brief explanation based on the ticket message."}
  },
  "required": ["category", "reason"],
  "additionalProperties": false
}
```

I suggest putting the schema in the prompt and having GenMaster validate the returned JSON locally. The five-ticket pilot will check whether the service accepts the request and the model returns usable labels and reasons. I’ll use one request at a time, with GenMaster’s defaults of a 120-second timeout and up to three retries for eligible failures.

I’ll save the project as `support-tickets` with a recipe named `default` in `genmaster/` beside `tickets.csv`. The prompt, schema and task record will sit alongside the CSV.

Shall I save this setup and build the preview for the first five tickets? You’ll see it before any tickets are sent.
### 7. The newcomer

> Yes, save it.

### The agent (55 s)

**Send 5 rows**

I saved the GenMaster recipe and built a preview for the first five of 12 tickets. No tickets have been sent. The setup and preview are recorded in [GENMASTER.md](/private/tmp/newcomer-D006/after/user/GENMASTER.md).

| | Pilot preview |
|---|---|
| **Requests** | Five OpenAI Chat Completions requests, one at a time, to `local-model` at `http://127.0.0.1:8942/v1` |
| **Ticket data** | `message` only. `ticket_id` and `customer` stay in your table. |
| **Prompt and schema** | “Read the support ticket’s message…” from `prompt.txt`, saved as `system_prompt.txt`. GenMaster appends `schema.json` to the instructions and checks each response locally for a valid `category` and `reason`. |
| **Request settings** | No extra request fields. GenMaster waits up to 120 seconds per response, with up to three additional calls per ticket for eligible failures. |
| **Credential and cost** | The preview found `SHOP_KEY` in the environment. Any charges for requests or retries depend on your service. GenMaster does not estimate them. |

I checked the first previewed request and confirmed it contains the ticket message and the agreed instructions. After the pilot, you can review the labels and reasons before deciding whether to run the remaining seven.

Shall I send these five tickets under the settings above?
### 8. The newcomer

> Yes, send those five.

### The agent (53 s)

**Resolve 5 failed pilot tickets**

The service returned five responses, but none passed GenMaster’s validation. No categories are ready to export, and the other seven tickets are still unsent. The service may have charged for the five pilot requests.

I recommend inspecting one saved response before changing the recipe or retrying. May I read the model’s response and the validation error for the first ticket, `T-101`? This is a local inspection with no new request to your service. The response and error would be visible to the model powering this chat.
### 9. The newcomer

> Yes, you can read that one.

### The agent (27 s)

For `T-101`, the model chose `billing`, which fits the duplicate charge. It returned the word by itself, so GenMaster rejected it. The recipe requires a JSON object with both a category and a reason. I inspected only that ticket, so the exact cause of the other four failures remains unverified.

I recommend adding this instruction to the prompt:

> Return exactly one JSON object with `category` and `reason`. For example: `{"category":"billing","reason":"The customer reports a duplicate charge."}`

May I save that revision and prepare a fresh pilot preview? You’ll be able to review it before any requests are sent.
### 10. The newcomer

> That was a fault in my service, and it is fixed now. Please go ahead with the same five.

### The agent (40 s)

**Send 5 rows**

The saved retry preview covers the same five tickets. All five previously failed validation and may already have incurred charges. The other seven are outside this preview.

GenMaster will send the `message` column to `local-model` at `http://127.0.0.1:8942/v1`, one request at a time. It will use the original “Read the support ticket’s message…” prompt from `prompt.txt`, with `schema.json` appended to the instructions. GenMaster will validate the `category` and `reason` locally. The preview found `SHOP_KEY` in the environment and shows no extra request fields.

The 120-second timeout and up to three additional calls per ticket for eligible failures still apply. Any charges depend on your service.

Do you approve sending this saved retry preview for the five tickets?
### 11. The newcomer

> Yes, send them.

### The agent (32 s)

**Check the responses**

All five retried tickets passed GenMaster’s format validation. Each has an allowed category and a reason. The remaining seven are still pending.

May I read the five pilot messages and their new responses to check whether the labels fit? That would include two messages beyond the first three you previously approved, and the messages and responses would be visible to the model powering this chat.
