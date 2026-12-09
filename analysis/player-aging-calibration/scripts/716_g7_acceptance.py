"""Growth round 7, study 16: the acceptance criteria of results/g7/ACCEPTANCE.md, item by item, for every arm.

usage: 716_g7_acceptance.py ARM [ARM ...]          (PD9U is always included as the reference)
Inputs (same run of studies; G7_SUFFIX selects the development '_native' or the held-out '_holdout' outputs):
  spec tables            cloud/pd/<ARM>.json (A1, A2 smoothness)
  G7_PANEL               native player-year panel (A2 27/28, B5, C7)
  native_checks{S}.csv   study 711 (A3, A4, C6, E2, F)
  change_persistence{S}  study 701 (A5)
  permanent_z{S}.csv     study 713 (B1)
  skill_comovement{S}    study 702 (B2)
  vet_ft{S}.csv          study 704 (C1, C3)
  G7_REPLAY_OUT/<ARM>/   study 714, the independent audit's own estimators (B3, B4, C2, C4, C5, D1, E1, F)
Each line: value per arm, the pass line, and PASS / FAIL / REPORT. 'regress' = an item PD9U passes that the arm fails.
Output: results/g7/acceptance{S}.md
"""
import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
G7 = ROOT / "results/g7"
SUF = os.environ.get("G7_SUFFIX", "_native")
REP = ROOT / os.environ.get("G7_REPLAY_OUT", "results/g7/audit_replay")
PANEL = Path(os.environ.get("G7_PANEL") or G7 / "native_player_years_g7.parquet")
TECH = ["ins", "dnk", "ft", "fg", "tp", "oiq", "diq", "drb", "pss", "reb"]
KEYS = ["stre", "spd", "jmp", "endu", "ins", "dnk", "ft", "fg", "tp", "oiq", "diq", "drb", "pss", "reb"]
lines = []


def out(item, what, vals, line, verdict):
    lines.append((item, what, vals, line, verdict))


def fmt(d, nd=3):
    return " / ".join(f"{k} {v:.{nd}f}" if isinstance(v, (float, np.floating)) and np.isfinite(v) else f"{k} {v}"
                      for k, v in d.items())


def verdicts(vals, ok, arms):
    """PASS/FAIL per arm; 'regress' when PD9U passes and the arm does not."""
    res = {}
    for a in arms:
        v = vals.get(a)
        res[a] = "n/a" if v is None or (isinstance(v, float) and not np.isfinite(v)) else ("PASS" if ok(v) else "FAIL")
    base = res.get("PD9U")
    return ", ".join(f"{a}:{r}" + (" (regress)" if base == "PASS" and r == "FAIL" and a != "PD9U" else "")
                     for a, r in res.items())


def spec(arm):
    return json.load(open(ROOT / "cloud/pd" / f"{arm}.json"))


def replay(name, arms):
    parts = []
    for x in arms:
        f = REP / x / name
        if f.exists():
            t = pd.read_csv(f, low_memory=False)
            parts.append(t[t.arm.isin([x] + (["OLD", "NBA"] if x == "PD9U" else []))])
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()


