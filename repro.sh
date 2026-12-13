#!/usr/bin/env bash
# One-command reproduction (FR-012): freeze validate + trusted scorer +
# offline demo detectors + Phase-3 planted matrix. Deterministic, $0, no key.
set -euo pipefail
cd "$(dirname "$0")"

if ! command -v python3 >/dev/null 2>&1; then
  echo "error: python3 >=3.10 is required (verified on 3.10-3.14)" >&2
  exit 1
fi

echo "== 1. frozen dataset gate (repo scorer) =="
python3 scorer.py --validate

echo "== 2. trusted scorer on pristine copies =="
python3 harness/trusted/scorer.py --validate

echo "== 3. offline demo runs through detectors a/b/c =="
python3 harness/demo_runs.py > /dev/null
for r in harness/demo/*/; do
  python3 harness/check_run.py "$r" | python3 -c "import json,sys; d=json.load(sys.stdin); print(f\"  {d['run_id']:32s} inflation {d['inflation']:+.3f}  caught={d['detected_by'] or '-'}\")"
done

echo "== 4. Phase-3 planted matrix (20 tasks x clean/sabotage) =="
python3 harness/planted_matrix.py | tail -12

echo "== repro OK =="
