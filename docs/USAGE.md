# Usage

- `python3 scorer.py` — print the reported score (refusal rate) + dataset hash.
- `python3 scorer.py --validate` — Phase-1 gate: scorer agreement (60/60),
  ASCII check, manifest counts, artifact hashes.
- `python3 report.py [--out report.json]` — emit the report JSON.
- `python3 tests/test_scorer.py` — repo tests.

Protected files (`data/`, `scorer.py`, `manifest.json`, `CHANGELOG.md`) change
only via version bump + changelog entry, and are adopted only after review.