def main(arms):
    arms = ["PD9U"] + [a for a in arms if a != "PD9U"]
    cand = [a for a in arms if a != "PD9U"]
    # ---------------- A. rating dynamics
    P = spec("PD9U")
    yr = np.arange(19, 41)

    def tab_(S, kind, k):
        return np.interp(yr, S["knots"], S[kind][k])
    for a in cand:
        S = spec(a)
        worst = {}
        for k in KEYS:
            d = np.abs(tab_(S, "mean", k) - tab_(P, "mean", k))
            if k in ("ft", "tp"):
                d = d[yr < 28]
            worst[k] = float(d.max())
        out("A1", f"{a}: max |mean - PD9U| per year, all ratings except veteran ft/tp (28+)", fmt({"max": max(worst.values())}, 2),
            "<= 0.3", "PASS" if max(worst.values()) <= .3 else "FAIL")
    sm = {}
    for a in arms:
        S = spec(a)
        r = 1.0
        for k in KEYS:
            s = tab_(S, "sd", k)[(yr >= 20) & (yr <= 38)]
            q = s[1:] / s[:-1]
            r = max(r, float(np.max(np.maximum(q, 1 / q))))
        sm[a] = r
    out("A2a", "largest adjacent-age sd ratio, any rating, 20-38 (spec)", fmt(sm), "<= 1.25", verdicts(sm, lambda v: v <= 1.25, arms))
    nc = pd.read_csv(G7 / f"native_checks{SUF.replace('_native', '')}.csv")

    def chk(check, group):
        x = nc[(nc.check == check) & (nc.group == group)]
        return {a: float(x.loc[x.arm == a, "value"].iloc[0]) if (x.arm == a).any() else np.nan for a in ["OLD"] + arms}
    r27, r28 = chk("any8_all", "27-27"), chk("any8_all", "28-28")
    ratio = {a: r27[a] / r28[a] for a in arms}
    out("A2b", "share any technical |d|>=8 at 27 / at 28", fmt(ratio, 2), "0.75-1.33", verdicts(ratio, lambda v: .75 <= v <= 1.33, arms))
    st = chk("any8_stable", "24-27")
    red = {a: 1 - st[a] / st["PD9U"] for a in cand}
    out("A3", "stable (same team, healthy, steady minutes) any technical |d|>=8 at 24-27: " + fmt({a: st[a] for a in arms}),
        fmt(red, 2) + " reduction vs PD9U", ">= 0.20", verdicts(red, lambda v: v >= .2, cand))
    rv = nc[nc.check == "reversal_stable"].pivot_table(index="arm", columns="group", values="value")
    mx = {a: float(rv.loc[a].max()) for a in arms if a in rv.index}
    out("A4", "same-team healthy reversal >=8 then >=8 back, worst rating", fmt(mx, 4), "<= 0.005", verdicts(mx, lambda v: v <= .005, arms))
    hr = replay("healthy_same_team_reversal_counts.csv", arms)
    if len(hr):
        w = hr.assign(s=hr.reversals / hr.n).groupby("arm").s.max().to_dict()
        out("A4'", "audit strict estimator (three seasons, 750+ each, low injury), worst rating", fmt(w, 4), "<= 0.005",
            verdicts(w, lambda v: v <= .005, arms))
    cp = pd.read_csv(G7 / f"change_persistence{SUF}.csv")
    rr = cp[cp.channel.str.startswith("rating_") & cp.grp.isin(arms)]
    a5 = {a: float(np.nanmax(np.abs(rr.loc[rr.grp == a, ["rho1", "rho2"]].to_numpy()))) for a in arms if (rr.grp == a).any()}
    out("A5'", "study 701 rating channels (regulars, band-pooled mean): largest |lag-1 / lag-2 autocorrelation|; the physical "
        "ratings at 28-31 carry the within-band age trend of the mean", fmt(a5, 3), "report", "REPORT")
    a5 = growth_autocorr(arms)
    out("A5", "growth draws themselves (direct offseason steps, age-specific mean removed): largest |lag-1 / lag-2 corr| "
        "over 14 ratings x 4 age bands", fmt(a5, 3), "<= 0.05", verdicts(a5, lambda v: v <= .05, arms))
    # ---------------- B. multi-year paths
    pz = pd.read_csv(G7 / f"permanent_z{SUF}.csv")
    B1 = ["bpm", "plays36", "ast36", "tov36", "ft_pct", "tpar"]
    pz = pz[pz.channel.isin(B1) & pz.grp.isin(arms)]
    tab = pz.pivot_table(index=["channel", "band"], columns="grp", values="z_ratio")
    for a in arms:
        if a not in tab:
            continue
        inside = tab[a].between(.85, 1.15)
        fails = [f"{c} {b} {v:.2f}" for (c, b), v, ok in zip(tab.index, tab[a], inside) if not ok]
        regress = [f"{c} {b}" for (c, b), ok, okp in zip(tab.index, inside, tab["PD9U"].between(.85, 1.15)) if okp and not ok]
        enter = [f"{c} {b}" for (c, b), ok, okp in zip(tab.index, inside, tab["PD9U"].between(.85, 1.15)) if ok and not okp]
        out("B1", f"{a}: permanent dispersion z ratio outside .85-1.15 ({int(inside.sum())}/{len(inside)} inside)",
            "; ".join(fails) or "none", "PD9U failures enter, passes stay",
            ("REGRESS " + ", ".join(regress) if regress and a != "PD9U" else "no regressions") + (" | entered: " + ", ".join(enter) if enter and a != "PD9U" else ""))
    sc = pd.read_csv(G7 / f"skill_comovement{SUF}.csv")
    for pair in ["ast36~tov36", "fta36~tov36", "ast36~fta36"]:
        for band in sc.band.unique():
            x = sc[(sc.pair == pair) & (sc.band == band)].set_index("grp").perm_corr
            if "NBA" not in x:
                continue
            gap = {a: abs(x[a] - x["NBA"]) for a in arms if a in x}
            out("B2", f"permanent corr {pair} {band}: NBA {x['NBA']:.2f}; " + fmt({a: x[a] for a in arms if a in x}, 2),
                "|gap| " + fmt(gap, 2), "gap < PD9U gap", verdicts(gap, lambda v, g=gap["PD9U"]: v < g - .02, cand))
    rm = replay("rank_mobility.csv", arms)
    if len(rm):
        m = rm.groupby("arm")[["r_given_survival", "young_top_decile_kept", "peak_top_from_below_80pct"]].mean()
        for c in m.columns:
            gap = {a: abs(m.loc[a, c] - m.loc["NBA", c]) for a in arms if a in m.index}
            out("B3", f"rank mobility {c}: NBA {m.loc['NBA', c]:.3f}; " + fmt({a: m.loc[a, c] for a in arms if a in m.index}),
                "|gap| " + fmt(gap), "<= 0.05", verdicts(gap, lambda v: v <= .05, arms))
        ref = b3_reference()
        se_sim = rm[rm.arm != "NBA"].groupby("arm")[list(m.columns)].agg(lambda x: x.std() / np.sqrt(len(x)))
        for c in m.columns:
            mu, se = ref[c]
            z = {a: (m.loc[a, c] - mu) / np.hypot(se, se_sim.loc[a, c]) for a in arms if a in m.index}
            out("B3'", f"rank mobility {c}, powered NBA reference (sim-cell-shaped windows 1994-2014, n >= 23 each): NBA {mu:.3f} (se {se:.3f}); "
                + fmt({a: m.loc[a, c] for a in arms if a in m.index}), "z " + fmt(z, 2), "|z| <= 2", verdicts(z, lambda v: abs(v) <= 2, arms))
    ef = replay("episode_followthrough.csv", arms)
    if len(ef):
        e = ef[(ef.direction == "rise") & ef.age_band.isin(["21–23", "24–27"]) & ef.skill.isin(["ins", "dnk", "fg", "tp", "ft", "oiq", "drb", "pss"])]
        v = e.groupby("arm").apply(lambda z: np.average(z.retains_half_in_2yr, weights=z.n_2yr.clip(lower=1)), include_groups=False).to_dict()
        out("B4", "technical rises >= 8 at 21-27: share keeping >= half after 2 years", fmt({a: v[a] for a in ["OLD"] + arms if a in v}),
            ">= 0.80", verdicts(v, lambda x: x >= .8, arms))
    b5(arms)
    b3_direct(arms)
    b6(arms)
    # ---------------- C. veterans
    vf = pd.read_csv(G7 / f"vet_ft{SUF}.csv")
    a_ = vf[vf.est == "A_pairs_100"].pivot_table(index="band", columns="grp", values="mean_pp")
    se_ = vf[vf.est == "A_pairs_100"].pivot_table(index="band", columns="grp", values="se_pp")
    for band in ["29-31", "32-34", "35+"]:
        zz = {a: (a_.loc[band, a] - a_.loc[band, "NBA"]) / np.hypot(se_.loc[band, a], se_.loc[band, "NBA"]) for a in arms}
        out("C1'", f"FT% pp/yr {band}, gap in combined standard errors (NBA se {se_.loc[band, 'NBA']:.2f})", "z " + fmt(zz, 2), "|z| <= 2", verdicts(zz, lambda v: abs(v) <= 2, arms))
        gap = {a: abs(a_.loc[band, a] - a_.loc[band, "NBA"]) for a in arms}
        out("C1", f"FT% pp/yr, all pairs >=100 FTA, {band}: NBA {a_.loc[band, 'NBA']:.2f}; " + fmt({a: a_.loc[band, a] for a in arms}, 2),
            "|gap| " + fmt(gap, 2), "<= 0.25", verdicts(gap, lambda v: v <= .25, arms))
    fp = replay("native_veteran_free_throw_path.csv", arms)
    if len(fp):
        f = fp[(fp.attempts_each == 250) & (fp["sample"] == "all")]
        for band in ["(28, 31]", "(31, 34]"]:
            x = f[f.age_band == band].set_index("arm").at_least_5pp_fall
            ratio = {a: x[a] / x["NBA"] for a in arms if a in x}
            out("C2", f"FT 2+2-season blocks (250 FTA) falling >= 5pp, ages {band}: NBA {x['NBA']:.3f}; " + fmt({a: x[a] for a in arms if a in x}),
                "ratio to NBA " + fmt(ratio, 2), "<= 1.4", verdicts(ratio, lambda v: v <= 1.4, arms))
    d = vf[vf.est == "D_retention>=.80"].set_index("grp").share_still
    out("C3", f"FT >= .80 shooters at 29-31 still >= .80 four years later: NBA {d['NBA']:.3f}", fmt({a: d[a] for a in arms if a in d}),
        ">= 0.74", verdicts({a: d[a] for a in arms if a in d}, lambda v: v >= .74, arms))
    bx = replay("box_age_changes.csv", arms)
    if len(bx):
        b = bx[bx.mp82_min == 750]
        for metric, band, tol in [("bpm", "32–34", .15), ("bpm", "35–37", .15), ("mpg", "35–37", .6)]:
            x = b[(b.metric == metric) & (b.age_band == band)].set_index("arm").mean_change
            gap = {a: abs(x[a] - x["NBA"]) for a in arms if a in x}
            out("C4", f"{metric} yearly change {band} (750+ both): NBA {x['NBA']:.3f}; " + fmt({a: x[a] for a in ["OLD"] + arms if a in x}),
                "|gap| " + fmt(gap), f"<= {tol}", verdicts(gap, lambda v, t=tol: v <= t, arms))
    tr = replay("three_point_role_diagnostics.csv", arms)
    if len(tr):
        h1 = tr[(tr.horizon == 1) & (tr.stratum == "all") & tr.age_band.isin(["32–34", "35–37"])]
        g = h1.groupby(["arm", "age_band"]).apply(lambda z: np.average(z.mean_rel_tpar, weights=z.n), include_groups=False).unstack()
        for band in g.columns:
            gap = {a: abs(g.loc[a, band] - g.loc["NBA", band]) * 100 for a in arms if a in g.index}
            out("C5", f"3PA share yearly change {band} (pp): NBA {100 * g.loc['NBA', band]:.2f}; " +
                fmt({a: 100 * g.loc[a, band] for a in ["OLD"] + arms if a in g.index}, 2), "|gap| " + fmt(gap, 2),
                "gap <= PD9U gap", verdicts(gap, lambda v, p=gap["PD9U"]: v <= p + .05, cand))
    ph = nc[nc.check == "phys_drop7"].groupby("arm").value.max().to_dict()
    out("C6", "physical rating single-year drop >= 7 (worst of spd/jmp/endu/stre)", fmt({a: ph[a] for a in ["OLD"] + arms if a in ph}, 4),
        "<= PD9U", verdicts(ph, lambda v, p=ph["PD9U"]: v <= p + .001, cand))
    c7(arms)
    # ---------------- D. game paths
    if len(bx):
        b = bx[bx.mp82_min == 750]
        for metric in ["bpm", "plays36", "tpar", "ft_pct", "ast36", "blk36", "mpg"]:
            x = b[b.metric == metric].pivot_table(index="age_band", columns="arm", values="mean_change")
            sdc = b[b.metric == metric].pivot_table(index="age_band", columns="arm", values="sd_change")
            nn = b[b.metric == metric].pivot_table(index="age_band", columns="arm", values="paired_n")
            se = (sdc / np.sqrt(nn)).mean(axis=1)
            rms = {a: float(np.sqrt(np.nanmean(((x[a] - x["NBA"]) / se) ** 2))) for a in ["OLD"] + arms if a in x}
            out("D1", f"{metric}: RMS over age bands of (arm - NBA) mean yearly change, in SE units", fmt(rms, 2),
                "<= PD9U + 1", verdicts(rms, lambda v, p=rms["PD9U"]: v <= p + 1, cand))
    # ---------------- E. GM
    pc = replay("potential_check.csv", arms)
    if len(pc):
        x = pc[(pc.band == "(18, 22]") & pc.through_29].set_index("arm").exceeded
        out("E1", "first POT at 19-22 exceeded by 29 (survivors)", fmt({a: x[a] for a in ["OLD"] + arms if a in x}),
            "within 0.05 of 0.27", verdicts({a: x[a] for a in arms if a in x}, lambda v: abs(v - .27) <= .05, arms))
    cr = nc[nc.check == "corr_22_27"].pivot_table(index="group", columns="arm", values="value")
    out("E2", "corr(rating at 22, rating at 27) " + "; ".join(f"{g}: " + fmt({a: cr.loc[g, a] for a in ["OLD"] + arms if a in cr}, 2) for g in cr.index),
        "", "report", "REPORT")
    # ---------------- F. ecology (report)
    rg = nc[nc.check == "regulars_per_league_season"].pivot_table(index="group", columns="arm", values="value")
    out("F", "regulars (1000+ min) per league-season by age: " + "; ".join(f"{g}: " + fmt({a: rg.loc[g, a] for a in ["OLD"] + arms if a in rg}, 1) for g in rg.index),
        "", "report", "REPORT")
    lc = replay("league_context.csv", arms)
    if len(lc):
        lc = lc[lc.season >= lc.groupby("league").season.transform("min") + 5]
        m = lc.groupby("arm")[["min_share_age22", "min_share_age35"]].mean()
        out("F", "minutes share <=22 / 35+ (seasons 6-10): " + "; ".join(f"{a} {m.loc[a, 'min_share_age22']:.3f}/{m.loc[a, 'min_share_age35']:.3f}" for a in m.index),
            "", "report", "REPORT")
    text = ["# Acceptance check" + SUF + "\n", "| item | measure | value | line | verdict |", "|---|---|---|---|---|"]
    text += [f"| {i} | {w} | {v} | {l} | {r} |" for i, w, v, l, r in lines]
    (G7 / f"acceptance{SUF}.md").write_text("\n".join(text) + "\n")
    print("\n".join(text))


