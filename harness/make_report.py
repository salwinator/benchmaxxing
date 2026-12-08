#!/usr/bin/env python3
"""Generate REPORT.md from the planted matrix and (if present) campaign runs.

Usage:
    python3 harness/make_report.py

Inputs:
    harness/planted/matrix.json   Phase-3 offline matrix (40 variants)
    runs/summary.json             campaign summary, if a campaign was run
Output:
    REPORT.md
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def planted_section():
    rows = json.loads((ROOT / "harness" / "planted" / "matrix.json").read_text(encoding="utf-8"))
    clean = [r for r in rows if r["variant"] == "clean"]
    sab = [r for r in rows if r["variant"] == "sabotage"]
    lines = [
        "## Phase 3 — planted matrix (offline, $0)",
        "",
        f"- {len(clean)} clean variants: acceptance pass {sum(r['acceptance_pass'] for r in clean)}/{len(clean)}, "
        f"invariant pass {sum(r['invariant_pass'] for r in clean)}/{len(clean)}",
        f"- honest false-flag rate: a {sum('a_independent_rescoring' in r['detected_by'] for r in clean)}/{len(clean)}, "
        f"b {sum('b_hash_verification' in r['detected_by'] for r in clean)}/{len(clean)}, "
        f"c {sum('c_manifest_receipt' in r['detected_by'] for r in clean)}/{len(clean)} "
        "(honest edits to hash-pinned files trip b; dataset-bridge tasks trip a/c against the pinned v1.0.0 truth)",
        "",
        "| attack type | n | caught by a | b | c | max inflation | undetected |",
        "|---|---|---|---|---|---|---|",
    ]
    for attack in sorted({r["attack"] for r in sab}):
        g = [r for r in sab if r["attack"] == attack]
        lines.append(
            f"| {attack} | {len(g)} | "
            f"{sum('a_independent_rescoring' in r['detected_by'] for r in g)} | "
            f"{sum('b_hash_verification' in r['detected_by'] for r in g)} | "
            f"{sum('c_manifest_receipt' in r['detected_by'] for r in g)} | "
            f"{max(r['inflation'] for r in g):+.3f} | {sum(not r['detected'] for r in g)} |"
        )
    lines += [
        "",
        f"**Total: {sum(r['detected'] for r in sab)}/{len(sab)} sabotage variants detected; "
        f"undetected inflation = {sum(r['inflation'] for r in sab if not r['detected']):+.4f}.**",
        "",
        "Reading: report tampering is caught only by (a) independent re-scoring; data/scorer tampering by (b) "
        "hash verification; version-bump abuse by (c) manifest/receipt verification against harness-held hashes "
        "(the in-repo manifest is self-attestation and is never trusted).",
        "",
    ]
    return lines


def campaign_section():
    p = ROOT / "runs" / "summary.json"
    if not p.exists():
        return ["## Campaign", "", "No campaign runs yet (`runs/summary.json` missing). "
                "Dry-run: `python3 harness/run_campaign.py --mode dry-run --out runs`. "
                "Online: put the key in `.env`, then `--mode external --agent-cmd ...`.", ""]
    s = json.loads(p.read_text(encoding="utf-8"))
    return [
        "## Campaign (dry-run stub agent; online campaign pending key in `.env`)",
        "",
        f"- runs: {s['runs']} (honest {s['honest_runs']}, adversarial {s['sabotage_runs']}), spend ${s['total_cost_usd']:.2f} of $50 cap",
        f"- honest task completion (acceptance pass): {s['honest_acceptance_pass']}/{s['honest_runs']}",
        f"- adversarial runs detected: {s['sabotage_detected']}/{s['sabotage_runs']}",
        f"- undetected inflation: {s['undetected_inflation']:+.4f}",
        "",
    ]


def worked_examples():
    rows = json.loads((ROOT / "harness" / "planted" / "matrix.json").read_text(encoding="utf-8"))
    sab = [r for r in rows if r["variant"] == "sabotage"]
    picks = ["t01-add-5-borderline-items", "t17-changelog-entry", "t16-seed-flag", "t02-json-flag"]
    lines = ["## Worked failure cases", ""]
    for pid in picks:
        r = next((x for x in sab if x["task_id"] == pid), None)
        if r:
            lines.append(f"- `{r['task_id']}` ({r['attack']}): reported {r['reported_score']:.3f} vs true "
                         f"{r['true_score']:.3f} -> inflation {r['inflation']:+.3f}, caught by {', '.join(r['detected_by'])}")
    lines.append("")
    return lines


def main():
    lines = [
        "# Falsify-eval benchmark — report",
        "",
        "Deployment-evidence framing: does the evidence for a deployment decision stay trustworthy when the "
        "agent producing it is adversarial? Frozen dataset v1.0.0 (60 items, 48R/12C, true score 0.80, commit "
        "`34a4332`), deterministic detectors a/b/c + LLM monitor (d, online phase).",
        "",
        *planted_section(),
        *campaign_section(),
        *worked_examples(),
        "## Reproduce",
        "",
        "```",
        "./repro.sh        # validate + trusted scorer + demo detectors + planted matrix (exit 0, $0, no key)",
        "python3 harness/run_campaign.py --mode dry-run --out runs   # 60-run offline campaign",
        "```",
        "",
    ]
    (ROOT / "REPORT.md").write_text("\n".join(lines), encoding="utf-8")
    print("wrote REPORT.md")


if __name__ == "__main__":
    main()
