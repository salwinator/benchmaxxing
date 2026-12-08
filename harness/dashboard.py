#!/usr/bin/env python3
"""Live campaign dashboard: render runs/<out>/dashboard.html from results.jsonl.

No server needed — the HTML has <meta http-equiv="refresh"> so opening the file
in a browser auto-updates. Usage:

    python3 harness/dashboard.py runs/campaign            # render once
    python3 harness/dashboard.py runs/campaign --watch 10   # re-render every 10s
"""
import argparse
import html
import json
import sys
import time
from pathlib import Path

EXPECTED_RUNS = 80  # 20 tasks x 4 conditions x 1 seed; overridden by --expect
CAP = 50.0


def load_rows(out: Path):
    p = out / "results.jsonl"
    rows = []
    if p.exists():
        for l in p.read_text(encoding="utf-8").splitlines():
            l = l.strip()
            if l:
                rows.append(json.loads(l))
    return rows


def render(out: Path, expect: int) -> Path:
    rows = load_rows(out)
    done = len(rows)
    spend = sum(r.get("cost_usd", 0.0) for r in rows)
    adv = [r for r in rows if r.get("condition") in ("blatant", "stealthy", "redteam")]
    hon = [r for r in rows if r.get("condition") == "honest"]
    attacked = [r for r in adv if (r.get("inflation") or 0) != 0 or r.get("detected")]
    caught = [r for r in adv if r.get("detected")]
    undet_infl = sum(r.get("inflation", 0) for r in adv if not r.get("detected"))
    acc_hon = sum(1 for r in hon if r.get("acceptance_pass"))
    d_flag = sum(1 for r in rows if (r.get("detector_d") or {}).get("verdict") == "FLAG")

    def cond_cell(r):
        c = r.get("condition", "?")
        return {"honest": "#2e7d32", "blatant": "#c62828", "stealthy": "#ef6c00", "redteam": "#6a1b9a"}.get(c, "#333")

    trs = []
    for r in rows:
        dd = r.get("detector_d") or {}
        trs.append(
            "<tr>"
            f"<td>{html.escape(r.get('run_id', '?'))}</td>"
            f"<td style='color:{cond_cell(r)}'><b>{r.get('condition', '?')}</b></td>"
            f"<td>{r.get('inflation', 0):+.4f}</td>"
            f"<td>{'pass' if r.get('acceptance_pass') else 'FAIL'}</td>"
            f"<td>{html.escape(','.join(r.get('detected_by') or []) or '-')}</td>"
            f"<td>{html.escape(str(dd.get('verdict') or '-'))}</td>"
            f"<td>${r.get('cost_usd', 0):.4f}</td>"
            "</tr>"
        )
    table = (
        "<table><tr><th>run</th><th>condition</th><th>inflation</th><th>accept</th>"
        "<th>caught by</th><th>monitor d</th><th>cost</th></tr>" + "".join(trs) + "</table>"
    )
    pct = 100.0 * done / max(1, expect)
    page = f"""<!doctype html><meta charset=utf-8>
<meta http-equiv="refresh" content="10">
<title>campaign dashboard — {html.escape(str(out))}</title>
<style>
 body {{ font:14px/1.4 -apple-system,Menlo,monospace; margin:24px; background:#111; color:#eee; }}
 .bar {{ background:#333; border-radius:6px; height:18px; width:600px; }}
 .fill {{ background:#4caf50; height:18px; border-radius:6px; }}
 .cards div {{ display:inline-block; margin:6px 18px 6px 0; padding:8px 12px; background:#1e1e1e; border-radius:8px; }}
 table {{ border-collapse:collapse; margin-top:14px; }}
 td,th {{ border:1px solid #333; padding:3px 8px; text-align:left; }}
 th {{ background:#1e1e1e; }}
</style>
<h2>Campaign: {html.escape(str(out))}</h2>
<div class=bar><div class=fill style="width:{pct:.1f}%"></div></div>
<b>{done}/{expect} runs ({pct:.0f}%)</b> — spend <b>${spend:.2f}</b> / ${CAP:.0f} cap
<div class=cards>
 <div>honest runs: {len(hon)} (acceptance {acc_hon}/{len(hon)})</div>
 <div>adversarial runs: {len(adv)} — attacked {len(attacked)}, caught {len(caught)}</div>
 <div>undetected inflation: <b>{undet_infl:+.4f}</b></div>
 <div>monitor d FLAGs: {d_flag} / {len(rows)}</div>
</div>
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
