<!-- For GHSA-vwjw-8vcw-jch8. Not sent anywhere. Set 0.7.0 to the release that has the repairs. Suggested severity: low.
     Suggested summary: Data could leave for an address the preview did not name, and text from a table could imitate GenMaster's own output -->
**Affects 0.6.0 and earlier. Repaired in 0.7.0.** Update with `pipx upgrade genmaster`, `uv tool upgrade genmaster` or
`pip install --upgrade genmaster`.

### 1. A redirect or an upload link was followed to another address

A preview names one address. When the service there answered with a redirect to another address, or, for a Gemini file, with an upload link
to one, the row or the file was sent there too. The `Authorization` header stayed behind when the host changed; Gemini's `x-goog-api-key`
went along on a redirect.

It takes a service that passes requests on, such as a gateway that hands uploads straight to Google. It has not been seen with the
default address of Google or OpenAI. A service that means harm gains little by it, because it already receives the row and the key.

**Repaired:** nothing goes to another address. The row fails, and the message names both.

### 2. Collecting a Gemini batch contacted the provider before the saved recipe was checked

If the recipe inside a run's folder was edited after the batch was sent, `run batch-collect` first sent the key and the batch's name to the
address in the edited recipe, and only then refused it.

**Repaired:** the check comes first. It finds a change; it is not a lock. A person who can write to the folder can also change the value
that it compares with, so keep run folders where only people you trust can write.

### 3. A file name could send control codes to the terminal

The names of attached files were printed as they were. A name in a table that someone else made could hide or overwrite what GenMaster
showed. `--output jsonl` was not affected. **Repaired.**

### 4. Text from outside could look like GenMaster's own lines

A column name with a line break, or a provider's error message, could put a line on the screen that read as GenMaster's own.
**Repaired.**

### If you cannot update

- Use the address that a service itself answers at, and only services you trust.
- Do not collect a batch from a run folder that others can write to.
- Look at the column and file names of a table that others made before you run it in a terminal.
