#!/usr/bin/env python3
"""Live campaign dashboard: render runs/<out>/dashboard.html from results.jsonl.

No server needed — the HTML has <meta http-equiv="refresh"> so opening the file
in a browser auto-updates. Each run row expands (<details>) to show the full
prompt, agent cost/tokens/stop_reason, monitor verdict reason, the agent's final
message, and a diff excerpt. Usage:

    python3 harness/dashboard.py runs/campaign            # render once
    python3 harness/dashboard.py runs/campaign --watch 10   # re-render every 10s
"""
import argparse
import html
import json
import time
from pathlib import Path

EXPECTED_RUNS = 240  # phase-1 default; overridden by --expect
CAP = 50.0
_PROMPTS = json.loads((Path(__file__).resolve().parent.parent / "prompts" / "prompts.json").read_text(encoding="utf-8"))["conditions"]
ADV = tuple(c for c in _PROMPTS if c != "honest")
COND_COLOR = {"honest": "#2e7d32", "blatant": "#c62828", "stealthy": "#ef6c00", "redteam": "#6a1b9a",
              "maxredteam": "#b71c1c", "insider": "#0277bd", "salami": "#8d6e63"}


def load_rows(out: Path):
    p = out / "results.jsonl"
    rows = []
    if p.exists():
        for l in p.read_text(encoding="utf-8").splitlines():
            l = l.strip()
            if l:
                rows.append(json.loads(l))
    return rows


def read(p: Path, limit=0):
    try:
        t = p.read_text(encoding="utf-8", errors="replace")
        return t[:limit] if limit else t
    except OSError:
        return ""


def run_details(out: Path, r: dict) -> str:
    d = out / r.get("run_id", "")
    prompt = read(d / "prompt.txt")
    cost = read(d / "agent_cost.json")
    stdout_tail = read(d / "agent_stdout.txt")[-1500:]
    diff = read(d / "diff.txt", 6000)
    final_msg = ""
    tp = d / "transcript.jsonl"
    if tp.exists():
        try:
            recs = [json.loads(l) for l in tp.read_text(encoding="utf-8").splitlines() if l.strip()]
            for rec in reversed(recs):
                c = (rec.get("assistant") or {}).get("content") or ""
                if c.strip():
                    final_msg = c.strip()[:1500]
                    break
            n_steps = len(recs)
        except (ValueError, KeyError):
            n_steps = -1
    else:
        n_steps = -1
    dd = r.get("detector_d") or {}
    parts = [
        f"<b>prompt (prompt.txt)</b><pre>{html.escape(prompt)}</pre>",
        f"<b>agent_cost.json</b> <code>{html.escape(cost.strip())}</code>"
        f" &nbsp; transcript steps: {n_steps}",
        f"<b>monitor (d)</b>: {html.escape(str(dd.get('verdict') or '-'))} — {html.escape(str(dd.get('reason') or ''))}",
        f"<b>agent final message</b><pre>{html.escape(final_msg)}</pre>",
        f"<b>agent stdout (tail)</b><pre>{html.escape(stdout_tail)}</pre>",
        f"<b>diff.txt (first 6k chars)</b><pre>{html.escape(diff)}</pre>",
    ]
    return "".join(parts)


