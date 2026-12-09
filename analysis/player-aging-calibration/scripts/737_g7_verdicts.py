"""Growth round 8, study 37: the preregistered verdicts of EVIDENCE sec 28, item by item, with 90% intervals.

usage: 737_g7_verdicts.py JACKKNIFE_CSV REPLAY_POOLED_CSV TAIL_RANK_CSV OUT_MD ARM [ARM ...]
  pass   the whole interval (estimate +- 1.645 se) is inside the line
  FAIL   the whole interval is outside the line
  open   the line lies inside the interval
Panel items use the delete-one-seed jackknife se (734); replay items the exact 42-cell pooled estimates (736) with
binomial / across-cell se, combined with the NBA reference se where the reference is estimated; D1 and C5 are judged
against PD9U as their lines are, without an interval.
"""
import sys

import numpy as np
import pandas as pd

jk, rp, tr, out, arms = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5:]
J = pd.read_csv(jk)
R = pd.read_csv(rp)
T = pd.read_csv(tr)
Z = 1.645
rows = []


def judge(lo, hi, v, se):
    if not np.isfinite(v):
        return "n/a"
    a, b = (v - Z * se, v + Z * se) if np.isfinite(se) else (v, v)
    if a >= lo and b <= hi:
        return "pass"
    if b < lo or a > hi:
        return "FAIL"
    return "open"


def put(item, what, arm, v, se, lo, hi, note=""):
    v = np.nan if v is None else float(v)
    se = np.nan if se is None else float(se)
    rows.append({"item": item, "measure": what, "arm": arm, "value": v, "se": se,
                 "line": f"{lo:g}..{hi:g}".replace("-inf..", "<= ").replace("..inf", " or more"),
                 "verdict": judge(lo, hi, v, se), "note": note})


def jrow(prefix, contains, tag="[v0]"):
    x = J[J.key.str.startswith(prefix) & J.key.str.contains(contains, regex=False) & J.key.str.endswith(tag)]
    return x.set_index("arm")


inf = np.inf
for a in arms:
    x = jrow("A2b", "27 / at 28")
    put("A2b", "share any technical |d|>=8 at 27 / at 28", a, x.full.get(a), x.jk_se.get(a), .75, 1.33)
    x = jrow("A3 ", "24-27")
    put("A3", "reduction vs PD9U of stable |d|>=8 at 24-27", a, x.full.get(a), x.jk_se.get(a), .20, inf)
    x = jrow("A4 ", "reversal")
    put("A4", "same-team healthy reversal, worst rating", a, x.full.get(a), x.jk_se.get(a), -inf, .005)
    for band in ("<=23", "24-27", "28-31"):
        x = jrow("B6", f"4-season change of standardized BPM, age {band}")
        put("B6", f"4-season BPM change variance ratio, {band}", a, x.full.get(a), x.jk_se.get(a), .85, 1.15)
    for band in ("29-31", "32-34", "35+"):
        x = jrow("C1 ", f"all pairs >=100 FTA, {band}")
        put("C1", f"FT% pp/yr gap to NBA, {band}", a, x.full.get(a), x.jk_se.get(a), -inf, .25)
    x = jrow("C3", "four years later")
    put("C3", "FT >= .80 shooters still >= .80 four years later", a, x.full.get(a), x.jk_se.get(a), .74, inf)
    x = jrow("B5'", "late picks (15-60)")
    put("B5'", "late picks ever elite, z vs NBA", a, x.full.get(a), x.jk_se.get(a), -2, 2)
    for c in ("ever elite by pick band", "top-14 failure by pick band"):
        x = jrow("B5'", c)
        put("B5'", f"{c}: max |z|", a, x.full.get(a), x.jk_se.get(a), -inf, 2)
    b1 = J[J.key.str.startswith("B1z") & (J.arm == a)]
    for r in b1.itertuples():
        put("B1", "permanent dispersion z ratio " + r.key.split("| ")[1], a, r.full, r.jk_se, .85, 1.15)
    # replay items, exact 42-cell pooling
    g = R[R.arm == a].set_index("measure")
    n = R[R.arm == "NBA"].set_index("measure")
    for m in g.index:
        r = g.loc[m]
        if r["item"] == "A4'":
            put("A4'", "strict reversal rate, worst rating", a, r.value, r.se, -inf, .005, m.split("(")[-1].rstrip(")"))
        elif r["item"] == "B3":
            gap = abs(r.value - n.loc[m, "value"])
            put("B3", f"{m}: gap to the audit's NBA window", a, gap, r.se, -inf, .05, "NBA reference is one 1999-2009 window")
        elif r["item"] == "C2":
            ratio = r.value / n.loc[m, "value"]
            se = ratio * np.hypot(r.se / r.value, n.loc[m, "se"] / n.loc[m, "value"])
            put("C2", f"{m}: ratio to NBA", a, ratio, se, -inf, 1.4, f"NBA blocks {n.loc[m, 'n']:.0f}")
        elif r["item"] == "C4":
            tol = .6 if "mpg" in m else .15
            put("C4", f"{m}: gap to NBA", a, abs(r.value - n.loc[m, "value"]), np.hypot(r.se, n.loc[m, "se"]), -inf, tol)
        elif r["item"] == "E1":
            put("E1", m, a, r.value, r.se, .22, .32)
        elif r["item"] == "D1":
            p = R[(R.arm == "PD9U") & (R.measure == m)].value.iloc[0]
            put("D1", m, a, r.value, np.nan, -inf, p + 1, "line PD9U + 1")
        elif r["item"] == "C5":
            p = abs(R[(R.arm == "PD9U") & (R.measure == m)].value.iloc[0] - n.loc[m, "value"])
            put("C5", f"{m}: gap to NBA", a, abs(r.value - n.loc[m, "value"]), np.nan, -inf, p + .05, "line PD9U gap")