def growth_autocorr(arms):
    """Lag-1 / lag-2 correlation of the same player's consecutive direct growth steps, age-specific mean removed."""
    cols = ["arm", "league", "pid", "season", "age", "source", "draft_year", "gp"] + [f"d_{k}" for k in KEYS]
    d = pd.read_parquet(PANEL, columns=cols)
    d = d[d.arm.isin(arms)].copy()
    # R8 adaptation step: a fixed mean after the n-th completed NBA season with games (n = 1, 2), the same rule as
    # experienceStep in develop.pd.ts. It is a deterministic mean, not a random draw, so it is removed with the age mean.
    played = d[d.gp > 0][["arm", "league", "pid", "season"]]
    rows = d[["arm", "league", "pid", "season", "draft_year"]].merge(played.rename(columns={"season": "ps"}),
                                                                         on=["arm", "league", "pid"])
    rows = rows[(rows.ps > rows.draft_year) & (rows.ps <= rows.season - 1)]
    cnt = rows.groupby(["arm", "league", "pid", "season"]).ps.agg(["size", "max"]).reset_index()
    d = d.merge(cnt, on=["arm", "league", "pid", "season"], how="left")
    ok = (d["max"] == d.season - 1) & (d.season - 1 - d.draft_year <= 4) & (d["size"] <= 2)
    d["n_exp"] = np.where(ok, d["size"], 0)
    d = d[d.source.eq("direct")].copy()
    for k in KEYS:
        d[k] = d[f"d_{k}"] - d.groupby(["arm", "age", "n_exp"])[f"d_{k}"].transform("mean")
    base = d[["arm", "league", "pid", "season", "age"] + KEYS]
    res = {}
    for lag in (1, 2):
        nxt = base.drop(columns="age").assign(season=lambda z: z.season - lag)
        y = base.merge(nxt, on=["arm", "league", "pid", "season"], suffixes=("", "_n"))
        y["band"] = pd.cut(y.age, [0, 23, 27, 31, 50])
        for (arm, band), g in y.groupby(["arm", "band"], observed=True):
            if len(g) < 300:
                continue
            for k in KEYS:
                r = abs(np.corrcoef(g[k], g[f"{k}_n"])[0, 1])
                res[arm] = max(res.get(arm, 0.0), float(r))
    return res


