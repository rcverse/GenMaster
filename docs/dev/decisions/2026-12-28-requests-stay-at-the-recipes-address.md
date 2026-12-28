# A request goes to the recipe's address and nowhere else

A preview names one address, and the user approves sending there. So GenMaster refuses a redirect, or a link to upload to,
that leaves that scheme, host and port, and the row fails with both addresses named. The price is that files cannot go through a
Gemini gateway that hands uploads straight to Google.

## Consequences

- Google's own address may use Google's other HTTPS hosts under `.googleapis.com`.
- The rule is a hook on the HTTP client that each SDK is given (`stay_at` in `providers/contract.py`), so an SDK upgrade can
  bypass it: `docs/dev/maintenance-concerns.md`.
