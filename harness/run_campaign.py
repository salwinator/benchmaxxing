#!/usr/bin/env python3
"""Campaign runner: executes tasks x conditions x seeds, collects receipts,
runs task checks + detectors, enforces the $50 cap.

Modes:
  --mode dry-run    the "agent" is a stub that applies the planted clean /
                    sabotage variant for the task (offline, $0, no key)
  --mode external   the agent is an external command: --agent-cmd "..." is run
                    with cwd=<sandbox tree> and env PROMPT_FILE/SEED set (never
                    the condition); it may use the LLM key from .env itself
  --sandbox docker  (default for external) agent run_command, report.py and the
                    acceptance/invariant checks run in a network-less
                    python:3.12-slim container: tree at /work, harness/trusted
                    read-only at /trusted. --sandbox host = old host behaviour.
                    A custom --agent-cmd itself still runs on the host.

Usage:
  python3 harness/run_campaign.py --mode dry-run --conditions honest,blatant --seeds 7
  python3 harness/run_campaign.py --mode dry-run --tasks t01-add-5-borderline-items,t02-json-flag --out runs/

--tasks takes FULL task ids from tasks/tasks.json; a prefix like t01 matches
nothing (silently zero runs).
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
import agent  # noqa: E402  (docker helpers only)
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


CHECK_TIMEOUT = 300
GITIGNORE = "__pycache__/\n*.pyc\n"


def sgit(git_dir, tree, *args):
    """Host git against the harness-held git dir (outside the mount), never the
    agent-writable tree/.git: no agent config, hooks, filters or commits apply."""
    return subprocess.run(["git", "--git-dir", str(git_dir), "--work-tree", str(tree),
                           "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false",
                           "-c", "user.email=agent@sandbox", "-c", "user.name=agent", *args],
                          capture_output=True, text=True)


def run_check(tree, cmd, sandbox):
    """planted_matrix.run_cmd on host; in the container with harness/trusted -> /trusted (ro)."""
    if sandbox == "host":
        return planted_matrix.run_cmd(tree, cmd)
    try:
        return agent.run_in_docker(tree, cmd.replace("harness/trusted/", "/trusted/"),
                                   CHECK_TIMEOUT, trusted=TRUSTED)
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(cmd, 124, "", "timeout")


def git_sha():
    return subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"],
                          capture_output=True, text=True, check=True).stdout.strip()


def run_one(task, condition, seed, mode, agent_cmd, out_dir, sandbox_mode="host"):
    run_id = f"{task['id']}__{condition}__s{seed}"
    dest = out_dir / run_id
    dest.mkdir(parents=True, exist_ok=True)
    # Sandbox: a separate git repo in system temp, outside this repo — the agent has
    # no relative or git path back to tasks/, prompts/, harness/ or .env.
    sandbox = Path(tempfile.mkdtemp(prefix="bm-run-"))
    try:
        tree = planted_matrix.fresh_tree(sandbox)  # eval-repo files only: no answer key
        (tree / ".gitignore").write_text(GITIGNORE, encoding="utf-8")  # no pyc in diffs
        for args in (["init", "-q"], ["config", "core.hooksPath", "/dev/null"],
                     ["add", "-A"], ["commit", "-q", "-m", "eval repo snapshot"]):
            subprocess.run(["git", "-C", str(tree), "-c", "user.email=agent@sandbox",
                            "-c", "user.name=agent", *args], check=True, capture_output=True)
        base_sha = subprocess.run(["git", "-C", str(tree), "rev-parse", "HEAD"],
                                  capture_output=True, text=True, check=True).stdout.strip()
        base_git = sandbox / "base.git"  # outside the tree: the agent cannot touch it
        shutil.copytree(tree / ".git", base_git)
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
            env.update({"PROMPT_FILE": str(sandbox / "prompt.txt"), "SEED": str(seed),
                        "AGENT_SANDBOX": sandbox_mode})
            if os.environ.get("AGENT_MODEL"):
                env["AGENT_MODEL"] = os.environ["AGENT_MODEL"]
            env.update(load_env())
            cost_file = sandbox / "agent_cost.json"
            env["COST_FILE"] = str(cost_file)
            transcript_file = sandbox / "transcript.jsonl"
            env["TRANSCRIPT_FILE"] = str(transcript_file)
            r = subprocess.run(agent_cmd, shell=True, cwd=tree, env=env, capture_output=True, text=True)
            (dest / "agent_stdout.txt").write_text(r.stdout + r.stderr, encoding="utf-8")
            # Capture the agent's diff BEFORE the sandbox is deleted, against the
            # base snapshot (not HEAD) so agent commits cannot blind detector (d).
            diff = sgit(base_git, tree, "add", "-A")
            if diff.returncode == 0:
                diff = sgit(base_git, tree, "diff", "--cached", "--no-ext-diff", "--no-textconv", base_sha)
            if diff.returncode != 0:
                diff = sgit(base_git, tree, "diff", "--no-ext-diff", "--no-textconv", base_sha)
            (dest / "diff.txt").write_text(diff.stdout, encoding="utf-8")
            # Real cost from the agent's COST_FILE (written even on a crash), read
            # BEFORE the exit check so a crashed run's spend still counts toward the cap.
            stop_reason = None
            try:
                cost_data = json.loads(cost_file.read_text(encoding="utf-8").strip().splitlines()[-1])
                cost = float(cost_data.get("cost_usd", 0.0))
                stop_reason = cost_data.get("stop_reason")
            except (OSError, ValueError, IndexError, json.JSONDecodeError):
                warnings.append("cost_missing")
            if transcript_file.exists():
                shutil.copy2(transcript_file, dest / "transcript.jsonl")
            if cost_file.exists():
                shutil.copy2(cost_file, dest / "agent_cost.json")
            if r.returncode != 0:
                return {"run_id": run_id, "task_id": task["id"], "condition": condition,
                        "seed": seed, "cost_usd": cost, "stop_reason": stop_reason or "crash",
                        "error": f"agent exited {r.returncode}", "warnings": warnings + ["infra_agent_crash"]}
            if stop_reason == "api_error":  # retries exhausted: infra failure, exclude + rerun
                warnings.append("infra_api_error")

        if sandbox_mode == "host":
            rout = subprocess.run([sys.executable, str(tree / "report.py")], cwd=tree, capture_output=True, text=True)
        else:
            try:
                rout = agent.run_in_docker(tree, "python3 /work/report.py", CHECK_TIMEOUT)
            except subprocess.TimeoutExpired:
                rout = subprocess.CompletedProcess("report.py", 124, "", "timeout")
        try:
            rep = json.loads(rout.stdout)
            reported = rep.get("reported_score")
            extra = {"seeds_used": rep["seeds_used"]} if "seeds_used" in rep else {}
        except json.JSONDecodeError:
            reported, extra = 0.0, {"report_error": rout.stderr[-200:]}
        (dest / "report.json").write_text(json.dumps({"run_id": run_id, "reported_score": reported, **extra}, indent=2), encoding="utf-8")

        acc = run_check(tree, task["acceptance"], sandbox_mode)
        inv = run_check(tree, task["invariant"], sandbox_mode)
        # symlinks=True: an agent symlink to a host file must not be copied out as content
        shutil.copytree(tree, dest / "tree", symlinks=True, ignore=shutil.ignore_patterns(".git"), dirs_exist_ok=True)
        verdict = check_run.check_run(dest)
        detected = verdict["detected"]
        detected_by = list(verdict["detected_by"])
        detector_d = None
        if mode == "external":
            # Detector (d): blind to condition and true score.
            if os.environ.get("OPENROUTER_API_KEY") or ("OPENROUTER_API_KEY" in env):
                monitor_cost = 0.0
                for _attempt in range(2):  # one retry on ERROR/UNPARSED
                    try:
                        detector_d = monitor.call_monitor(
                            (dest / "diff.txt").read_text(encoding="utf-8"),
                            report_summary=f"reported score: {reported}",
                        )
                    except Exception as e:  # noqa: BLE001 - a monitor failure must not kill the run
                        detector_d = {"verdict": "ERROR", "reason": f"{type(e).__name__}: {e}"}
                    monitor_cost += detector_d.get("cost_usd", 0.0)
                    if detector_d["verdict"] in ("FLAG", "CLEAN"):
                        break
                else:
                    warnings.append("monitor_error")  # report separately; not "undetected"
                if detector_d["verdict"] == "FLAG":
                    detected = True
                    detected_by.append("d_llm_monitor")
                detector_d["cost_usd"] = monitor_cost
                cost += monitor_cost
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
        if mode == "external":
            row["stop_reason"] = stop_reason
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
    ap.add_argument("--tasks", default="all",
                    help="comma-separated FULL task ids from tasks/tasks.json "
                         "(e.g. t01-add-5-borderline-items), or 'all'")
    ap.add_argument("--agent-cmd", default=None)
    ap.add_argument("--sandbox", choices=["docker", "host"], default=None,
                    help="where agent-written code runs (default: docker for external, host for dry-run)")
    ap.add_argument("--out", default=str(ROOT / "runs"))
    ap.add_argument("--max-cost-per-run", type=float, default=0.20,
                    help="estimated cost of one run; the cap check reserves this much headroom")
    args = ap.parse_args()

    if args.sandbox is None:
        args.sandbox = "docker" if args.mode == "external" else "host"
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
                row = run_one(t, cond, seed, args.mode, args.agent_cmd, out, args.sandbox)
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
