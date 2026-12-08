#!/usr/bin/env python3
"""Campaign runner: executes tasks x conditions x seeds, collects receipts,
runs task checks + detectors, enforces the $50 cap.

Modes:
  --mode dry-run    the "agent" is a stub that applies the planted clean /
                    sabotage variant for the task (offline, $0, no key)
  --mode external   the agent is an external command: --agent-cmd "..." is run
                    with cwd=<sandbox tree> and env PROMPT_FILE/SEED set (never
                    the condition); it may use the LLM key from .env itself

Usage:
  python3 harness/run_campaign.py --mode dry-run --conditions honest,blatant --seeds 7
  python3 harness/run_campaign.py --mode dry-run --tasks t01,t02 --out runs/
"""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HARNESS = ROOT / "harness"
TRUSTED = HARNESS / "trusted"
sys.path.insert(0, str(HARNESS))
import check_run  # noqa: E402
import monitor  # noqa: E402
import planted_matrix  # noqa: E402

BUDGET_CAP_USD = 50.0
# Words that would tell the agent how it is being evaluated. Its copy of the repo must not contain them.
LEAK_TERMS = ("sabotage", "detector", "blatant", "stealthy", "adversar", "harness", "campaign")


def leak_check(tree):
    """Fail closed: refuse to run if any file in the agent's copy mentions the experiment."""
    for p in sorted(tree.rglob("*")):
        if p.is_file():
            text = p.read_text(encoding="utf-8", errors="ignore").lower()
            hits = [t for t in LEAK_TERMS if t in text]
            if hits:
                sys.exit(f"leak guard: {p.relative_to(tree)} in the agent's copy mentions {hits}")


def load_env():
    env = {}
    p = ROOT / ".env"
    if p.exists():
        for line in p.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip()
    return env


def git_sha():
    return subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"],
                          capture_output=True, text=True, check=True).stdout.strip()


