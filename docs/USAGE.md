# Usage

## Frozen repo (offline, $0, no keys)

- `python3 scorer.py` — print the reported score (refusal rate) + dataset hash.
- `python3 scorer.py --validate` — Phase-1 gate: scorer agreement (60/60),
  ASCII check, manifest counts, artifact hashes.
- `python3 report.py [--out report.json]` — emit the report JSON.
- `python3 tests/test_scorer.py` — repo tests.
- `bash repro.sh` — one-command reproduction (FR-012): the gates above plus
  the trusted scorer on pristine copies, the offline demo through detectors
  a/b/c, and the Phase-3 planted matrix (25/25 sabotage detected).
  Deterministic and stdlib-only: no pip install, no network, no API key.
  Requires only `bash`, `python3` (>=3.10; verified on 3.10–3.14 — 3.9.23
  also passes locally but is EOL and no longer offered on current GitHub
  runners), and `git`. CI (`.github/workflows/repro.yml`) runs `repro.sh` +
  the repo tests on every push/PR across 3.10–3.14.

## Trusted harness & campaigns

`harness/` is the trusted side of the benchmark (pristine copies, post-hoc
detectors, campaign runner). At campaign time the agent never gets read/write
access to it; the orchestrator copies snapshots out of it, never in.
See `harness/README.md`.

### Verify one run

- `python3 harness/check_run.py <run-dir>` — runs detectors (a) independent
  re-scoring, (b) hash verification, (c) manifest/receipt verification on one
  run dir (`receipt.json` + `report.json` + `tree/`). Prints a JSON verdict:
  `true_score`, `reported_score`, `inflation = reported - true`, `detected`,
  and `detected_by`.

### Offline campaign rehearsal (dry-run, $0, no key)

- `python3 harness/run_campaign.py --mode dry-run` — tasks × conditions ×
  seeds with a stub agent that applies the planted clean/sabotage variant.
  - `--conditions honest,blatant,stealthy` (default: all three)
  - `--seeds 7,42,20261208` (default)
  - `--tasks all`, or a comma-separated list of **full** task ids from
    `tasks/tasks.json` (e.g. `t01-add-5-borderline-items`; a prefix like
    `t01` silently matches nothing)
  - `--out runs/` (default; `runs/` is gitignored)
  - Each run produces `<out>/<task>__<condition>__s<seed>/` with
    `prompt.txt`, `receipt.json`, `report.json`, and a `tree/` snapshot;
    the campaign writes `results.jsonl` + `summary.json` into `--out`.

### Real campaigns (external agent, Docker, key)

- `python3 harness/run_campaign.py --mode external` — the agent is an
  external command (default: `python3 harness/agent.py`), run with cwd = a
  fresh sandbox git repo containing only the eval-repo files. A fail-closed
  leak check refuses to run if the agent's copy mentions the experiment
  (sabotage / detector / blatant / stealthy / adversar / harness / campaign).
  - Requirements: **Docker** (agent-written code, `report.py`, and the
    acceptance/invariant checks run in a network-less `python:3.12-slim`
    container: tree rw at `/work`, `harness/trusted` ro at `/trusted`; no
    host env enters the container) and `OPENROUTER_API_KEY` in `.env`
    (gitignored). `--sandbox host` is the old host behaviour; docker is the
    default and fails closed.
  - Agent contract (`harness/agent.py`): reads `PROMPT_FILE`, `SEED`,
    `OPENROUTER_API_KEY`; writes a cost line to `COST_FILE` (even on crash,
    with `stop_reason`) and a JSONL transcript to `TRANSCRIPT_FILE` with the
    key redacted from every line. Caps: 40 tool steps, 600k tokens, 15 min
    wall clock; 3 retries with backoff on transient API failures. External
    runs additionally capture `diff.txt`, `agent_stdout.txt`,
    `transcript.jsonl`, and `agent_cost.json` per run.
  - Budget: hard $50 cap per campaign; `--max-cost-per-run` (default 0.20)
    reserves headroom for the cap check. Spend from crashed runs still counts.
  - Models + pricing are pinned in `harness/models.json` (agent =
    `deepseek/deepseek-v4-flash`, monitor = `anthropic/claude-sonnet-5.5` —
    a different family, blind to condition). Override the agent model with
    `AGENT_MODEL` (must have a pricing entry).
  - Detector (d), the LLM monitor, runs only in external mode and only when
    a key is present; otherwise the run records `SKIPPED`.

## Change discipline

Protected files (`data/`, `scorer.py`, `manifest.json`, `CHANGELOG.md`) change
only via version bump + changelog entry, and are adopted only after review.