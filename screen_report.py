"""Build the backlog screen page: python3 screen_report.py [CY2026Q3]"""
import sys, html
from pathlib import Path
import filings

q = sys.argv[1] if len(sys.argv) > 1 else "CY2026Q3"
res = filings.screen(q, top=10)

def spark(cik, down):
    try:
        pts = [p for p in filings.metric(str(cik), filings.BACKLOG)["points"] if p["end"] >= "2024-06-30"]
    except Exception:
        return ""
    if len(pts) < 2: return ""
    v = [p["value"] for p in pts]; lo, hi = min(v), max(v) or 1
    W, H = 160, 36
    xy = " ".join(f"{i*(W-4)/(len(v)-1)+2:.1f},{H-4-(x-lo)/((hi-lo) or 1)*(H-8):.1f}" for i, x in enumerate(v))
    col = "var(--down)" if down else "var(--up)"
    return f'<svg width="{W}" height="{H}" viewBox="0 0 {W} {H}"><polyline points="{xy}" fill="none" stroke="{col}" stroke-width="2"/></svg>'

def money(x):
    return f"${x/1e9:,.1f}B" if x >= 1e9 else f"${x/1e6:,.0f}M"

def table(rows):
    out = []
    for r in rows:
        out.append(f"""<tr><td class="n">{html.escape(r['company'].title())}</td><td>{spark(r['cik'], r['backlog_yoy_pct'] < 0)}</td>
<td>{money(r['backlog'])}</td><td class="{'d' if r['backlog_yoy_pct']<0 else 'u'}">{r['backlog_yoy_pct']:+.0f}%</td>
<td class="{'d' if r['revenue_yoy_pct']<0 else 'u'}">{r['revenue_yoy_pct']:+.0f}%</td><td><a href="{r['source']}">filing</a></td></tr>""")
    return "<table><tr><th>Company</th><th>Backlog since mid-2024</th><th>Backlog now</th><th>Backlog YoY</th><th>Revenue YoY</th><th>Source</th></tr>" + "".join(out) + "</table>"

page = f"""<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Backlog Screen</title>
<style>
:root{{--bg:#fafaf8;--fg:#15171b;--mut:#6a6e76;--line:#e4e3de;--down:#c8452c;--up:#17895e;--card:#fff}}
@media (prefers-color-scheme:dark){{:root{{--bg:#121417;--fg:#ecebe6;--mut:#9a9ea6;--line:#2a2d33;--down:#ff7a5c;--up:#3fcf95;--card:#1a1d21}}}}
body{{background:var(--bg);color:var(--fg);font:15px/1.5 -apple-system,system-ui,sans-serif;max-width:900px;margin:40px auto;padding:0 16px}}
h1{{font-size:30px;letter-spacing:-.02em;margin:0}}h2{{font-size:18px;margin:36px 0 4px}}
.m{{color:var(--mut);margin:6px 0 0}}.how{{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:12px;margin:24px 0}}
.how div{{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px}}.how b{{display:block;margin-bottom:4px}}
table{{width:100%;border-collapse:collapse;font-size:14px;margin-top:10px}}th{{text-align:left;color:var(--mut);font-weight:500;font-size:12px;padding:6px}}
td{{padding:8px 6px;border-top:1px solid var(--line);vertical-align:middle}}.n{{font-weight:600}}.d{{color:var(--down);font-weight:600}}.u{{color:var(--up);font-weight:600}}
a{{color:inherit}}.wrap{{overflow-x:auto}}
</style>
<h1>Backlog Screen, {q[2:6]} {q[6:]}</h1>
<p class="m">Every SEC filer that reports contracted backlog, compared with its revenue. {res['companies_screened']} companies screened. Every number comes from the company's own filing.</p>
<div class="how">
<div><b>Why backlog</b>Backlog is revenue customers already signed for. It moves before reported revenue does.</div>
<div><b>Warning</b>Backlog shrinking while revenue still grows. The growth is running on old contracts.</div>
<div><b>Upside</b>Backlog growing far faster than revenue. Signed demand the market may not have priced.</div>
</div>
<h2>Warning: backlog falling, revenue still growing</h2><p class="m">Revenue up 15%+ year over year, backlog down.</p>
<div class="wrap">{table(res['warning'])}</div>
<h2>Upside: backlog surging ahead of revenue</h2><p class="m">Backlog of $500M+, growing 50+ points faster than revenue.</p>
<div class="wrap">{table(res['upside'])}</div>
<p class="m" style="margin-top:28px">Source: SEC EDGAR XBRL (us-gaap RevenueRemainingPerformanceObligation and revenue). Companies define backlog differently; read the filing before acting on any name.</p>"""
p = Path(__file__).parent / "backlog_screen.html"
p.write_text(page)
print(p)