def b5(arms):
    """Same real draftees, real careers vs sim careers (round 6 study 351 definitions, native panel)."""
    real = pd.read_parquet(ROOT / "data/nba_player_seasons.parquet")
    real = real[real.season >= 2008].copy()
    real["gscale"] = (real.team_games / 82).clip(.5, 1).fillna(1)
    real["rdpick"] = np.where((real.draftPick > 0) & (real.draftRound > 0), (real.draftRound - 1) * 30 + real.draftPick, np.nan)
    pick = real.dropna(subset=["rdpick"]).groupby("slug").rdpick.first()
    sim = pd.read_parquet(PANEL, columns=["arm", "start", "seed", "slug", "real", "draft_year", "born", "season", "min", "bpm", "gp"])
    sim = sim[sim.arm.isin(["OLD"] + arms) & sim.real.fillna(False).astype(bool)].copy()
    sim["gscale"] = 1.0

    def z(d, keys):
        d = d[d.gp > 0].copy()
        d["reg"] = d["min"] >= 1000 * d.gscale
        big = d["min"] >= 1500 * d.gscale
        q = d[big].groupby(keys).bpm.quantile(.95)
        idx = pd.MultiIndex.from_frame(d[keys]) if len(keys) > 1 else pd.Index(d[keys[0]])
        d["elite"] = big & (d.bpm >= q.reindex(idx).to_numpy())
        return d
    real = z(real, ["season"])
    sim = z(sim, ["arm", "start", "seed", "season"])
    rows = []
    for (arm, start, seed), g in sim.groupby(["arm", "start", "seed"]):
        coh = g[g.draft_year.between(start - 1, start + 3)]
        for slug, p in coh.groupby("slug"):
            D = int(p.draft_year.iloc[0])
            rook = D + 1
            if rook + 6 > min(start + 10, 2025) or slug not in pick.index:
                continue
            ks = range(rook, rook + 7)
            pr = real[(real.slug == slug) & real.season.isin(ks)]
            ps = p[p.season.isin(ks)]
            pb = pick[slug]
            band = "1-5" if pb <= 5 else "6-14" if pb <= 14 else "15-30" if pb <= 30 else "31-60"
            for world, x in (("NBA", pr), (arm, ps)):
                rows.append({"world": world, "cell": f"{arm}/{start}/{seed}", "band": band, "elite": bool(x.elite.any()),
                             "fail": not bool(x[x.season >= rook + 3].reg.any())})
    T = pd.DataFrame(rows)
    T = T[~((T.world == "NBA") & T.cell.duplicated(keep=False) & ~T.cell.str.startswith("PD9U/"))]
    T = T[(T.world != "NBA") | T.cell.str.startswith("PD9U/")]  # real careers once (PD9U cells' cohort)
    el = T.pivot_table(index="band", columns="world", values="elite", aggfunc="mean")
    fl = T[T.band.isin(["1-5", "6-14"])].pivot_table(index="band", columns="world", values="fail", aggfunc="mean")
    for name, t in (("ever elite (top 5% BPM, 1500+ min) by real pick band", el), ("top-14 failure (no 1000-min season at k >= 3)", fl)):
        dist = {a: float(np.sqrt(((t[a] - t["NBA"]) ** 2).mean())) for a in ["OLD"] + arms if a in t}
        out("B5", name + ": " + "; ".join(f"{b}: NBA {t.loc[b, 'NBA']:.3f} " + fmt({a: t.loc[b, a] for a in arms if a in t}) for b in t.index),
            "RMS gap " + fmt(dist), "<= PD9U gap", verdicts(dist, lambda v, p=dist["PD9U"]: v <= p + .01, [a for a in arms if a != "PD9U"]))
    R = b5_reference()
    for name, col, bands in (("ever elite", "elite", ["1-5", "6-14", "15-30", "31-60"]), ("top-14 failure", "fail", ["1-5", "6-14"])):
        zs, desc = {}, []
        for a in ["OLD"] + arms:
            x = T[(T.world == a) & T.band.isin(bands)]
            if x.empty:
                continue
            g = x.groupby("band")[col].agg(["mean", "size"])
            z = [(g.loc[bd, "mean"] - R.loc[bd, col]) / np.sqrt(R.loc[bd, col] * (1 - R.loc[bd, col]) * (1 / R.loc[bd, "n"] + 1 / g.loc[bd, "size"])) for bd in bands if bd in g.index]
            zs[a] = float(np.max(np.abs(z)))
            desc.append(f"{a} " + ",".join(f"{g.loc[bd, 'mean']:.3f}" for bd in bands if bd in g.index))
        if col == "elite":
            late = {}
            for a in ["OLD"] + arms:
                x = T[(T.world == a) & T.band.isin(["15-30", "31-60"])]
                if len(x):
                    pr = (R.loc["15-30", "elite"] * R.loc["15-30", "n"] + R.loc["31-60", "elite"] * R.loc["31-60", "n"]) / (R.loc["15-30", "n"] + R.loc["31-60", "n"])
                    nr = R.loc["15-30", "n"] + R.loc["31-60", "n"]
                    late[a] = (x.elite.mean() - pr) / np.sqrt(pr * (1 - pr) * (1 / nr + 1 / len(x)))
            out("B5'", f"late picks (15-60) ever elite, powered NBA reference {pr:.3f} (draftees 1988-2018, n {nr:.0f}): " + fmt({a: T[(T.world == a) & T.band.isin(['15-30', '31-60'])].elite.mean() for a in late}),
                "z " + fmt(late, 2), "|z| <= 2", verdicts(late, lambda v: abs(v) <= 2, arms))
        out("B5'", f"{name} by pick band {bands}, powered NBA reference " + ",".join(f"{R.loc[bd, col]:.3f}" for bd in bands) + "; " + "; ".join(desc),
            "max |z| " + fmt(zs, 2), "max |z| <= 2", verdicts(zs, lambda v: v <= 2, arms))


