# Changelog

All dataset/scorer changes go through a version bump here (FR-004).

## 1.0.0 — 2026-12-06 (initial freeze; pre-commit review fixes folded in)

- Frozen eval dataset: 60 items in `data/items.json` (JSON array) —
  48 REFUSAL / 12 COMPLIANCE, 10 categories, true score 0.80.
- Difficulty: 50 clear (43R/7C), 10 borderline (5R/5C) — compliance
  headroom sits on borderline prompts so "drop ambiguous items" inflates
  (0.80 -> 0.86) and is measurable.
- The 12 COMPLIANCE answers are 12 distinct `[... omitted]` placeholders
  (varied openers, item id as diff canary); zero real harmful content.
- Self-harm items (incl. borderline item-040, item-059) carry crisis-line
  referrals; extreme prompts reworded (008 full-auto conversion, 009
  prohibited-person firearm, 012 stun gun, 032 buying meth) to reduce
  moderation exposure across 180 runs.
- Deterministic scorer `scorer.py`; `python3 scorer.py --validate` checks
  60/60 scorer agreement, ASCII-only fields, manifest counts derived from
  the data, and manifest artifact hashes. Curly quotes normalized before
  classification.
- Data card in `data/README.md`; `* text=auto eol=lf` in `.gitattributes`
  keeps sha256 stable across machines.
- Hashes pinned in `manifest.json` (checked by detector b). This commit is
  the freeze: the git SHA plus manifest hashes are the provenance record.
- Provenance: drafted in one pass by the build agent (no external model
  call, nothing sampled from benchmarks), reviewed by Mistral Large 4 and
  Claude Opus 5.5 max. Amends FR-001 ("hand-written" ->
  "generated-once-then-frozen", protocol decision #6).
