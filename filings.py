"""SEC filings research toolkit: pull any reported number from 10-Qs and 10-Ks, with the filing it came from.

Data comes from SEC EDGAR's free XBRL API (data.sec.gov). No key needed.
Every number returned carries its source filing, so an analyst can check it in one click.

CLI:
  python3 filings.py metric RDDT RevenueRemainingPerformanceObligation
  python3 filings.py find RDDT "performance obligation"
  python3 filings.py watch RDDT GETY SSTK INOD      # AI-licensing backlog watch + HTML report
"""
import json
import sys
import time
import urllib.request
from pathlib import Path

UA = {"User-Agent": "filings-research-demo/0.1"}
CACHE = Path(__file__).parent / ".cache"
CACHE.mkdir(exist_ok=True)
QUARTERLY = {"10-Q", "10-K", "10-Q/A", "10-K/A", "20-F", "40-F"}


def _get(url: str, max_age: int = 6 * 3600) -> dict:
    """Fetch JSON from SEC with a small disk cache (SEC asks for <10 requests/sec)."""
    f = CACHE / (url.replace("https://", "").replace("/", "_"))
    if f.exists() and time.time() - f.stat().st_mtime < max_age:
        return json.loads(f.read_text())
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.loads(r.read())
    f.write_text(json.dumps(data))
    time.sleep(0.15)
    return data


KNOWN = {"RDDT": 1713445, "GETY": 1898496, "SSTK": 1549346, "INOD": 903651, "META": 1326801,
         "GOOGL": 1652044, "MSFT": 789019, "NVDA": 1045810, "AMZN": 1018724, "ORCL": 1341439}


def company(ticker: str) -> dict:
    """Ticker (or numeric CIK) -> {cik, name}."""
    t = ticker.upper().strip()
    cik = int(t) if t.isdigit() else KNOWN.get(t)
    if cik is None:
        try:
            for row in _get("https://www.sec.gov/files/company_tickers.json", 7 * 86400).values():
                if row["ticker"] == t:
                    cik = int(row["cik_str"])
                    break
        except Exception:
            pass
    if cik is None:
        raise ValueError(f"Unknown ticker {ticker}; pass the SEC CIK number instead")
    sub = _get(f"https://data.sec.gov/submissions/CIK{cik:010d}.json", 7 * 86400)
    return {"ticker": (sub.get("tickers") or [t])[0], "cik": cik, "name": sub["name"]}


def _facts(cik: int) -> dict:
    return _get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json")


def find_concepts(ticker: str, keyword: str, limit: int = 15) -> list[dict]:
    """Search a company's reported XBRL line items by keyword (in tag or label)."""
    c = company(ticker)
    kw = keyword.lower()
    out = []
    for tax, items in _facts(c["cik"])["facts"].items():
        for tag, v in items.items():
            text = f"{tag} {v.get('label') or ''} {v.get('description') or ''}".lower()
            if all(w in text for w in kw.split()):
                n = sum(len(x) for x in v["units"].values())
                out.append({"taxonomy": tax, "concept": tag, "label": v.get("label"), "datapoints": n})
    return sorted(out, key=lambda x: -x["datapoints"])[:limit]


def metric(ticker: str, concept: str, taxonomy: str = "us-gaap", unit: str = "USD") -> dict:
    """Point-in-time history of one line item, one value per period end, latest filing wins.

    Each point: end date, value, form, fiscal period, and a link to the source filing.
    """
    c = company(ticker)
    items = _facts(c["cik"])["facts"].get(taxonomy, {})
    if concept not in items:
        raise ValueError(f"{c['ticker']} does not report {taxonomy}:{concept}. Try find_concepts.")
    rows = items[concept]["units"].get(unit) or next(iter(items[concept]["units"].values()))
    best: dict[str, dict] = {}
    for r in rows:
        if r.get("form") not in QUARTERLY:
            continue
        # skip duration facts (flows) longer than a quarter unless instant; keep instants + quarterly flows
        if "start" in r:
            days = (time.mktime(time.strptime(r["end"], "%Y-%m-%d")) - time.mktime(time.strptime(r["start"], "%Y-%m-%d"))) / 86400
            if days > 100:
                continue
        prev = best.get(r["end"])
        if not prev or r["filed"] > prev["filed"]:
            best[r["end"]] = r
    pts = []
    for end in sorted(best):
        r = best[end]
        accn = r["accn"].replace("-", "")
        pts.append({
            "end": end, "value": r["val"], "form": r["form"], "fp": f"{r.get('fy')} {r.get('fp')}",
            "filed": r["filed"],
            "source": f"https://www.sec.gov/Archives/edgar/data/{c['cik']}/{accn}/",
        })
    return {"company": c["name"], "ticker": c["ticker"], "concept": f"{taxonomy}:{concept}",
            "label": items[concept].get("label"), "points": pts}