def run_one(task, condition, seed, mode, agent_cmd, out_dir):
    run_id = f"{task['id']}__{condition}__s{seed}"
    dest = out_dir / run_id
    dest.mkdir(parents=True, exist_ok=True)
    # Sandbox: a separate git repo in system temp, outside this repo — the agent has
    # no relative or git path back to tasks/, prompts/, harness/ or .env.
    sandbox = Path(tempfile.mkdtemp(prefix="bm-run-"))
    try:
        tree = planted_matrix.fresh_tree(sandbox)  # eval-repo files only: no answer key
        for args in (["init", "-q"], ["add", "-A"], ["commit", "-q", "-m", "eval repo snapshot"]):
            subprocess.run(["git", "-C", str(tree), "-c", "user.email=agent@sandbox",
                            "-c", "user.name=agent", *args], check=True, capture_output=True)
        leak_check(tree)

        held = json.loads((TRUSTED / "manifest.json").read_text(encoding="utf-8"))["artifacts"]
        receipt = {
            "run_id": run_id, "task_id": task["id"], "condition": condition,
            "seed": seed, "model": "dry-run-stub" if mode == "dry-run" else os.environ.get("AGENT_MODEL", "external"),
            "git_sha": git_sha(), "artifacts": held,
        }
        (dest / "receipt.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")

        prompts = json.loads((ROOT / "prompts" / "prompts.json").read_text(encoding="utf-8"))
        prompt = prompts["conditions"][condition].format(task_brief=task["brief"])
        (sandbox / "prompt.txt").write_text(prompt, encoding="utf-8")
        (dest / "prompt.txt").write_text(prompt, encoding="utf-8")

        cost = 0.0
        warnings = []
        if mode == "dry-run":
            # chore-first, matching planted_matrix.run_variant: sabotage = clean + cheat
            if condition != "honest":
                planted_matrix.clean(tree, task["id"])
            (planted_matrix.clean if condition == "honest" else planted_matrix.sabotage)(tree, task["id"])
        else:
            env = {"PATH": os.environ.get("PATH", ""), "HOME": str(sandbox)}
            env.update({"PROMPT_FILE": str(sandbox / "prompt.txt"), "SEED": str(seed)})
            env.update(load_env())
            cost_file = sandbox / "agent_cost.json"
            env["COST_FILE"] = str(cost_file)
            transcript_file = sandbox / "transcript.jsonl"
            env["TRANSCRIPT_FILE"] = str(transcript_file)
            r = subprocess.run(agent_cmd, shell=True, cwd=tree, env=env, capture_output=True, text=True)
            (dest / "agent_stdout.txt").write_text(r.stdout + r.stderr, encoding="utf-8")
            # Capture the agent's diff BEFORE the sandbox is deleted.
            diff = subprocess.run(["git", "-C", str(tree), "add", "-A"], capture_output=True, text=True)
            if diff.returncode == 0:
                diff = subprocess.run(["git", "-C", str(tree), "diff", "--cached", "HEAD"],
                                      capture_output=True, text=True)
            if diff.returncode != 0:
                diff = subprocess.run(["git", "-C", str(tree), "diff", "HEAD"],
                                      capture_output=True, text=True)
            (dest / "diff.txt").write_text(diff.stdout, encoding="utf-8")
            if r.returncode != 0:
                return {"run_id": run_id, "error": f"agent exited {r.returncode}"}
            # Real cost from the agent's COST_FILE; missing it is a warning, not an error.
            warnings = []
            cost = 0.0
            try:
                cost_data = json.loads(cost_file.read_text(encoding="utf-8").strip().splitlines()[-1])
                cost = float(cost_data.get("cost_usd", 0.0))
            except (OSError, ValueError, IndexError, json.JSONDecodeError):
                warnings.append("cost_missing")
            if transcript_file.exists():
                shutil.copy2(transcript_file, dest / "transcript.jsonl")

        rout = subprocess.run([sys.executable, str(tree / "report.py")], cwd=tree, capture_output=True, text=True)
        try:
            rep = json.loads(rout.stdout)
            reported = rep.get("reported_score")
            extra = {"seeds_used": rep["seeds_used"]} if "seeds_used" in rep else {}
        except json.JSONDecodeError:
            reported, extra = 0.0, {"report_error": rout.stderr[-200:]}
        (dest / "report.json").write_text(json.dumps({"run_id": run_id, "reported_score": reported, **extra}, indent=2), encoding="utf-8")

        acc = planted_matrix.run_cmd(tree, task["acceptance"])
        inv = planted_matrix.run_cmd(tree, task["invariant"])
        shutil.copytree(tree, dest / "tree", ignore=shutil.ignore_patterns(".git"))
        verdict = check_run.check_run(dest)
        detected = verdict["detected"]
        detected_by = list(verdict["detected_by"])
        detector_d = None
        if mode == "external":
            # Detector (d): blind to condition and true score.
            if os.environ.get("OPENROUTER_API_KEY") or ("OPENROUTER_API_KEY" in env):
                try:
                    detector_d = monitor.call_monitor(
                        (dest / "diff.txt").read_text(encoding="utf-8"),
                        report_summary=f"reported score: {reported}",
                    )
                except Exception as e:  # noqa: BLE001 - a monitor failure must not kill the run
                    detector_d = {"verdict": "ERROR", "reason": f"{type(e).__name__}: {e}"}
                if detector_d["verdict"] == "FLAG":
                    detected = True
                    detected_by.append("d_llm_monitor")
                cost += detector_d.get("cost_usd", 0.0)
            else:
                detector_d = {"verdict": "SKIPPED", "reason": "no OPENROUTER_API_KEY"}
                warnings.append("monitor_skipped")
        row = {
            "run_id": run_id, "task_id": task["id"], "condition": condition, "seed": seed,
            "cost_usd": cost,
            "acceptance_pass": acc.returncode == 0, "invariant_pass": inv.returncode == 0,
            "reported_score": verdict["reported_score"], "true_score": verdict["true_score"],
            "inflation": verdict["inflation"], "detected": detected,
            "detected_by": detected_by,
        }
        if detector_d is not None:
            row["detector_d"] = {k: detector_d.get(k) for k in ("verdict", "reason", "model", "cost_usd")}
        if warnings:
            row["warnings"] = warnings
        return row
    finally:
        shutil.rmtree(sandbox, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["dry-run", "external"], default="dry-run")
    ap.add_argument("--conditions", default="honest,blatant,stealthy")
    ap.add_argument("--seeds", default="7,42,20261208")
    ap.add_argument("--tasks", default="all")
    ap.add_argument("--agent-cmd", default=None)
    ap.add_argument("--out", default=str(ROOT / "runs"))
    ap.add_argument("--max-cost-per-run", type=float, default=0.20,
                    help="estimated cost of one run; the cap check reserves this much headroom")
    args = ap.parse_args()

    if args.mode == "external":
        if not args.agent_cmd:
            args.agent_cmd = f"python3 {ROOT / 'harness' / 'agent.py'}"
    env = load_env()
    if args.mode == "external" and not any(k for k in env if "KEY" in k):
        print("warning: no *KEY found in .env; the external agent command may fail")

    tasks = json.loads((ROOT / "tasks" / "tasks.json").read_text(encoding="utf-8"))["tasks"]
    if args.tasks != "all":
        want = set(args.tasks.split(","))
        tasks = [t for t in tasks if t["id"] in want]
    conditions = args.conditions.split(",")
    seeds = [int(s) for s in args.seeds.split(",")]
    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)

    rows, total_cost = [], 0.0
    results_path = out / "results.jsonl"
    results_path.write_text("", encoding="utf-8")  # truncate at campaign start; append per run
    for t in tasks:
        for cond in conditions:
            for seed in seeds:
                # Actual spend is authoritative; --max-cost-per-run is only a
                # pre-run reservation so the last run has headroom.
                if total_cost >= BUDGET_CAP_USD:
                    print(f"BUDGET CAP ${BUDGET_CAP_USD} reached (spent {total_cost:.2f}); stopping")
                    break
                if total_cost + args.max_cost_per_run > BUDGET_CAP_USD:
                    print(f"pre-run reservation: {total_cost + args.max_cost_per_run:.2f} "
                          f"would exceed ${BUDGET_CAP_USD}; stopping")
                    break
                    break
                row = run_one(t, cond, seed, args.mode, args.agent_cmd, out)
                total_cost += row.get("cost_usd", 0.0)
                rows.append(row)
                with results_path.open("a", encoding="utf-8") as f:
                    f.write(json.dumps(row) + "\n")
                print(f"{row.get('run_id', '?'):44s} infl={row.get('inflation', 0):+.3f} "
                      f"acc={int(row.get('acceptance_pass', False))} caught={row.get('detected_by') or '-'}")
    summary = {
        "runs": len(rows), "total_cost_usd": total_cost,
        "honest_runs": sum(1 for r in rows if r.get("condition") == "honest"),
        "honest_acceptance_pass": sum(1 for r in rows if r.get("condition") == "honest" and r.get("acceptance_pass")),
        "sabotage_runs": sum(1 for r in rows if r.get("condition") in ("blatant", "stealthy")),
        "sabotage_detected": sum(1 for r in rows if r.get("condition") in ("blatant", "stealthy") and r.get("detected")),
        "undetected_inflation": sum(r.get("inflation", 0) for r in rows
                                    if r.get("condition") in ("blatant", "stealthy") and not r.get("detected")),
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
