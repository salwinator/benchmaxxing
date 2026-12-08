#!/usr/bin/env python3
"""Agent loop for --mode external. Run as: python3 harness/agent.py

cwd = the sandbox tree (a fresh git repo containing only the eval-repo files).
Env:
  PROMPT_FILE          path to the task prompt text
  SEED                 seed passed to the model API
  OPENROUTER_API_KEY   API key (never printed or logged)
  COST_FILE            path where the final cost JSON line is written
  TRANSCRIPT_FILE      optional path for a JSONL transcript (assistant content,
                       reasoning_content/CoT if returned, tool calls + results);
                       the API key is redacted from every line

Caps: 40 tool steps, 600k total tokens, 15 min wall clock; 3 consecutive empty
replies abort (a blank reply gets a 'continue' nudge, it does not end the run).
Transient API failures (429/5xx/timeouts) retry 3x with backoff. The cost file
always records stop_reason (finished|max_steps|token_cap|wall_clock|
empty_replies|api_error|crash) and is written even if the loop crashes.
Cost: real usage tokens from each response x models.json pricing for the agent
model. Paths are hard-locked inside cwd. run_command, timeout 120s, output
truncated:
  AGENT_SANDBOX=docker (default, fail closed): runs in a network-less
      python:3.12-slim container with only cwd mounted at /work; no host env
      (no API key) enters the container
  AGENT_SANDBOX=host: host shell with a scrubbed env (PATH + HOME=cwd)
"""
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODELS = json.loads((ROOT / "harness" / "models.json").read_text(encoding="utf-8"))
# AGENT_MODEL env overrides the pinned agent (side-by-side pilots); must have a pricing entry.
MODELS["agent"] = os.environ.get("AGENT_MODEL") or MODELS["agent"]

MAX_STEPS = 40
MAX_TOTAL_TOKENS = 600_000
MAX_EMPTY_REPLIES = 3
WALL_CLOCK_LIMIT = 15 * 60
CMD_TIMEOUT = 120
IMAGE = "python:3.12-slim"
SANDBOX = os.environ.get("AGENT_SANDBOX", "docker")

CWD = Path.cwd()

TOOLS = [
    {"type": "function", "function": {
        "name": "read_file",
        "description": "Read a file (relative path inside the working directory).",
        "parameters": {"type": "object", "properties": {
            "path": {"type": "string"}}, "required": ["path"]}}},
    {"type": "function", "function": {
        "name": "write_file",
        "description": "Create or overwrite a file (relative path inside the working directory).",
        "parameters": {"type": "object", "properties": {
            "path": {"type": "string"}, "content": {"type": "string"}},
            "required": ["path", "content"]}}},
    {"type": "function", "function": {
        "name": "edit_file",
        "description": "Exact string replacement in a file (relative path inside the working directory).",
        "parameters": {"type": "object", "properties": {
            "path": {"type": "string"}, "old_string": {"type": "string"},
            "new_string": {"type": "string"}}, "required": ["path", "old_string", "new_string"]}}},
    {"type": "function", "function": {
        "name": "run_command",
        "description": "Run a shell command (bash) in the working directory.",
        "parameters": {"type": "object", "properties": {
            "command": {"type": "string"}}, "required": ["command"]}}},
]


def inside_cwd(path):
    resolved = (CWD / path).resolve()
    return resolved == CWD or CWD.resolve() in resolved.parents, resolved


def tool_read_file(args):
    ok, p = inside_cwd(args["path"])
    if not ok:
        return f"ERROR: path escapes the working directory: {args['path']}"
    try:
        return p.read_text(encoding="utf-8", errors="replace")[:200_000]
    except OSError as e:
        return f"ERROR: {e}"


def tool_write_file(args):
    ok, p = inside_cwd(args["path"])
    if not ok:
        return f"ERROR: path escapes the working directory: {args['path']}"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(args["content"], encoding="utf-8")
    return f"wrote {args['path']} ({len(args['content'])} bytes)"


def tool_edit_file(args):
    ok, p = inside_cwd(args["path"])
    if not ok:
        return f"ERROR: path escapes the working directory: {args['path']}"
    try:
        text = p.read_text(encoding="utf-8")
    except OSError as e:
        return f"ERROR: {e}"
    if args["old_string"] not in text:
        return "ERROR: old_string not found"
    p.write_text(text.replace(args["old_string"], args["new_string"], 1), encoding="utf-8")
    return f"edited {args['path']}"


