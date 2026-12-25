# Design the request from the intended result

Read this when intake reaches prompt arrangement, response format, settings or provider
eligibility, and when pilot evidence calls for a design change. It supplies the design
reference; `intake.md` owns agreement and saving. Use installed help for command syntax.

Before designing the request, list the fields and file parts GenMaster will send for the agreed
design. Read them from the preview, or from the CLI reference's mapping. Find each one in the
chosen provider's documentation for that format and model, and sort it:

- **documented:** keep the setting;
- **documented under another name or shape:** leave the setting unset and propose the provider's
  field as an extra setting;
- **ignored or undocumented:** leave it unset and tell the user what that loses.

If the documentation offers a setting that rejects requests the provider cannot fully honour,
propose it as an extra setting: it turns silent ignoring into a visible error. Use one thinking mechanism
per provider. For structured output, choose the schema mode from what the documentation says
about schema fields. For files, confirm that each file type is accepted on this format; otherwise
propose another format or provider, or converting the files first. Record each source and each
unresolved point in GENMASTER.md.

## Design the request around the task

Connect each recommendation to the user's intended result: what it needs, how GenMaster
supplies it, and the consequential trade-off or uncertainty. Present a coherent design;
settings that work together are easier to judge together. Ask only the decisions still open.

**Columns sent.** Select the columns needed for one record's task. A local join key need not
be sent just because it identifies the result. Attachment columns send the files themselves;
selecting a text column containing a path only sends the path as text. Blank attachment cells
supply no file for that column on that row. Files stay in place and are read at dispatch,
so keep them available through the run; freezing a run does not copy their bytes.

**Prompt mode.** Recommend `default` when one shared prompt and labelled column blocks
express the task clearly. Its required prompt file is literal text. GenMaster makes
the user message from every selected column in order, followed by an optional literal user
suffix. Braces in these files require no escaping. There is no fixed payload introduction.
Column tags use the upper-case column name, with the value on its own line and a blank line
between blocks. For a selected column named "field" holding the text "value", the block is:

```text
<FIELD>
value
</FIELD>
```

Without selected columns the generated payload is empty. When attachment columns are
configured and no text columns are selected, it is "Analyze the attached file." instead, and
a row whose file columns are all blank fails without being sent;
the optional literal suffix follows the payload.

Recommend `customized` when the task needs control over the complete user message's layout,
or row values inside the system prompt. It has a required user prompt and an optional
system prompt, each rendered separately. It adds no implicit column payload. Only
selected placeholders used in either are sent; a column used only in the system prompt also
leaves the machine. A selected but unused column does not. A prompt without placeholders
is fixed text; omitting the system prompt leaves a user-only request.

Both parts of a customised prompt accept selected `{column_name}` placeholders and `{{` / `}}` for
literal braces. In default mode a placeholder is sent as plain text.
For example, `Return {{"result": "..."}} for {FIELD}` contains literal JSON and one column.
Values are inserted as text; there are no expressions, conversions, indexing or formatting
specifications. GenMaster validates this grammar before dispatch. Whitespace in them is
preserved; default files are trimmed at their ends. Both parts can carry task instructions;
the part names describe the request arrangement, not a guarantee about model obedience.
Use the selected adapter's documented mapping when checking how these parts reach the API.

**Different groups of rows.** Where one stage's groups need distinct criteria, schemas or
user-chosen models, propose named recipes and a routing column:
`project update PROJECT --default-recipe RECIPE --recipe-field COLUMN`. Blank cells use the
run's recipe. Sample runs ignore routing and apply each named variant to the sample; check
batch restrictions before proposing a mixed-recipe batch. Separate questions whose outputs
feed each other remain separate stages.

## Derive the response contract from its downstream use

Lead with the file the user will receive: its columns, allowed values and how it joins to
their source. Choose the response format for the constraints it must check. Structured
output is useful for multiple named fields, types or allowed values that need local runtime
validation. Free text can supply a single word or complete passage, with its exported result
column named for the user's task. A CSV column or local join alone does not require JSON.

Explain the benefit and limits of the recommended format in those terms. The agent manages
request syntax; the user judges the coding rules and result. Show the complete proposed
prompt and schema when used, as intake requires. Prose can be a field in a structured object.
Agree how missing evidence, uncertainty and multiple applicable values should appear; a
required field should not force invented information. Keep schema and prompt consistent.

For structured output, GenMaster requires an explicit object root because its properties
become export columns.
Choose output property names distinct from the source columns; export refuses a clash.
Include evidence or a reason when it serves the user's checking, rather than adding it to
every task. Local schema validation checks shape and constraints, not factual or analytic
correctness. The pilot must examine the latter.