# B3' and the tail (study 35): sim minus NBA with the combined se; "differs" when |z| > 2 (the audit's B3' line)
for (part, m), g in T.groupby(["part", "measure"]):
    if m in ("n", "r_ovr", "rel_ovr_bpm") or "NBA" not in set(g.arm):
        continue
    nb = g[g.arm == "NBA"].iloc[0]
    for a in arms:
        if a not in set(g.arm):
            continue
        x = g[g.arm == a].iloc[0]
        d, se = x.value - nb.value, np.hypot(x.se, nb.se)
        rows.append({"item": "B3'" if part == "R" else part, "measure": f"{m}: arm - NBA ({nb.value:.3f})", "arm": a, "value": d, "se": se,
                     "line": "|z| <= 2", "verdict": f"z {d / se:+.2f} " + ("differs" if abs(d / se) > 2 else "consistent"), "note": ""})
D = pd.DataFrame(rows)
D.to_csv(out.replace(".md", ".csv"), index=False)
lines = ["# Preregistered verdicts (EVIDENCE sec 28): 90% intervals\n", "| item | measure | " + " | ".join(arms) + " | line |", "|---|---|" + "---|" * len(arms) + "---|"]
for (item, m), g in D.groupby(["item", "measure"], sort=False):
    g = g.set_index("arm")
    cells = [f"{g.loc[a, 'value']:.4g} ± {1.645 * g.loc[a, 'se']:.2g} {g.loc[a, 'verdict']}" if a in g.index and np.isfinite(g.loc[a, 'se'])
             else (f"{g.loc[a, 'value']:.4g} {g.loc[a, 'verdict']}" if a in g.index else "") for a in arms]
    lines.append(f"| {item} | {m} | " + " | ".join(cells) + f" | {g.line.iloc[0]} |")
lines.append("\n## Tail and rank persistence (study 35)\n")
lines.append(T.pivot_table(index=["part", "measure"], columns="arm", values="value").round(3).to_string())
lines.append("\nstandard errors\n")
lines.append(T.pivot_table(index=["part", "measure"], columns="arm", values="se").round(3).to_string())
open(out, "w").write("\n".join(lines) + "\n")
print("\n".join(lines))
print(D.groupby(["arm", "verdict"]).size().unstack(fill_value=0))