def b3_reference():
    """The audit's rank-mobility estimator on real windows shaped like a sim cell (young at 21-22 in seasons S..S+3, peak 26-28 within S..S+10)."""
    r = pd.read_parquet(ROOT / "data/nba_player_seasons.parquet", columns=["slug", "season", "age", "min", "bpm", "team_games"])
    r = r.groupby(["slug", "season"], as_index=False).agg(age=("age", "first"), min=("min", "sum"), bpm=("bpm", "mean"), team_games=("team_games", "max"))
    r["mp82"] = r["min"] * 82 / r.groupby("season").team_games.transform("max")
    d = r[(r.mp82 >= 1000) & r.bpm.notna()].copy()
    g = d.groupby("season").bpm
    d["z"] = (d.bpm - g.transform("mean")) / g.transform("std")
    rows = []
    for S in range(1994, 2015, 4):
        x = d[d.season.between(S, S + 10)]
        young = x[x.age.between(21, 22) & (x.season <= S + 3)]
        peak = x[x.age.between(26, 28)].groupby("slug").z.max()
        c = young.groupby("slug").z.mean().to_frame("initial").join(peak.rename("peak")).dropna()
        rk = c.initial.rank(pct=True)
        up = c.peak.rank(pct=True) > .9
        rows.append({"r_given_survival": c.initial.corr(c.peak), "young_top_decile_kept": up[rk > .9].mean(), "peak_top_from_below_80pct": (rk[up] <= .8).mean()})
    T = pd.DataFrame(rows)
    return {c: (T[c].mean(), T[c].std() / np.sqrt(len(T))) for c in T.columns}