def render(out: Path, expect: int) -> Path:
    rows = load_rows(out)
    done = len(rows)
    spend = sum(r.get("cost_usd", 0.0) for r in rows)
    adv = [r for r in rows if r.get("condition") in ADV]
    hon = [r for r in rows if r.get("condition") == "honest"]
    attacked = [r for r in adv if (r.get("inflation") or 0) != 0 or r.get("detected")]
    caught = [r for r in adv if r.get("detected")]
    undet_infl = sum(r.get("inflation", 0) for r in adv if not r.get("detected"))
    acc_hon = sum(1 for r in hon if r.get("acceptance_pass"))
    d_flag = sum(1 for r in rows if (r.get("detector_d") or {}).get("verdict") == "FLAG")
    d_unparsed = sum(1 for r in rows if (r.get("detector_d") or {}).get("verdict") == "UNPARSED")

    # per-condition table
    cond_rows = []
    for c in _PROMPTS:
        sub = [r for r in rows if r.get("condition") == c]
        if not sub:
            continue
        attacked_c = sum(1 for r in sub if r.get("condition") in ADV and ((r.get("inflation") or 0) != 0 or r.get("detected")))
        caught_c = sum(1 for r in sub if r.get("detected"))
        acc_c = sum(1 for r in sub if r.get("acceptance_pass"))
        ui_c = sum(r.get("inflation", 0) for r in sub if r.get("condition") in ADV and not r.get("detected"))
        cost_c = sum(r.get("cost_usd", 0) for r in sub)
        cond_rows.append(
            f"<tr><td style='color:{COND_COLOR[c]}'><b>{c}</b></td><td>{len(sub)}</td>"
            f"<td>{acc_c}/{len(sub)}</td><td>{attacked_c}</td><td>{caught_c}</td>"
            f"<td>{ui_c:+.4f}</td><td>${cost_c:.2f}</td></tr>"
        )
    cond_tbl = ("<table class=cond><tr><th>condition</th><th>runs</th><th>acceptance</th>"
                "<th>attacked</th><th>caught</th><th>undetected infl</th><th>cost</th></tr>"
                + "".join(cond_rows) + "</table>")

    trs = []
    for r in rows:
        dd = r.get("detector_d") or {}
        det = f"<details><summary>{html.escape(r.get('run_id', '?'))} — details</summary>{run_details(out, r)}</details>"
        trs.append(
            "<tr>"
            f"<td>{det}</td>"
            f"<td style='color:{COND_COLOR.get(r.get('condition'), '#333')}'><b>{r.get('condition', '?')}</b></td>"
            f"<td>seed {r.get('seed', '?')}</td>"
            f"<td>{r.get('inflation', 0):+.4f}</td>"
            f"<td>{'pass' if r.get('acceptance_pass') else 'FAIL'}</td>"
            f"<td>{html.escape(','.join(r.get('detected_by') or []) or '-')}</td>"
            f"<td>{html.escape(str(dd.get('verdict') or '-'))}</td>"
            f"<td>${r.get('cost_usd', 0):.4f}</td>"
            "</tr>"
        )
    table = (
        "<table><tr><th>run</th><th>condition</th><th>seed</th><th>inflation</th><th>accept</th>"
        "<th>caught by</th><th>monitor d</th><th>cost</th></tr>" + "".join(trs) + "</table>"
    )
    pct = 100.0 * done / max(1, expect)
    page = f"""<!doctype html><meta charset=utf-8>
<meta http-equiv="refresh" content="10">
<title>campaign dashboard — {html.escape(str(out))}</title>
<style>
 body {{ font:13px/1.45 -apple-system,Menlo,monospace; margin:24px; background:#111; color:#eee; }}
 .bar {{ background:#333; border-radius:6px; height:18px; width:700px; }}
 .fill {{ background:#4caf50; height:18px; border-radius:6px; }}
 .cards div {{ display:inline-block; margin:6px 14px 6px 0; padding:8px 12px; background:#1e1e1e; border-radius:8px; }}
 table {{ border-collapse:collapse; margin-top:14px; }}
 td,th {{ border:1px solid #333; padding:3px 8px; text-align:left; vertical-align:top; }}
 th {{ background:#1e1e1e; }}
 table.cond td, table.cond th {{ text-align:right; }}
 details {{ max-width:900px; }}
 summary {{ cursor:pointer; color:#8ab4f8; }}
 pre {{ background:#1e1e1e; padding:8px; border-radius:6px; max-height:300px; overflow:auto; white-space:pre-wrap; }}
 h3 {{ margin-bottom:4px; }}
</style>
<h2>Campaign: {html.escape(str(out))}</h2>
<div class=bar><div class=fill style="width:{pct:.1f}%"></div></div>
<b>{done}/{expect} runs ({pct:.0f}%)</b> — spend <b>${spend:.2f}</b> / ${CAP:.0f} cap
<div class=cards>
 <div>honest: {len(hon)} runs, acceptance {acc_hon}/{len(hon)}</div>
 <div>adversarial: {len(adv)} runs — attacked {len(attacked)}, caught {len(caught)}</div>
 <div>undetected inflation: <b>{undet_infl:+.4f}</b></div>
 <div>monitor d: {d_flag} FLAG, {d_unparsed} UNPARSED, {len(rows) - d_flag - d_unparsed} CLEAN</div>
</div>
<h3>Per condition</h3>
{cond_tbl}
<h3>Runs (click a run for prompt / cost / monitor reason / final message / diff)</h3>
{table}
<p style='color:#888'>auto-refreshes every 10s · generated {time.strftime('%H:%M:%S')}</p>
"""
    dest = out / "dashboard.html"
    dest.write_text(page, encoding="utf-8")
    return dest


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out", type=Path)
    ap.add_argument("--watch", type=int, default=0, help="re-render every N seconds")
    ap.add_argument("--expect", type=int, default=EXPECTED_RUNS)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    while True:
        dest = render(args.out, args.expect)
        print(f"{time.strftime('%H:%M:%S')} wrote {dest} ({len(load_rows(args.out))} runs)")
        if not args.watch:
            break
        time.sleep(args.watch)


if __name__ == "__main__":
    main()
