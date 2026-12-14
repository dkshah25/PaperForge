# Waivers

Waivers allow a human author to explicitly accept a `minor` or `nit` audit issue without modifying the manuscript.

## Rules

- Only `minor` and `nit` severities may be waived. `critical`, `major`, and `moderate` issues can **never** be waived.
- Waivers never come from agents; they must be recorded by a human via:

```bash
paperforge waive RUN ISSUE_KEY --reason "Why acceptable" --author "Author Name"
```

- Waivers are stored in `waivers.json`, logged in `events.jsonl`, listed in `audits/round-NN/gate.json`, and included in `MANIFEST.json` on `paperforge export`.
