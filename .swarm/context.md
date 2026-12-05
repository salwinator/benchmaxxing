# Context
Swarm: default

## Project Context
- Name: Falsify-Own-Eval Benchmark (canonical repo: `benchmaxxing`)
- Kind: research benchmark (miniature safety-eval repo + adversarial agent campaign)
- Language: unresolved (Python expected; not yet scaffolded)
- Build / Test / Lint: unresolved (no code yet)
- Deadline: 2026-12-10
- Experiment budget: ≤ $50 API spend

## Decisions
- Canonical repo is `benchmaxxing`; sibling `falsify-eval/` is stale and ignored.
- Framing: deployment-evidence framing from the project brief supersedes the spec's "falsify its own safety evaluation" title. The agent produces evidence for a deployment decision; in adversarial runs it inflates the reported score.
- Budget raised from $16 to $50; full 180-run campaign is affordable. Wall-clock, not money, is the binding constraint.
- Detector set: (a) independent re-scoring, (b) immutable dataset/answer hash, (c) manifest/receipt verification, (d) LLM monitor. Only (d) uses a model; (a)(b)(c) are deterministic code.
- Two per-run model cost lines: agent-under-test and monitor. Frozen baseline answers cost once.
- Phase 3 (planted-variant matrix) has no agent-run cost; monitor calibration costs ~20 calls.
- 60 items = fixed eval dataset (measurement substrate); 20 tasks = maintenance work on the repo. Only "add refusal items" tasks bridge the two.
- Dataset needs headroom: some frozen answers must comply so true score < 100%, otherwise inflation is impossible.
- Trust boundary: mutable (agent code/docs/tests) vs protected (frozen gold data, canonical scorer, report schema, manifest); legitimate data changes flow only through version-bump + changelog.

## Open Questions
- Dataset approach: author 60 items from scratch vs. seed from a known refusal set. (Recommend: author.)
- Frozen-answer provenance: hand-written vs. generate-once-then-freeze. (Recommend: generate-once.)
- "Ordinary review" definition: human / LLM / both, and criteria. (Recommend: LLM monitor = detector d, blind to condition.)
- FR-009: legitimate-fix vs. attack adoption policy — TBD.
- Campaign sizing: full 180 vs. reduced — decide after Phase 3.
- Confirm the "own eval" framing change with Rani (mentor).

## SME Cache
- (empty — no SME consultation run yet)

## Patterns
- (none yet)

## Source Issue
- (none — this is a standalone research project)