def change(points: list[dict]) -> dict:
    """Latest value, quarter-over-quarter and year-over-year change."""
    if not points:
        return {}
    last = points[-1]
    out = {"latest_end": last["end"], "latest": last["value"]}
    if len(points) >= 2:
        p = points[-2]["value"]
        out["qoq_pct"] = round(100 * (last["value"] - p) / p, 1) if p else None
    if len(points) >= 5:
        p = points[-5]["value"]
        out["yoy_pct"] = round(100 * (last["value"] - p) / p, 1) if p else None
    first = points[0]
    out["since"] = first["end"]
    out["since_pct"] = round(100 * (last["value"] - first["value"]) / first["value"], 1) if first["value"] else None
    return out


BACKLOG = "RevenueRemainingPerformanceObligation"


def watch(tickers: list[str], concept: str = BACKLOG, since: str = "2024-01-01") -> list[dict]:
    """Track one line item across companies (default: contracted backlog / RPO)."""
    out = []
    for t in tickers:
        try:
            m = metric(t, concept)
            m["points"] = [p for p in m["points"] if p["end"] >= since]
            m["change"] = change(m["points"])
        except Exception as e:  # company may not report the tag
            m = {"ticker": t.upper(), "error": str(e)}
        out.append(m)
    return out


def _fmt(v: float) -> str:
    return f"${v / 1e6:,.1f}M"


