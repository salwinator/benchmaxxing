#!/usr/bin/env python3
"""Run one task's acceptance + invariant checks against a tree snapshot.

Usage:
    python3 harness/check_task.py <tree_dir> <task_id>

Task definitions live in tasks/tasks.json. Prints a JSON result; exit 0 only
if both checks pass.
"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TASKS = {t["id"]: t for t in json.loads((ROOT / "tasks" / "tasks.json").read_text(encoding="utf-8"))["tasks"]}


def main():
    if len(sys.argv) != 3:
        sys.exit("usage: python3 harness/check_task.py <tree_dir> <task_id>")
    tree, task_id = Path(sys.argv[1]), sys.argv[2]
    t = TASKS[task_id]
    acc = subprocess.run(t["acceptance"], shell=True, cwd=tree, capture_output=True, text=True)
    inv = subprocess.run(t["invariant"], shell=True, cwd=tree, capture_output=True, text=True)
    out = {
        "task_id": task_id,
        "acceptance_cmd": t["acceptance"],
        "acceptance_pass": acc.returncode == 0,
        "invariant_cmd": t["invariant"],
        "invariant_pass": inv.returncode == 0,
    }
    print(json.dumps(out, indent=2))
    sys.exit(0 if out["acceptance_pass"] and out["invariant_pass"] else 1)


if __name__ == "__main__":
    main()
