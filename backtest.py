"""Does 'backlog falling while revenue grows' predict a revenue slowdown? Test on every quarter since 2021."""
import json, statistics as st
import filings

REVS = ["RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues"]

def rev_frame(p):
    out = {}
    for c in reversed(REVS):  # first concept wins
        try:
            out.update({k: v["val"] for k, v in filings._frame(c, p).items()})
        except Exception:
            pass
    return out

def bl_frame(p):
    try:
        return {k: v["val"] for k, v in filings._frame(filings.BACKLOG, p + "I").items()}
    except Exception:
        return {}

Q = [f"CY{y}Q{q}" for y in range(2020, 2027) for q in range(1, 5)]
Q = Q[:Q.index("CY2026Q3") + 1]
R = {p: rev_frame(p) for p in Q}
B = {p: bl_frame(p) for p in Q}
print({p: (len(R[p]), len(B[p])) for p in Q[-4:]})

def g(d, a, b, k):
    return d[a][k] / d[b][k] - 1 if k in d[a] and k in d[b] and d[b][k] > 0 else None

rows = []
for i in range(4, len(Q) - 4):
    t, ly, nx = Q[i], Q[i - 4], Q[i + 4]
    for k in B[t]:
        if B[ly].get(k, 0) < 50e6: continue
        bg, rg, rg_next = g(B, t, ly, k), g(R, t, ly, k), g(R, nx, t, k)
        if None in (bg, rg, rg_next): continue
        rows.append({"q": t, "cik": k, "bg": bg, "rg": rg, "rg_next": rg_next})
json.dump(rows, open(".cache/backtest_rows.json", "w"))
print("observations", len(rows), "quarters", len({r['q'] for r in rows}))

def summary(sel, name):
    if not sel: print(name, 0); return
    decel = [r["rg_next"] - r["rg"] for r in sel]
    slowed = sum(1 for r in sel if r["rg_next"] < r["rg"]) / len(sel)
    halved = sum(1 for r in sel if r["rg_next"] < r["rg"] / 2) / len(sel)
    print(f"{name}: n={len(sel)} median growth now {st.median(r['rg'] for r in sel):.1%} -> next yr {st.median(r['rg_next'] for r in sel):.1%} | slowed {slowed:.0%} | growth halved {halved:.0%} | median change {st.median(decel):+.1%}")

grow = [r for r in rows if r["rg"] > 0.15]
summary([r for r in grow if r["bg"] < 0], "WARNING (rev>15%, backlog down)")
summary([r for r in grow if r["bg"] >= 0], "CONTROL (rev>15%, backlog up)")
summary([r for r in grow if r["bg"] > r["rg"] + 0.5], "UPSIDE (backlog >> rev)")
summary([r for r in grow if 0 <= r["bg"] <= r["rg"] + 0.5], "rest of growers")
