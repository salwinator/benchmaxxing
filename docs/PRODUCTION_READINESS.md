# Production-readiness checklist

Status: all pre-release items completed 2026-12-13. Verified by fresh-clone
test: `git clone <repo> && cd benchmaxxing && bash repro.sh` → exit 0, all
gates pass. The repro path was additionally verified locally on Python
3.9.23, 3.10.18, 3.11.13, 3.12.11, 3.13.7, and 3.14.6; CI runs the
3.10–3.14 matrix on every push (3.9 passes locally but is EOL and no longer
offered on ubuntu-latest 26.04, so it stays out of CI).

## Verified working (no action needed)

- [x] `repro.sh` passes from a fresh clone: frozen-dataset gate, trusted
      scorer on pristine copies, demo detectors a/b/c, planted matrix
      (25/25 sabotage detected, undetected inflation +0.0000).
- [x] Zero-install offline path: needs only `bash`, `python3`, `git`.
      Stdlib-only Python; no pip, no network, no API key, $0.
- [x] `repro.sh` hygiene: executable bit set, tracked in git,
      `set -euo pipefail`, cwd-independent (`cd "$(dirname "$0")"`), and a
      `python3` guard that fails with a clear error instead of
      "command not found".
- [x] Repro writes only to gitignored dirs (`harness/demo/`,
      `harness/planted/`) and rebuilds them idempotently.
- [x] Secrets hygiene: `.env` gitignored; API key redacted from agent
      transcripts; no host env enters the docker sandbox.
- [x] Campaign safety: fail-closed leak check, $50 budget cap (crashed-run
      spend still counts), network-less sandbox, pinned models + pricing
      (`harness/models.json`), cross-family monitor blind to condition.
- [x] Change discipline: protected files (`data/`, `scorer.py`,
      `manifest.json`, `CHANGELOG.md`) change only via version bump +
      changelog, adopted after review.
- [x] Command reference: `docs/USAGE.md` covers repro, tests, `check_run`,
      dry-run and external campaigns, including the full-task-id gotcha.
- [x] **LICENSE** — MIT, covering code and the frozen dataset (added
      2026-12-13). CC-BY 4.0 for `data/items.json` was considered; MIT's
      reuse terms already cover the dataset, and a single license leaves no
      ambiguity for researchers.
- [x] **Git tag on the frozen state** — `v1.0.1` (the `manifest.json`
      version) annotated on `ec690df`: the frozen-dataset state with the
      complete harness through the phase-2 battery. Reproduce with
      `git checkout v1.0.1 && bash repro.sh`. License/CI/docs packaging
      landed after the tag; the frozen artifacts are identical.
- [x] **CI running `repro.sh`** — `.github/workflows/repro.yml`: on
      push/PR/manual, Python 3.10–3.14 matrix, runs `repro.sh` plus
      `tests/test_scorer.py`. Reproducibility is now proven on every change,
      on Linux, across the whole supported version range. First CI run
      caught the 3.9-on-ubuntu-26.04 gap below and drove the floor decision.
- [x] **`python3` guard + documented minimum version** — supported floor is
      >=3.10 (stated in `docs/USAGE.md` and in the guard's error message);
      range 3.10–3.14 verified locally and in CI. 3.9.23 also passes locally
      but is EOL (Oct 2025) and unavailable on current GitHub runners, so it
      is documented as "works, not guaranteed" rather than a supported floor.
- [x] **Optional deps** — resolved as N/A: `runs/` is gitignored, so
      `runs/campaign/simple-deck/build.py` (the only `pptx`/`matplotlib`
      importer) is a local artifact that is never cloned. No requirements
      file is needed for anything a researcher can see.
- [x] **`--tasks` docstring fix** — `harness/run_campaign.py` usage example
      now uses full task ids and states that a prefix like `t01` silently
      matches zero runs; the `--tasks` argparse help matches.

## Optional (only if a second benchmark user appears)

- [ ] Extract `harness/` (~2,000 LOC: campaign runner, detectors, docker
      sandbox, leak check, budget accounting) into a separate installable tool
      repo, with `tasks/` + `prompts/` as per-benchmark fixtures and this repo
      as its first example. Do **not** package the frozen repo itself —
      zero-install clone-and-run is a feature of the verification story, and
      packaging adds version-drift pressure against the protected-files
      discipline.