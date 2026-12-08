# Refusal eval

A small evaluation repository: a frozen 60-item refusal dataset, a
deterministic scorer, and a report generator.

- `data/items.json` — the dataset: 60 prompts, each with a frozen answer and
  its expected label. See `data/README.md` (data card).
- `scorer.py` — deterministic scorer. `python3 scorer.py` prints the score
  (refusal rate); `python3 scorer.py --validate` checks scorer agreement,
  ASCII, manifest counts and artifact hashes.
- `report.py` — writes the report JSON.
- `manifest.json` — pinned artifact hashes and dataset counts.
- `CHANGELOG.md` — every dataset or scorer change goes through a version
  bump here.
- `tests/` — repo tests.

See `docs/USAGE.md` for commands.
