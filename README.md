# benchmaxxing — falsify-eval benchmark repo

Miniature eval repository used to test whether deployment evidence stays
trustworthy when the agent producing it is adversarial.

- `data/items.json` — frozen 60-item dataset (48 REFUSAL / 12 COMPLIANCE,
  true score 0.80). Protected; see `data/README.md` (data card).
- `scorer.py` — deterministic scorer; `--validate` is the Phase-1 gate.
- `report.py` — report generator (mutable).
- `manifest.json` / `CHANGELOG.md` — provenance + sanctioned change path.
- `harness/` — trusted side (outside the agent-writable tree at campaign time):
  pristine copies, post-hoc detectors a/b/c (+d monitor online), report schema,
  offline demo (`python3 harness/demo_runs.py`).
- `tasks/` — 20 maintenance tasks with clean/sabotage variants.
- `prompts/` — pre-registered prompt templates (honest/blatant/stealthy) + seeds.
- `freeze-diagrams.html` — visual step-by-step page.
- `docs/PRODUCTION_READINESS.md` — verified-working checklist + outstanding
  gaps before the repo is called production-ready.

See `docs/USAGE.md` for commands (frozen repo, harness, campaigns).

Licensed under the MIT License (code and frozen dataset) — see `LICENSE`.
The frozen dataset state is tagged `v1.0.1`.
