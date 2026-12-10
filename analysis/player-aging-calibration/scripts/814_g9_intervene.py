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


if __name__ == "__main__" and "--inverse" not in sys.argv:
    main(sys.argv[1], sys.argv[2:])


# ------------------------------------------------------------------ inverse with the causal J (run: 814 ... --inverse)
SK = ["ins", "dnk", "ft", "fg", "tp", "oiq", "diq", "drb", "pss", "reb"]
CHI = ["pts36", "plays36", "ts", "tpar", "rim_share", "mid_share", "ast36", "tov100", "orb36", "drb36", "stl36", "blk36",
       "pf36"]


def inverse(per_csv, raw_csv, gaps_csv, arm, out, lam=0.5):
    """Per age band: the skill mean shifts dm (points a year) that close arm's box gap (NBA - arm) through J = the
    intervention's per-point effects (all players).  And the veteran account: NBA's 5-year box change at 31-35
    (1 x 29-31 + 3 x 32-34 + 1 x 35-38 band means) minus what five years of the physical path do (phys5),
    solved for the 5-year skill change that the rest asks, next to PX8k's own skill5."""
    P = pd.read_csv(per_csv)
    P = P[P.pg == "all"].set_index("k")
    E = pd.read_csv(raw_csv)
    E = E[E.pg == "all"].set_index("iv").drop(columns="pg").astype(float)
    g = pd.read_csv(gaps_csv)
    chs = [c for c in CHI if c in P.columns and c in set(g.ch)]
    J = P.loc[SK, chs]
    Jse = P.loc[SK, [c + "_z" for c in chs]]
    rows = []
    x = g[g.arm == arm]
    for b, q in x.groupby("band"):
        q = q.set_index("ch").reindex(chs)
        A = J.T.to_numpy() / q.se.to_numpy()[:, None]
        y = ((q.nba - q.sim) / q.se).to_numpy()
        dm = np.linalg.solve(A.T @ A + lam * np.eye(len(SK)), A.T @ y)
        rows.append(dict(band=b, **dict(zip(SK, dm)), rms_before=float(np.sqrt((y ** 2).mean())),
                         rms_after=float(np.sqrt(((y - A @ dm) ** 2).mean()))))
    R = pd.DataFrame(rows).set_index("band")
    R.to_csv(out / f"inverse_causal_{arm}.csv")
    print(f"\n== inverse with the causal J for {arm} (points a year per skill that close the box gaps)\n" + R.round(2).to_string())
    # veteran account
    wts = {"29-31": 1, "32-34": 3, "35-38": 1}
    nb = g[(g.arm == arm) & g.band.isin(wts)].assign(w=lambda q: q.band.map(wts))
    nba5 = nb.groupby("ch").apply(lambda q: (q.nba * q.w).sum(), include_groups=False)
    sim5 = nb.groupby("ch").apply(lambda q: (q.sim * q.w).sum(), include_groups=False)
    se5 = nb.groupby("ch").apply(lambda q: np.sqrt(((q.se * q.w) ** 2).sum()), include_groups=False)
    V = pd.DataFrame({"NBA_5y": nba5, f"{arm}_5y": sim5, "phys5": E.loc["phys5"], "skill5": E.loc["skill5"],
                      "both": E.loc["phys5+skill5"], "se_phys5": np.nan}).reindex(chs)
    V["NBA_minus_phys"] = V.NBA_5y - V.phys5
    seu = np.sqrt(se5.reindex(chs) ** 2 + E.loc["phys5", [c + "_se" for c in chs]].to_numpy().astype(float) ** 2)
    # usage (pts36, plays36) is left out in the second fit: NBA veterans' usage falls by role (coaches, deference),
    # which GameSim can only express by cutting scoring ratings
    for label, use in (("all channels", chs), ("without usage", [c for c in chs if c not in ("pts36", "plays36")])):
        ii = [chs.index(c) for c in use]
        A = J.T.to_numpy()[ii] / seu.to_numpy()[ii][:, None]
        y = (V.NBA_minus_phys / seu).to_numpy(float)[ii]
        for lam_v in (0.5, 2.0):
            ds = np.linalg.solve(A.T @ A + lam_v * np.eye(len(SK)), A.T @ y)
            V[f"fit_{label[:3]}_lam{lam_v}"] = (J.T.to_numpy() @ ds)
            print(f"\n   5-year skill change (31-35) asked by NBA - phys5 through J, {label} (lam {lam_v}):  "
                  + "  ".join(f"{k} {v:+.1f}" for k, v in zip(SK, ds)))
    print("   PX8k's own 5-year skill change (skill5):  ins -1.7  dnk -3.2  ft -1.4  fg -1.6  tp -2.0  oiq -3.9  diq -1.4"
          "  drb -2.1  pss -2.3  reb -2.4")
    V.to_csv(out / f"veteran_{arm}.csv")
    print("\n== veterans, 5 years at 31-35: NBA, the arm, the physical path alone, PX8k's skill change alone, both\n"
          + V.drop(columns=["se_phys5"]).round(3).to_string())


if __name__ == "__main__" and "--inverse" in sys.argv:
    # 814_g9_intervene.py --inverse OUT_DIR GAPS_CSV ARM...   (OUT_DIR holds per_point.csv and effects_raw.csv)
    o = Path(sys.argv[2])
    for arm_ in sys.argv[4:]:
        inverse(o / "per_point.csv", o / "effects_raw.csv", sys.argv[3], arm_, o)