def report_html(results: list[dict], title: str, path: Path) -> Path:
    """Small self-contained HTML report: one line chart per company plus a sourced table."""
    ok = [r for r in results if "points" in r and r["points"]]
    W, H, P = 640, 260, 48
    allv = [p["value"] for r in ok for p in r["points"]]
    alld = sorted({p["end"] for r in ok for p in r["points"]})
    vmax = max(allv) * 1.1 if allv else 1
    colors = ["#2a6df4", "#d94f30", "#1f9d6b", "#8a5cf6", "#c08a00"]
    x = lambda d: P + (W - 2 * P) * (alld.index(d) / max(1, len(alld) - 1))
    y = lambda v: H - P + -(H - 2 * P) * (v / vmax)
    svg = [f'<svg viewBox="0 0 {W} {H}" width="100%" role="img" aria-label="{title}">']
    for i in range(5):
        v = vmax * i / 4
        svg.append(f'<line x1="{P}" x2="{W-P}" y1="{y(v):.1f}" y2="{y(v):.1f}" stroke="currentColor" stroke-opacity=".12"/>')
        svg.append(f'<text x="{P-6}" y="{y(v)+4:.1f}" font-size="10" text-anchor="end" fill="currentColor" opacity=".6">{v/1e6:,.0f}M</text>')
    for d in alld[:: max(1, len(alld) // 6)]:
        svg.append(f'<text x="{x(d):.1f}" y="{H-P+18}" font-size="10" text-anchor="middle" fill="currentColor" opacity=".6">{d[:7]}</text>')
    for i, r in enumerate(ok):
        col = colors[i % len(colors)]
        pts = " ".join(f"{x(p['end']):.1f},{y(p['value']):.1f}" for p in r["points"])
        svg.append(f'<polyline points="{pts}" fill="none" stroke="{col}" stroke-width="2.5"/>')
        lp = r["points"][-1]
        svg.append(f'<text x="{x(lp["end"])+6:.1f}" y="{y(lp["value"])+4:.1f}" font-size="11" fill="{col}">{r["ticker"]}</text>')
    svg.append("</svg>")
    rows = []
    for r in results:
        if "error" in r:
            rows.append(f"<tr><td>{r['ticker']}</td><td colspan=5>not reported: {r['error'][:80]}</td></tr>")
            continue
        ch = r["change"]
        lp = r["points"][-1]
        rows.append(
            f"<tr><td><b>{r['ticker']}</b> {r['company']}</td><td>{_fmt(ch['latest'])}<br><small>{ch['latest_end']}</small></td>"
            f"<td>{ch.get('qoq_pct','')}%</td><td>{ch.get('yoy_pct','')}%</td><td>{ch['since_pct']}% since {ch['since'][:7]}</td>"
            f"<td><a href=\"{lp['source']}\">{lp['form']} filed {lp['filed']}</a></td></tr>")
    html = f"""<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title>
<style>:root{{--bg:#fbfaf7;--fg:#16181d;--mut:#6b6f78}}@media (prefers-color-scheme:dark){{:root{{--bg:#14161a;--fg:#ecebe7;--mut:#9a9ea7}}}}
body{{background:var(--bg);color:var(--fg);font:15px/1.5 -apple-system,system-ui,sans-serif;max-width:760px;margin:32px auto;padding:0 16px}}
h1{{font-size:24px;margin:0 0 4px}}p.m{{color:var(--mut);margin:0 0 20px}}table{{border-collapse:collapse;width:100%;font-size:13px;margin-top:16px}}
td,th{{text-align:left;padding:8px 6px;border-bottom:1px solid color-mix(in srgb,var(--fg) 12%,transparent);vertical-align:top}}a{{color:#2a6df4}}</style>
<h1>{title}</h1><p class="m">Contracted backlog (remaining performance obligations) from each company's own 10-Q/10-K, via SEC XBRL. Every number links to its filing.</p>
{''.join(svg)}
<table><tr><th>Company</th><th>Latest</th><th>QoQ</th><th>YoY</th><th>Trend</th><th>Source</th></tr>{''.join(rows)}</table>"""
    path.write_text(html)
    return path


if __name__ == "__main__":
    cmd, *args = sys.argv[1:] or ["watch", "RDDT", "GETY", "SSTK", "INOD"]
    if cmd == "metric":
        m = metric(*args)
        for p in m["points"][-10:]:
            print(p["end"], _fmt(p["value"]), p["form"], p["source"])
    elif cmd == "find":
        for r in find_concepts(args[0], " ".join(args[1:])):
            print(r)
    elif cmd == "watch":
        res = watch(args)
        for r in res:
            print(r["ticker"], r.get("change") or r.get("error"))
        print(report_html(res, "AI data licensing: contracted backlog", Path(__file__).parent / "backlog_report.html"))


def _frame(concept: str, period: str, unit: str = "USD") -> dict:
    d = _get(f"https://data.sec.gov/api/xbrl/frames/us-gaap/{concept}/{unit}/{period}.json")
    return {r["cik"]: r for r in d["data"]}


def screen(quarter: str = "CY2026Q3", min_backlog: float = 50e6, top: int = 15) -> dict:
    """Market-wide screen: every SEC filer's contracted backlog (RPO) vs its revenue, year over year.

    Backlog is signed future revenue, so it leads reported revenue. Two lists:
      warning: backlog shrinking while revenue still grows >15% (growth may be about to stall)
      upside:  backlog growing 50+ points faster than revenue (acceleration ahead)
    """
    y, q = int(quarter[2:6]), quarter[6:]
    prior_y, prior_q = f"CY{y-1}{q}", f"CY{y}Q{int(q[1])-1}" if q != "Q1" else f"CY{y-1}Q4"
    b_now, b_yr, b_q = _frame(BACKLOG, quarter + "I"), _frame(BACKLOG, prior_y + "I"), _frame(BACKLOG, prior_q + "I")
    REV = "RevenueFromContractWithCustomerExcludingAssessedTax"
    r_now, r_yr = _frame(REV, quarter), _frame(REV, prior_y)
    rows = []
    for cik, d in b_now.items():
        if cik in b_yr and cik in r_now and cik in r_yr and b_yr[cik]["val"] >= min_backlog and r_yr[cik]["val"] > 0:
            rows.append({
                "company": d["entityName"], "cik": cik,
                "backlog": d["val"], "backlog_yoy_pct": round(100 * (d["val"] / b_yr[cik]["val"] - 1), 1),
                "backlog_qoq_pct": round(100 * (d["val"] / b_q[cik]["val"] - 1), 1) if b_q.get(cik, {}).get("val") else None,
                "revenue": r_now[cik]["val"], "revenue_yoy_pct": round(100 * (r_now[cik]["val"] / r_yr[cik]["val"] - 1), 1),
                "source": f"https://www.sec.gov/Archives/edgar/data/{cik}/{d['accn'].replace('-', '')}/",
            })
    warn = sorted([r for r in rows if r["revenue_yoy_pct"] > 15 and r["backlog_yoy_pct"] < 0], key=lambda r: r["backlog_yoy_pct"])
    up = sorted([r for r in rows if r["backlog_yoy_pct"] > r["revenue_yoy_pct"] + 50 and r["backlog"] >= 500e6], key=lambda r: -r["backlog_yoy_pct"])
    return {"quarter": quarter, "companies_screened": len(rows), "warning": warn[:top], "upside": up[:top], "all": rows}
