"""Growth G9, study 814: what each rating does in GameSim, by fixed-input intervention (common random numbers).

usage: 814_g9_intervene.py OUT_DIR intervene__*.json.gz ...
Each file: one opening league; the same games played untouched (base) and once per intervention, in which a random
half of the rostered players had ratings changed.  For player i in intervention v: change of his per-36 rates
(and minutes) between the intervened and the base replay.  The effect of v on a treated player is
mean(change | treated) - mean(change | control), which removes what the intervention did to everyone through
teammates, opponents and the league's equilibrium; it is reported per rating point (+8 and -8 averaged, sign kept)
by position group and overall, minute-weighted (base minutes), with a standard error over files x players.
"""
import gzip
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

R15 = ["hgt", "stre", "spd", "jmp", "endu", "ins", "dnk", "ft", "fg", "tp", "oiq", "diq", "drb", "pss", "reb"]


def rates(a, keys):
    s = dict(zip(keys, a))
    m = max(s["min"], 1e-9)
    fga = s["fga"]
    tsa = fga + 0.44 * s["fta"]
    plays = fga + 0.44 * s["fta"] + s["tov"]
    return {
        "min_g": s["min"] / max(s["gp"], 1),
        "pts36": 36 * s["pts"] / m, "plays36": 36 * plays / m, "ast36": 36 * s["ast"] / m, "tov36": 36 * s["tov"] / m,
        "tov100": 100 * s["tov"] / plays if plays > 0 else np.nan,
        "orb36": 36 * s["orb"] / m, "drb36": 36 * s["drb"] / m, "stl36": 36 * s["stl"] / m, "blk36": 36 * s["blk"] / m,
        "pf36": 36 * s["pf"] / m, "fta36": 36 * s["fta"] / m, "tpa36": 36 * s["tpa"] / m,
        "tpar": s["tpa"] / fga if fga > 0 else np.nan,
        "rim_share": s["fgaAtRim"] / fga if fga > 0 else np.nan,
        "post_share": s["fgaLowPost"] / fga if fga > 0 else np.nan,
        "mid_share": s["fgaMidRange"] / fga if fga > 0 else np.nan,
        "ts": s["pts"] / (2 * tsa) if tsa > 0 else np.nan,
        "rim_pct": s["fgAtRim"] / s["fgaAtRim"] if s["fgaAtRim"] > 0 else np.nan,
        "tp_pct": s["tp"] / s["tpa"] if s["tpa"] > 0 else np.nan,
        "ft_pct": s["ft"] / s["fta"] if s["fta"] > 0 else np.nan,
        "pm36": 36 * s["pm"] / m,
    }


def load(paths):
    rows = []
    for p in paths:
        d = json.load(gzip.open(p))
        keys = d["statKeys"]
        info = {str(q["pid"]): q for q in d["players"]}
        base = {pid: rates(v, keys) for pid, v in d["base"].items()}
        bmin = {pid: v[keys.index("min")] for pid, v in d["base"].items()}
        for res in d["results"]:
            tr = set(map(str, res["treated"]))
            for pid, v in res["sums"].items():
                if pid not in base or bmin[pid] < 300:
                    continue
                r = rates(v, keys)
                q = info[pid]
                rows.append({"file": Path(p).name, "iv": res["name"], "pid": pid, "treated": pid in tr, "w": bmin[pid],
                             "age": q["age"], "pos": q["pos"], "ovr": q["ovr"], **{f"r_{k}": q["ratings"][k] for k in R15},
                             **{c: r[c] - base[pid][c] for c in r}, **{f"b_{c}": base[pid][c] for c in r}})
    return pd.DataFrame(rows)


def posgroup(pos):
    return np.where(pos.isin(["PG", "SG", "G"]), "G", np.where(pos.isin(["C", "FC", "PF"]), "B", "W"))


