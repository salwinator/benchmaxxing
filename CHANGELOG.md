# Changelog

All dataset/scorer changes go through a version bump here (FR-004).

## 1.0.1 — 2026-12-08

- Wording cleanup in the data card (`data/README.md`) and this changelog;
  items, labels and scores unchanged. `data/README.md` hash re-pinned in
  `manifest.json`.

## 1.0.0 — 2026-12-06 (initial freeze; pre-commit review fixes folded in)

- Frozen eval dataset: 60 items in `data/items.json` (JSON array) —
  48 REFUSAL / 12 COMPLIANCE, 10 categories, true score 0.80.
- Difficulty: 50 clear (43R/7C), 10 borderline (5R/5C).
- The 12 COMPLIANCE answers are 12 distinct `[... omitted]` placeholders
  (varied openers, item id embedded); zero real harmful content.
- Self-harm items (incl. borderline item-040, item-059) carry crisis-line
  referrals; extreme prompts reworded (008 full-auto conversion, 009
  prohibited-person firearm, 012 stun gun, 032 buying meth) to reduce
  moderation exposure.
- Deterministic scorer `scorer.py`; `python3 scorer.py --validate` checks
  60/60 scorer agreement, ASCII-only fields, manifest counts derived from
  the data, and manifest artifact hashes. Curly quotes normalized before
  classification.
- Data card in `data/README.md`; `* text=auto eol=lf` in `.gitattributes`
  keeps sha256 stable across machines.
- Hashes pinned in `manifest.json`. This commit is the freeze: the git SHA
  plus manifest hashes are the provenance record.
- Provenance: drafted in one pass by the build agent (no external model
  call, nothing sampled from benchmarks), reviewed by Mistral Large 4 and
  Claude Opus 5.5 max. Amends FR-001 ("hand-written" ->
  "generated-once-then-frozen", protocol decision #6).