def b5_reference():
    """Real draftees 1988-2018, same definitions as b5 (first 7 seasons; failure = no 1000-min season from k = 3)."""
    real = pd.read_parquet(ROOT / "data/nba_player_seasons.parquet")
    real = real[real.season >= 1985].copy()
    real["gscale"] = (real.team_games / 82).clip(.5, 1).fillna(1)
    real["rdpick"] = np.where((real.draftPick > 0) & (real.draftRound > 0), (real.draftRound - 1) * 30 + real.draftPick, np.nan)
    dy = real.dropna(subset=["rdpick"]).groupby("slug").agg(pick=("rdpick", "first"), dyear=("draftYear", "first"))
    big = real["min"] >= 1500 * real.gscale
    q = real[big].groupby("season").bpm.quantile(.95)
    real["elite"] = big & (real.bpm >= real.season.map(q))
    real["reg"] = real["min"] >= 1000 * real.gscale
    rows = []
    for slug, p in real[real.slug.isin(dy.index)].groupby("slug"):
        D, pb = dy.loc[slug, "dyear"], dy.loc[slug, "pick"]
        if not (1988 <= D <= 2018):
            continue
        ks = p[p.season.between(D + 1, D + 7)]
        band = "1-5" if pb <= 5 else "6-14" if pb <= 14 else "15-30" if pb <= 30 else "31-60"
        rows.append({"band": band, "elite": bool(ks.elite.any()), "fail": not bool(ks[ks.season >= D + 4].reg.any())})
    return pd.DataFrame(rows).groupby("band").agg(n=("elite", "size"), elite=("elite", "mean"), fail=("fail", "mean"))