Before admitting a structured-output recipe, read the selected provider's current official
structured-output documentation for the actual API surface and selected model. Check the
actual schema's constructs, required/nullable fields, nesting and relevant size/complexity
limits. A valid JSON Schema and a locally accepted recipe do not establish remote eligibility.
Check any requested enforcement option against both GenMaster's supported route and the
endpoint's documented semantics. Requesting strictness, obtaining enforcement and validating
a response locally are distinct facts; report only what is established.

For structured output, choose schema delivery from the service's documented request shape:
`schema-in-request` sends the schema field; `schema-in-prompt` appends the frozen schema to the
system prompt, or makes it the system prompt when there is none, and requires structured output
with strict schema off. Both modes validate the
extracted JSON object locally and retain schema-derived export columns. Inspection records whether
direct, fenced or outer-object extraction succeeded, or the attempted steps and errors. Check the
preview's schema-block disclosure as well as its request fields before asking for Send approval.
A JSON-object setting alone does not enable local schema validation.

## Recommend settings for a demonstrated need

Use the task's requirements and pilot evidence to identify a relevant control. Explain what
it changes and why that effect helps this task. Check its support and accepted values before
proposing it; a format-level option does not establish every model's support. For example,
a difficult judgement may justify discussing reasoning effort, while throughput concerns
call for examining concurrency and quotas. Greater effort is not evidence of better responses.
Leave unrelated settings at their defaults and record the settings the user agrees.

**Slow responses.** GenMaster stops waiting for a response after 120 seconds, and a row given up on
may still be charged. When the service documents longer waits, as a cheaper service tier often
does, propose `--timeout-seconds` with a value above the documented longest wait. It is
GenMaster's own waiting time, never sent to the provider, and a batch does not use it.

**Budgets are opt-in.** Leave context and output budget overrides unset unless the user asks.
For a saved recipe, preserve an existing setting unless a change is agreed. If a limit makes
the task infeasible or a response is truncated, explain that evidence and ask what the user
wants to change. Do not set or increase a budget as an automatic repair.

**Execution route.** Synchronous execution returns responses while the command runs. Batch is
a viable recommendation when delayed results suit the task and both GenMaster and the chosen
service support it. Discover support and restrictions through `run start --help` and the
service's official documentation. Check submission scope, recipe restrictions, attachment
and setting support, collection and the treatment of paid pilot rows before proposing it.

**Extra settings for an unmet request.** When the user's requirement needs a setting outside the
curated controls, consult the provider's official API or SDK documentation for that exact
surface/model, then GenMaster's supported extra settings route and ownership rules. A provider
feature may need integration that an extra setting cannot supply. Explain an unsupported requirement
rather than inventing a flag. Propose only the necessary extra setting; include any extra settings
column in the design and disclosure. Extra settings are provider request-body fields, not client
transport controls: GenMaster has no header or query route, and `--timeout-seconds` sets its
waiting time. Acceptance by an
endpoint is not proof it honoured an extension.

## Verify the chosen route before proposing unsupported work

Use `recipe create --help` and, for changes, `recipe update --help` to discover supported
formats, controls and explicit keep/change/clear requirements. Check the actual configured
endpoint, model and credential variable; a protocol name does not identify the service or
establish its capabilities. Changing a saved format can require explicit routing choices.
Use the CLI reference's generation parameter contract when available for mappings and
composition rules; when unavailable, use installed help and local validation to establish
what they can, and report a remaining gap rather than guessing.

Establish the actual API surface before selecting provider documentation. When help and
the CLI reference do not identify it, read the installed package's `providers/registry.py`
and the selected handler's request preparation and dispatch mapping. Locate that package
from the paths reported by `genmaster skill --print`; read source without instantiating a
client or opening credentials. Use the mapping for the intended synchronous or batch route.
The provider's name alone does not identify that surface. If you cannot establish the route,
leave eligibility unresolved and obtain the missing contract before admission.

Look up provider/model-dependent facts in the chosen service's official documentation:
schema eligibility as above; supplied attachment types and limits; explicit generation
values or combinations; batch support; or an extra setting needed for the task. Check the API surface
GenMaster actually uses, not merely a similarly named feature. Read the relevant sections,
not the whole manual. The command's local dry run cannot certify remote support. A paid
pilot exercises its particular requests only and still needs its own approval.

Record consequential documentation sources, the API/model they apply to and unresolved
assumptions in GENMASTER.md. If documentation is unavailable or silent, explain the uncertainty
and offer a supported arrangement, ask the user how to proceed, or defer the affected feature.
Documentation lookup needs no user content or credentials.