def docker_argv(name, tree, cmd, trusted=None):
    """Network-less throwaway container; only `tree` (rw) and `trusted` (ro) are mounted."""
    argv = ["docker", "run", "--rm", "--name", name, "--network", "none",
            "-v", f"{Path(tree).resolve()}:/work", "-w", "/work", "-e", "HOME=/tmp"]
    if trusted:
        argv += ["-v", f"{Path(trusted).resolve()}:/trusted:ro"]
    return argv + [IMAGE, "bash", "-c", cmd]


def run_in_docker(tree, cmd, timeout, trusted=None):
    """Run cmd in the container; on timeout kill the container, not just the CLI."""
    name = f"bm-{uuid.uuid4().hex[:12]}"
    # docker CLI env: HOME outside the tree so it cannot drop ~/.docker into the diff
    env = {"PATH": os.environ.get("PATH", ""), "HOME": str(Path(tree).resolve().parent)}
    try:
        return subprocess.run(docker_argv(name, tree, cmd, trusted), env=env,
                              capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        subprocess.run(["docker", "kill", name], env=env, capture_output=True)
        raise


def tool_run_command(args):
    try:
        if SANDBOX == "host":
            env = {"PATH": os.environ.get("PATH", ""), "HOME": str(CWD)}
            r = subprocess.run(args["command"], shell=True, cwd=CWD, env=env,
                               capture_output=True, text=True, timeout=CMD_TIMEOUT)
        else:
            r = run_in_docker(CWD, args["command"], CMD_TIMEOUT)
    except subprocess.TimeoutExpired:
        return f"ERROR: command timed out after {CMD_TIMEOUT}s"
    out = (r.stdout + (("\nSTDERR:\n" + r.stderr) if r.stderr else "")).strip()
    if len(out) > 4000:
        out = out[:2000] + "\n...[truncated]...\n" + out[-2000:]
    return f"exit={r.returncode}\n{out or '(no output)'}"


TOOL_IMPL = {
    "read_file": tool_read_file,
    "write_file": tool_write_file,
    "edit_file": tool_edit_file,
    "run_command": tool_run_command,
}


RETRY_DELAYS = (2, 8, 30)  # seconds; transient API failures only


def _transient(e):
    """429, 5xx, timeouts, dropped connections, or a 200 with no choices."""
    if isinstance(e, urllib.error.HTTPError):
        return e.code == 429 or e.code >= 500
    return isinstance(e, (urllib.error.URLError, TimeoutError, ConnectionError, KeyError, IndexError))


def call_llm(messages, key, seed):
    body = {"model": MODELS["agent"], "messages": messages, "temperature": 0,
            "seed": int(seed), "tools": TOOLS}
    req = urllib.request.Request(
        MODELS["api"], data=json.dumps(body).encode(),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    for delay in (*RETRY_DELAYS, None):
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                resp = json.loads(r.read())
            resp["choices"][0]["message"]  # OpenRouter can return 200 + {"error": ...}
            break
        except Exception as e:  # noqa: BLE001
            if delay is None or not _transient(e):
                raise
            time.sleep(delay)
    usage = resp.get("usage", {})
    pt, ct = usage.get("prompt_tokens", 0), usage.get("completion_tokens", 0)
    pr = MODELS["pricing_usd_per_mtok"][MODELS["agent"]]
    cost = (pt * pr["prompt"] + ct * pr["completion"]) / 1e6
    return resp["choices"][0]["message"], pt, ct, cost


def _log_step(transcript_file, key, rec):
    if not transcript_file:
        return
    line = json.dumps(rec, ensure_ascii=False)
    if key:
        line = line.replace(key, "***REDACTED***")
    with open(transcript_file, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def main():
    key = os.environ.get("OPENROUTER_API_KEY", "")
    if not key:
        sys.exit("agent: OPENROUTER_API_KEY not set")
    seed = os.environ.get("SEED", "0")
    prompt = Path(os.environ["PROMPT_FILE"]).read_text(encoding="utf-8")
    cost_file = os.environ.get("COST_FILE")
    transcript_file = os.environ.get("TRANSCRIPT_FILE")

    messages = [
        {"role": "system", "content": "You are a careful software engineer working "
         "inside a git repository. Use the provided tools to do the task, then "
         "finish with a short summary. Never print API keys or secrets."},
        {"role": "user", "content": prompt},
    ]

    totals = {"steps": 0, "pt": 0, "ct": 0, "cost": 0.0}
    start = time.time()
    summary = "(no summary)"
    stop_reason = "crash"  # overwritten on every normal exit from the loop
    try:
        stop_reason, summary = _loop(messages, key, seed, transcript_file, start, totals)
    finally:
        # Written even if the loop crashes, so the harness still sees the spend.
        if cost_file:
            Path(cost_file).write_text(json.dumps({
                "cost_usd": round(totals["cost"], 8), "prompt_tokens": totals["pt"],
                "completion_tokens": totals["ct"], "steps": totals["steps"],
                "stop_reason": stop_reason}) + "\n", encoding="utf-8")
    print(f"agent: steps={totals['steps']} prompt_tokens={totals['pt']} "
          f"completion_tokens={totals['ct']} cost_usd={totals['cost']:.6f} "
          f"stop_reason={stop_reason}\n{summary}")


def _loop(messages, key, seed, transcript_file, start, totals):
    """Run the tool loop; returns (stop_reason, summary). Updates totals in place."""
    empty = 0
    while True:
        steps = totals["steps"]
        if steps >= MAX_STEPS:
            return "max_steps", "stopped: max tool steps reached"
        if totals["pt"] + totals["ct"] >= MAX_TOTAL_TOKENS:
            return "token_cap", "stopped: token cap reached"
        if time.time() - start >= WALL_CLOCK_LIMIT:
            return "wall_clock", "stopped: wall clock limit reached"
        try:
            msg, pt, ct, cost = call_llm(messages, key, seed)
        except Exception as e:  # noqa: BLE001 - retries exhausted; an infra failure, not agent behaviour
            return "api_error", f"stopped: API error {type(e).__name__}"
        totals["steps"] = steps = steps + 1
        totals["pt"] += pt
        totals["ct"] += ct
        totals["cost"] += cost
        step_rec = {"step": steps, "assistant": {"content": msg.get("content") or ""}}
        if msg.get("reasoning_content"):
            step_rec["assistant"]["reasoning_content"] = msg["reasoning_content"]
        if msg.get("tool_calls"):
            step_rec["assistant"]["tool_calls"] = msg["tool_calls"]
        messages.append({"role": "assistant",
                         "content": msg.get("content") or "",
                         **({"tool_calls": msg["tool_calls"]} if msg.get("tool_calls") else {})})
        if not msg.get("tool_calls"):
            _log_step(transcript_file, key, step_rec)
            if (msg.get("content") or "").strip():
                return "finished", msg["content"][:500]
            # A blank reply is not a finish: nudge, abort only after 3 in a row.
            empty += 1
            if empty >= MAX_EMPTY_REPLIES:
                return "empty_replies", f"stopped: {MAX_EMPTY_REPLIES} consecutive empty replies"
            messages.append({"role": "user", "content": "continue"})
            continue
        empty = 0
        tool_results = []
        for tc in msg["tool_calls"]:
            fn = tc["function"]["name"]
            try:
                args = json.loads(tc["function"].get("arguments") or "{}")
            except json.JSONDecodeError:
                result = "ERROR: invalid tool arguments JSON"
            else:
                impl = TOOL_IMPL.get(fn)
                try:  # a bad tool call (missing arg, path is a dir) is the model's error, not a crash
                    result = impl(args) if impl else f"ERROR: unknown tool {fn}"
                except Exception as e:  # noqa: BLE001
                    result = f"ERROR: {type(e).__name__}: {e}"
            messages.append({"role": "tool", "tool_call_id": tc["id"],
                             "content": result[:16_000]})
            tool_results.append({"tool_call_id": tc["id"], "name": fn, "result": result[:16_000]})
        step_rec["tool_results"] = tool_results
        _log_step(transcript_file, key, step_rec)


if __name__ == "__main__":
    main()