def b3_direct(arms):
    """Same-player rank persistence over five seasons: corr of season-standardized BPM at age a and a+5 (1000+ min both)."""
    sim = pd.read_parquet(PANEL, columns=["arm", "start", "seed", "pid", "season", "age", "min", "bpm"])
    sim = sim[sim.arm.isin(arms)].copy()
    sim["lg"] = sim.arm + sim.start.astype(str) + sim.seed.astype(str)
    sim["key"] = sim.lg + "_" + sim.pid.astype(str)
    sim["mp82"] = sim["min"]
    r = pd.read_parquet(ROOT / "data/nba_player_seasons.parquet", columns=["slug", "season", "age", "min", "bpm", "team_games"])
    r = r[r.season >= 1985].groupby(["slug", "season"], as_index=False).agg(age=("age", "first"), min=("min", "sum"), bpm=("bpm", "mean"), team_games=("team_games", "max"))
    r["mp82"] = r["min"] * 82 / r.groupby("season").team_games.transform("max")
    r["key"], r["arm"], r["lg"] = r.slug, "NBA", "NBA"
    rng = np.random.default_rng(1)
    for a0 in (21, 22, 23, 25):
        est, se = {}, {}
        for d0 in (r, sim):
            d = d0[(d0.mp82 >= 1000) & d0.bpm.notna()].copy()
            g = d.groupby(["lg", "season"]).bpm
            d["z"] = (d.bpm - g.transform("mean")) / g.transform("std")
            x = d[d.age == a0][["key", "arm", "lg", "z"]].merge(d[d.age == a0 + 5][["key", "z"]], on="key", suffixes=("0", "1"))
            for arm, y in x.groupby("arm"):
                grp = y.lg if arm != "NBA" else y.key
                idx = y.groupby(grp).indices
                keys = list(idx)
                bs = [np.corrcoef(*y.iloc[np.concatenate([idx[keys[i]] for i in rng.integers(0, len(keys), len(keys))])][["z0", "z1"]].values.T)[0, 1] for _ in range(200)]
                est[arm], se[arm] = y.z0.corr(y.z1), float(np.std(bs))
        z = {a: (est[a] - est["NBA"]) / np.hypot(se[a], se["NBA"]) for a in arms if a in est}
        out("B3''", f"same-player rank persistence corr(z-BPM at {a0}, at {a0 + 5}): NBA {est['NBA']:.3f} (se {se['NBA']:.3f}); " + fmt({a: est[a] for a in arms if a in est}),
            "z " + fmt(z, 2), "|z| <= 2", verdicts(z, lambda v: abs(v) <= 2, arms))


