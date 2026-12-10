import pandas as pd, numpy as np, sys
pd.set_option("display.width", 250)
tag = sys.argv[1] if len(sys.argv) > 1 else "existing"
yr = int(sys.argv[2]) if len(sys.argv) > 2 else 4
P = pd.read_pickle(f"data/pool_{tag}.pkl")
N = pd.read_parquet("px9r-audit/analysis/player-aging-calibration/data/nba_player_seasons.parquet")
P["lg"] = P.arm + "_" + P.start.astype(str) + "_" + P.seed.astype(str) + "_" + P.kind
P["overall"] = np.where(P.draftRound >= 1, (P.draftRound - 1) * 30 + P.draftPick, 99)
bands = [0, 3, 10, 20, 30, 60, 999]
labels = ["1-3", "4-10", "11-20", "21-30", "2nd", "undrafted"]
def outcome(df, last):
    # draftees with year D; season D+yr exists in data
    d = df[(df.draftYear + yr <= last)]
    first = d[d.season == d.draftYear + yr]
    return first
rows = []
# NBA: one row per drafted player per draft year 1995-2020; missing season = out of league
N2 = N[(N.draftYear >= 1995) & (N.draftYear <= 2025 - yr)].copy()
N2["overall"] = np.where(N2.draftRound >= 1, (N2.draftRound - 1) * 30 + N2.draftPick, 99)
pl = N2.groupby("slug").agg(draftYear=("draftYear", "first"), overall=("overall", "first")).reset_index()
fut = N2[N2.season == N2.draftYear + yr][["slug", "mpg", "gp", "bpm"]]
m = pl.merge(fut, on="slug", how="left")
m["band"] = pd.cut(m.overall, bands, labels=labels)
def summ(m, name):
    g = m.groupby("band", observed=True)
    return pd.DataFrame({"n": g.size(), "inLeague": g.gp.apply(lambda x: (x >= 1).mean()),
                         "starter25": g.apply(lambda x: ((x.mpg >= 25) & (x.gp >= 40)).mean()),
                         "bpm>=2": g.apply(lambda x: ((x.bpm >= 2) & (x.mpg >= 20) & (x.gp >= 40)).mean()),
                         "bpm>=5": g.apply(lambda x: ((x.bpm >= 5) & (x.mpg >= 20) & (x.gp >= 40)).mean())}).assign(src=name)
out = [summ(m, "NBA")]
for arm in ["OLD", "PX8k", "PX9r"]:
    d = P[(P.arm == arm) & (P.draftYear >= P.start) & (P.draftYear + yr <= P.start + P.years - 1)]
    pl = d.groupby(["lg", "pid"]).agg(draftYear=("draftYear", "first"), overall=("overall", "first"), real=("real", "first")).reset_index()
    f = d[d.season == d.draftYear + yr][["lg", "pid", "mpg", "gp", "bpm", "ovr"]]
    mm = pl.merge(f, on=["lg", "pid"], how="left")
    mm["band"] = pd.cut(mm.overall, bands, labels=labels)
    out.append(summ(mm, arm))
    out.append(summ(mm[mm.real], arm + "_realDraftee"))
r = pd.concat(out).reset_index().set_index(["band", "src"]).sort_index()
print(f"Outcome in season draftYear+{yr}")
print(r.round(2).to_string())
