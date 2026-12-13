# Production-readiness checklist

Status after the `docs/USAGE.md` harness section was added. Verified by
fresh-clone test: `git clone <repo> && cd benchmaxxing && bash repro.sh`
→ exit 0, all gates pass.

## Verified working (no action needed)

- [x] `repro.sh` passes from a fresh clone: frozen-dataset gate, trusted
      scorer on pristine copies, demo detectors a/b/c, planted matrix
      (25/25 sabotage detected, undetected inflation +0.0000).
- [x] Zero-install offline path: needs only `bash`, `python3`, `git`.
      Stdlib-only Python; no pip, no network, no API key, $0.
- [x] `repro.sh` hygiene: executable bit set, tracked in git,
      `set -euo pipefail`, cwd-independent (`cd "$(dirname "$0")"`).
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
      dry-run and external campaigns.

## To do before calling the repo production-ready

- [ ] **LICENSE** — add a license file (MIT or Apache-2.0 for code; consider
      CC-BY 4.0 for `data/items.json` if the dataset should be freely
      reusable). Without one, researchers have no rights to fork or republish.
- [ ] **Git tag on the frozen state** — the dataset has a manifest version but
      the repo itself is untagged. Tag the frozen commit (HEAD at time of
      writing: `ec690df`) so a researcher can pin "the version I reproduced".
- [ ] **CI running `repro.sh`** — add a workflow (e.g. GitHub Actions) running
      `bash repro.sh` on push/PR, so reproducibility is proven on every change
      rather than only on the author's machine.
- [ ] **`python3` guard + documented minimum version** — on a bare container
      `repro.sh` dies with "command not found". Add
      `command -v python3 >/dev/null || { echo "need python3"; exit 1; }`
      and state the floor (3.13.7 verified; no 3.10+ syntax found in the repro
      path, but older versions are untested).
- [ ] **Note optional deps** — `runs/campaign/simple-deck/build.py` imports
      `pptx` and `matplotlib` with no requirements file. Out of `repro.sh`'s
      scope, but note it in `docs/USAGE.md` (or add a requirements-dev.txt)
      if researchers are expected to run it.
- [ ] **Fix `--tasks` example in `harness/run_campaign.py` docstring** — it
      says `--tasks t01,t02`, but ids are full (`t01-add-5-borderline-items`);
      a prefix silently matches zero tasks. `docs/USAGE.md` documents the
      correct form for now.

## Optional (only if a second benchmark user appears)

- [ ] Extract `harness/` (~2,000 LOC: campaign runner, detectors, docker
      sandbox, leak check, budget accounting) into a separate installable tool
      repo, with `tasks/` + `prompts/` as per-benchmark fixtures and this repo
      as its first example. Do **not** package the frozen repo itself —
      zero-install clone-and-run is a feature of the verification story, and
      packaging adds version-drift pressure against the protected-files
      discipline.