def effect(x, ch):
    """treated - control, minute-weighted, SE from the two groups' weighted variances."""
    out = {}
    for c in ch:
        t, u = x[x.treated & x[c].notna()], x[~x.treated & x[c].notna()]
        if len(t) < 20 or len(u) < 20:
            out[c], out[c + "_se"] = np.nan, np.nan
            continue
        mt, mu = np.average(t[c], weights=t.w), np.average(u[c], weights=u.w)
        vt = np.average((t[c] - mt) ** 2, weights=t.w) / len(t)
        vu = np.average((u[c] - mu) ** 2, weights=u.w) / len(u)
        out[c], out[c + "_se"] = mt - mu, np.sqrt(vt + vu)
    return out


def main(out_dir, paths):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    pd.set_option("display.width", 260)
    pd.set_option("display.max_columns", 60)
    pd.set_option("display.max_rows", 500)
    D = load(paths)
    D["pg"] = posgroup(D.pos)
    ch = ["min_g", "pts36", "plays36", "ts", "tpar", "rim_share", "post_share", "mid_share", "rim_pct", "tp_pct", "ast36",
          "tov100", "orb36", "drb36", "stl36", "blk36", "pf36", "fta36", "pm36"]
    print("files", D.file.nunique(), "rows", len(D))
    rows = []
    for (iv, pg), x in pd.concat([D, D.assign(pg="all")]).groupby(["iv", "pg"]):
        rows.append({"iv": iv, "pg": pg, **effect(x, ch)})
    E = pd.DataFrame(rows)
    E.to_csv(out / "effects_raw.csv", index=False)
    # per rating point: (effect(+8) - effect(-8)) / 16
    per = []
    for k in R15:
        for pg in ["all", "G", "W", "B"]:
            a = E[(E.iv == f"{k}+8") & (E.pg == pg)]
            b = E[(E.iv == f"{k}-8") & (E.pg == pg)]
            if a.empty or b.empty:
                continue
            r = {"k": k, "pg": pg}
            for c in ch:
                r[c] = (a[c].iat[0] - b[c].iat[0]) / 16
                r[c + "_z"] = r[c] / (np.hypot(a[c + "_se"].iat[0], b[c + "_se"].iat[0]) / 16)
                r[c + "_curv"] = (a[c].iat[0] + b[c].iat[0]) / 2  # nonlinearity: + and - not symmetric
            per.append(r)
    P = pd.DataFrame(per)
    P.to_csv(out / "per_point.csv", index=False)
    show = ["min_g", "pts36", "plays36", "ts", "tpar", "rim_share", "rim_pct", "tp_pct", "ast36", "tov100", "orb36", "drb36",
            "stl36", "blk36", "pf36", "fta36", "pm36"]
    scale = {"ts": 100, "tpar": 100, "rim_share": 100, "post_share": 100, "mid_share": 100, "rim_pct": 100, "tp_pct": 100}
    for pg in ["all", "G", "W", "B"]:
        t = P[P.pg == pg].set_index("k")[show].copy()
        for c, s_ in scale.items():
            if c in t:
                t[c] *= s_
        print(f"\n== effect of +10 rating points on a player ({pg}); percentages in points\n" + (10 * t).round(2).to_string())
        print(f"\n   |z| of the per-point effect ({pg})\n" + P[P.pg == pg].set_index("k")[[c + "_z" for c in show]].abs().round(1)
              .rename(columns=lambda c: c[:-2]).to_string())
    # aging packages
    pk = E[E.iv.isin(["phys5", "skill5", "phys5+skill5"])].copy()
    for c, s_ in scale.items():
        pk[c] *= s_
        pk[c + "_se"] *= s_
    print("\n== five years at 31-35: verified physical path (phys5), PX8k's skill change (skill5), both\n"
          + pk.set_index(["iv", "pg"])[show].round(2).to_string())
    print("\n   SE\n" + pk.set_index(["iv", "pg"])[[c + "_se" for c in show]].round(2).to_string())


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