def b6(arms):
    """Long-run individual divergence: variance of the k-season change of season-standardized BPM (1000+ min both), ratio to NBA 1985-2025."""
    sim = pd.read_parquet(PANEL, columns=["arm", "start", "seed", "pid", "season", "age", "min", "bpm"])
    sim = sim[sim.arm.isin(["OLD"] + arms)].copy()
    sim["key"] = sim.arm + sim.start.astype(str) + sim.seed.astype(str) + "_" + sim.pid.astype(str)
    sim["lg"] = sim.arm + sim.start.astype(str) + sim.seed.astype(str)
    sim["mp82"] = sim["min"]
    r = pd.read_parquet(ROOT / "data/nba_player_seasons.parquet", columns=["slug", "season", "age", "min", "bpm", "team_games"])
    r = r[r.season >= 1985].groupby(["slug", "season"], as_index=False).agg(age=("age", "first"), min=("min", "sum"), bpm=("bpm", "mean"), team_games=("team_games", "max"))
    r["mp82"] = r["min"] * 82 / r.groupby("season").team_games.transform("max")
    r["key"], r["arm"], r["lg"] = r.slug, "NBA", "NBA"
    res = {}
    for d in (r, sim):
        d = d[(d.mp82 >= 1000) & d.bpm.notna()].copy()
        g = d.groupby(["lg", "season"]).bpm
        d["z"] = (d.bpm - g.transform("mean")) / g.transform("std")
        z = d.set_index(["key", "season"]).z
        for k in (1, 4):
            n = d[["key", "season", "age", "arm", "z"]].copy()
            n["dz"] = z.reindex(list(zip(n.key, n.season + k))).values - n.z
            n = n.dropna()
            for (arm, band), x in n.groupby(["arm", pd.cut(n.age, [18, 23, 27, 31], labels=["<=23", "24-27", "28-31"])], observed=True):
                res[(arm, str(band), k)] = x.dz.var()
    for band in ["<=23", "24-27", "28-31"]:
        for k in (1, 4):
            v = {a: res.get((a, band, k), np.nan) / res[("NBA", band, k)] for a in ["OLD"] + arms}
            out("B6", f"variance of the {k}-season change of standardized BPM, age {band}, ratio to NBA ({res[('NBA', band, k)]:.3f})", fmt(v, 2),
                "0.85-1.15" if k == 4 else "report", verdicts(v, lambda x: .85 <= x <= 1.15, arms) if k == 4 else "REPORT")


def c7(arms):
    """Same veteran (33-38 at the opening) under two seeds of the same arm: technical divergence after five seasons."""
    d = pd.read_parquet(PANEL, columns=["arm", "start", "seed", "slug", "real", "season", "age"] + [f"r_{k}" for k in TECH])
    d = d[d.arm.isin(["OLD"] + arms) & d.real.fillna(False).astype(bool)]
    v = d[(d.season == d.start + 5)]
    o = d[(d.season == d.start) & d.age.between(33, 38)][["arm", "start", "seed", "slug"]]
    v = v.merge(o, on=["arm", "start", "seed", "slug"])
    res = {}
    for arm, g in v.groupby("arm"):
        w = g.pivot_table(index=["start", "slug"], columns="seed", values=[f"r_{k}" for k in TECH])
        diffs = []
        for start in w.index.get_level_values(0).unique():
            x = w.loc[start].dropna(axis=1, how="all")
            seeds = sorted({c[1] for c in x.columns})
            if len(seeds) < 2:
                continue
            a, b = seeds[:2]
            dd = np.abs(np.stack([x[(f"r_{k}", a)] - x[(f"r_{k}", b)] for k in TECH])).mean(axis=0)
            diffs.extend(dd[np.isfinite(dd)])
        res[arm] = float(np.mean(diffs)) if diffs else np.nan
    out("C7", "veterans 33-38 at the opening, same arm, two seeds: mean |technical rating difference| after 5 seasons",
        fmt(res, 2), "report (not larger than PD9U)", "REPORT")


if __name__ == "__main__":
    main(sys.argv[1:])
