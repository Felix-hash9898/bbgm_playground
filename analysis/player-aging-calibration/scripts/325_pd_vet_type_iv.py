"""PD study 26: do the same veteran rating changes hit player types differently in GameSim and in minutes?
Study 11 interventions (run 47568595961, veterans 30-36, 8 paired seeds), per player effect = scenario - V0.
Types from opening ratings (top tercile within the group): athletic (spd+jmp), playmaker (pss+drb+oiq), big (hgt+reb),
shooter (tp+ft).  Effects on minutes, BPM, points/36, rostered next season.
Output: results/pd_restart/vet_type_iv.csv
"""
import glob, gzip, json, os
import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(ROOT, "results/pd_restart/iv_47568595961")


def per_player(sc):
    group = {int(k) for k in json.load(open(os.path.join(ROOT, f"cloud/pd/iv/IV_{sc}.json")))["deltas"]}
    out = []
    for f in sorted(glob.glob(f"{D}/IV_{sc}/s*/full__*.json.gz")):
        d = json.load(gzip.open(f))
        nxt = {m[0]: m[1] for m in d["snapshots"][0]["market"]}
        for p in d["players"]:
            if p["pid"] not in group:
                continue
            st = [s for s in p["stats"] if s["season"] == 2021]
            mn = sum(s["min"] for s in st)
            r0 = [r for r in p["ratings"] if r["season"] == 2021][0]
            out.append({"seed": d["seed"], "pid": p["pid"], "min": mn,
                        "bpm": sum((s["obpm"] + s["dbpm"]) * s["min"] for s in st) / mn if mn else np.nan,
                        "pts36": sum(s["pts"] for s in st) / mn * 36 if mn else np.nan,
                        "rostered": (nxt.get(p["pid"], -9) >= 0), **{k: r0[k] for k in ["spd", "jmp", "pss", "drb", "oiq", "hgt", "reb", "tp", "ft"]}})
    return pd.DataFrame(out)


def main():
    base = per_player("V0").set_index(["seed", "pid"])
    rat = base.groupby("pid")[["spd", "jmp", "pss", "drb", "oiq", "hgt", "reb", "tp", "ft"]].first()
    types = {"athletic": rat.spd + rat.jmp, "playmaker": rat.pss + rat.drb + rat.oiq, "big": rat.hgt + rat.reb, "shooter": rat.tp + rat.ft}
    rows = []
    for sc in ["V1", "V2", "V3", "V4", "V5"]:
        x = per_player(sc).set_index(["seed", "pid"])
        e = (x[["min", "bpm", "pts36"]] - base[["min", "bpm", "pts36"]]).join(
            (x.rostered.astype(float) - base.rostered.astype(float)).rename("rostered"))
        e = e.groupby("pid").mean()
        for t, v in types.items():
            top = v >= v.quantile(2 / 3)
            for m in ["min", "bpm", "pts36", "rostered"]:
                rows.append({"scenario": sc, "type": t, "metric": m, "top": e.loc[top[top].index, m].mean(),
                             "rest": e.loc[top[~top].index, m].mean()})
    R = pd.DataFrame(rows)
    R["contrast"] = R.top - R.rest
    R.to_csv(os.path.join(ROOT, "results/pd_restart/vet_type_iv.csv"), index=False)
    pd.set_option("display.width", 200)
    print("effect of the same rating change on the type's top tercile minus the rest (veterans 30-36, 8 seeds)")
    print(R.pivot_table(index=["metric", "type"], columns="scenario", values="contrast").round(3).to_string())


if __name__ == "__main__":
    main()
