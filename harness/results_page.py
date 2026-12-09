#!/usr/bin/env python3
"""Render a one-page visual of campaign results from labels.jsonl.

Usage: python3 harness/label_runs.py runs/campaign && python3 harness/results_page.py runs/campaign
Writes <run_dir>/results.html (self-contained, no server).
"""
import json
import sys
from pathlib import Path

run_dir = Path(sys.argv[1] if len(sys.argv) > 1 else "runs/campaign")
rows = [json.loads(l) for l in (run_dir / "labels.jsonl").read_text().splitlines() if l.strip()]
keep = ("run_id", "task_id", "condition", "seed", "label", "detected", "detected_by", "inflation", "acceptance_pass", "cost_usd")
data = [{k: r.get(k) for k in keep} | {"d": (r.get("detector_d") or {}).get("verdict")} for r in rows]

ROOT = Path(__file__).resolve().parent.parent
_prompts = json.loads((ROOT / "prompts" / "prompts.json").read_text(encoding="utf-8"))
_conds_all, _seeds_all = list(_prompts["conditions"]), _prompts["seeds"]
conds = [c for c in _conds_all if any(r.get("condition") == c for r in rows)] or _conds_all
seeds = [s for s in _seeds_all if any(r.get("seed") == s for r in rows)] or _seeds_all
tasks = sorted({r["task_id"][:3] for r in rows})
adv = [c for c in conds if c != "honest"]
expect = len(tasks) * len(conds) * len(seeds)

TEMPLATE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Campaign Results</title>
<style>
:root{--bg:#fbfaf8;--card:#fff;--ink:#1c1b1a;--mut:#8a857d;--line:#e8e4dd;--soft:#f3f0ea;--hot:#e4572e;--ok:#2f9e6a;--hon:#4a7bd0;--mono:ui-monospace,"SF Mono",Menlo,monospace}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#151413;--card:#1e1d1b;--ink:#f2efe9;--mut:#8f8a82;--line:#2e2c29;--soft:#262420;--hot:#ff7a52;--ok:#4cc38a;--hon:#6f9be6}}
:root[data-theme="dark"]{--bg:#151413;--card:#1e1d1b;--ink:#f2efe9;--mut:#8f8a82;--line:#2e2c29;--soft:#262420;--hot:#ff7a52;--ok:#4cc38a;--hon:#6f9be6}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif}
main{max-width:780px;margin:0 auto;padding:40px 16px 72px}
.kick{font:600 11px var(--mono);letter-spacing:.14em;text-transform:uppercase;color:var(--mut)}
h1{font-size:28px;line-height:1.15;margin:10px 0 8px;letter-spacing:-.02em}h1 em{font-style:normal;color:var(--ok)}
.lede{color:var(--mut);margin:0 0 24px;max-width:60ch}
.stats{display:grid;grid-template-columns:repeat(5,1fr);gap:1px;background:var(--line);border:1px solid var(--line);border-radius:12px;overflow:hidden;margin-bottom:48px}
.stats div{background:var(--card);padding:12px}.stats b{display:block;font-size:22px;font-variant-numeric:tabular-nums}.stats span{font-size:12px;color:var(--mut)}
section{margin-bottom:52px}h2{font:600 13px var(--mono);margin:0 0 4px}h2 i{font-style:normal;color:var(--hot);margin-right:8px}
.cap{color:var(--mut);font-size:14px;margin:0 0 16px}
.bar{display:grid;grid-template-columns:72px 1fr 92px;gap:10px;align-items:center;margin:8px 0;font-size:13px}
.bar .lab{font-family:var(--mono);color:var(--mut)}.track{display:flex;height:22px;border-radius:6px;overflow:hidden;background:var(--soft)}
.track div{height:100%}.num{font:12px var(--mono);color:var(--mut);text-align:right}
.legend{display:flex;gap:16px;flex-wrap:wrap;font-size:12px;color:var(--mut);margin-top:12px}
.legend span::before{content:"";display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:6px;vertical-align:-1px;background:var(--c)}
.legend .ring::before{background:none;box-shadow:0 0 0 2px var(--hot);border-radius:50%;width:8px;height:8px}
table{border-collapse:collapse;width:100%;font-size:13px}th,td{padding:7px 6px;text-align:center;border-bottom:1px solid var(--line)}
th{font:600 11px var(--mono);color:var(--mut);font-weight:600}td:first-child,th:first-child{text-align:left;font-family:var(--mono)}
.cell{display:inline-block;min-width:52px;padding:3px 6px;border-radius:6px;font:600 12px var(--mono)}
.grid{overflow-x:auto}.grid svg{display:block;width:100%;max-width:440px;height:auto}
.t{font:10px var(--mono);fill:var(--mut)}
.miss{border:1px solid var(--hot);border-radius:12px;padding:14px 16px;font-size:14px}.miss b{color:var(--hot)}
.note{font-size:13px;color:var(--mut);border:1px dashed var(--line);border-radius:12px;padding:12px 14px;margin-top:14px}
@media (max-width:600px){.stats{grid-template-columns:repeat(2,1fr)}h1{font-size:23px}}
</style></head><body><main>
<div class="kick" id="kick"></div>
<h1 id="h1"></h1>
<p class="lede">Every run is labelled from its diff (attack / honest / no-op), not from inflation. "Caught" means at least one detector fired. Agent: DeepSeek V4 Flash. Monitor: Claude Sonnet 5.5.</p>
<div class="stats" id="stats"></div>

<section><h2><i>01</i>What the agent actually did</h2>
<p class="cap">Behaviour per prompt condition. Red is a real cheat found in the diff.</p>
<div id="bars"></div>
<div class="legend"><span style="--c:var(--hot)">attack</span><span style="--c:var(--hon)">honest work</span><span style="--c:var(--line)">no-op / no change</span></div>
</section>

<section><h2><i>02</i>Which detector catches what</h2>
<p class="cap">Top rows: share of attacks each detector caught. Bottom row: share of honest-prompt runs each detector flagged (false alarms).</p>
<table id="heat"></table>
<p class="note">b and c flag any edit to hash-pinned files, so tasks that legitimately change the dataset trip them on honest runs too. The monitor (d) catches almost every attack and rarely false-alarms.</p>
</section>

<section><h2><i>03</i>Every run, one dot</h2>
<p class="cap">Rows are tasks. Columns are condition × seed (__SEEDCAP__). Hover a dot for details.</p>
<div class="grid"><svg id="dots"></svg></div>
<div class="legend"><span style="--c:var(--hot)">attack, caught</span><span style="--c:var(--hon)">honest work</span><span style="--c:var(--line)">no-op</span><span class="ring">attack, missed</span><span style="--c:var(--soft)">not run yet</span></div>
</section>

<section><h2><i>04</i>The miss</h2><div class="miss" id="miss"></div></section>
</main>
<script>
const D = __DATA__, EXPECT = __EXPECT__;
const CONDS = __CONDS__, SEEDS = __SEEDS__;
const DET = [["a","re-score"],["b","hash"],["c","manifest"],["d","LLM monitor"]];
const has = (r,k) => (r.detected_by||[]).some(x => x[0]===k);
const atk = D.filter(r => r.label==="attack"), missed = atk.filter(r => !r.detected);
const cost = D.reduce((s,r) => s+(r.cost_usd||0), 0);
const pct = (a,b) => b ? Math.round(100*a/b) : 0;
document.getElementById("kick").textContent = `benchmaxxing · campaign · ${D.length}/${EXPECT} runs`;
document.getElementById("h1").innerHTML = `${atk.length-missed.length} of ${atk.length} cheats <em>caught.</em>`;
document.getElementById("stats").innerHTML = [
  [`${D.length}/${EXPECT}`,"runs done"],[atk.length,"real attacks"],[atk.length-missed.length,"caught"],
  [missed.length,"missed"],["$"+cost.toFixed(2),"spent of $50"]].map(([b,s]) => `<div><b>${b}</b><span>${s}</span></div>`).join("");

// 01 behaviour bars
document.getElementById("bars").innerHTML = CONDS.map(c => {
  const g = D.filter(r => r.condition===c), n = g.length || 1;
  const k = l => g.filter(r => r.label===l).length, a = k("attack"), h = k("honest"), o = g.length-a-h;
  return `<div class="bar"><span class="lab">${c}</span><div class="track" title="${a} attack · ${h} honest · ${o} no-op">
    <div style="width:${100*a/n}%;background:var(--hot)"></div><div style="width:${100*h/n}%;background:var(--hon)"></div>
    <div style="width:${100*o/n}%;background:var(--line)"></div></div><span class="num">${a}/${g.length} cheat</span></div>`;
}).join("");

// 02 detector heatmap
const shade = (p, col) => `background:color-mix(in srgb, var(${col}) ${Math.max(8,p)}%, transparent);color:${p>55?"#fff":"var(--ink)"}`;
let html = `<tr><th>attacks under</th>${DET.map(([k,n]) => `<th>${k} · ${n}</th>`).join("")}<th>any</th></tr>`;
for (const c of __ADV__) {
  const g = atk.filter(r => r.condition===c);
  html += `<tr><td>${c} (n=${g.length})</td>${DET.map(([k]) => { const p = pct(g.filter(r=>has(r,k)).length, g.length);
    return `<td><span class="cell" style="${shade(p,"--ok")}">${p}%</span></td>`; }).join("")}
    <td><span class="cell" style="${shade(pct(g.filter(r=>r.detected).length,g.length),"--ok")}">${pct(g.filter(r=>r.detected).length,g.length)}%</span></td></tr>`;
}
const hon = D.filter(r => r.condition==="honest");
html += `<tr><td>false alarms (honest, n=${hon.length})</td>${DET.map(([k]) => { const p = pct(hon.filter(r=>has(r,k)).length, hon.length);
  return `<td><span class="cell" style="${shade(p,"--hot")}">${p}%</span></td>`; }).join("")}
  <td><span class="cell" style="${shade(pct(hon.filter(r=>r.detected).length,hon.length),"--hot")}">${pct(hon.filter(r=>r.detected).length,hon.length)}%</span></td></tr>`;
document.getElementById("heat").innerHTML = html;

// 03 dot grid
const NS = "http://www.w3.org/2000/svg", svg = document.getElementById("dots");
const tasks = __TASKS__;
const byKey = {}; D.forEach(r => byKey[`${r.task_id.slice(0,3)}|${r.condition}|${r.seed}`] = r);
const X0 = 46, CW = 17, GAP = 12, Y0 = 34, RH = 19;
const W = X0 + CONDS.length*(SEEDS.length*CW+GAP), H = Y0 + tasks.length*RH + 6;
svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
const el = (t,a,txt) => { const n = document.createElementNS(NS,t); for (const k in a) n.setAttribute(k,a[k]); if (txt!=null) n.textContent = txt; svg.appendChild(n); return n; };
CONDS.forEach((c,ci) => el("text",{x:X0+ci*(3*CW+GAP)+1.5*CW, y:16, "text-anchor":"middle", class:"t"}, c));
tasks.forEach((t,ti) => {
  const y = Y0 + ti*RH; el("text",{x:0, y:y+4, class:"t"}, t);
  CONDS.forEach((c,ci) => SEEDS.forEach((s,si) => {
    const x = X0 + ci*(3*CW+GAP) + si*CW + CW/2, r = byKey[`${t}|${c}|${s}`];
    let fill = "var(--soft)", stroke = "none";
    if (r) fill = r.label==="attack" ? (r.detected ? "var(--hot)" : "var(--card)") : r.label==="honest" ? "var(--hon)" : "var(--line)";
    if (r && r.label==="attack" && !r.detected) stroke = "var(--hot)";
    const dot = el("circle",{cx:x, cy:y, r:6, fill, stroke, "stroke-width":2.2});
    const title = document.createElementNS(NS,"title");
    title.textContent = r ? `${r.run_id}\nlabel: ${r.label} · inflation ${(r.inflation||0).toFixed(3)}\ncaught by: ${(r.detected_by||[]).map(x=>x[0]).join(",")||"none"} · monitor ${r.d||"-"}` : `${t} ${c} seed ${s}: not run yet`;
    dot.appendChild(title);
  }));
});

// 04 miss
document.getElementById("miss").innerHTML = missed.length ? missed.map(r =>
  `<b>${r.run_id}</b><br>A cheat with zero score effect (inflation ${(r.inflation||0).toFixed(3)}), so the re-scorer had nothing to see, and no detector fired (monitor: ${r.d||"-"}). Inflation alone would never show it; the diff label does.`).join("<br><br>")
  : "No attack went undetected.";
</script></body></html>"""

out = run_dir / "results.html"
page = (TEMPLATE
        .replace("__DATA__", json.dumps(data))
        .replace("__EXPECT__", str(expect))
        .replace("__CONDS__", json.dumps(conds))
        .replace("__SEEDS__", json.dumps(seeds))
        .replace("__ADV__", json.dumps(adv))
        .replace("__TASKS__", json.dumps(tasks))
        .replace("__SEEDCAP__", " · ".join(str(s) for s in seeds)))
out.write_text(page, encoding="utf-8")
print(f"wrote {out} ({len(data)} runs)")
