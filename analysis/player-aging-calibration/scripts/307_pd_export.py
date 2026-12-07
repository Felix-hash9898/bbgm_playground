"""Export a PD candidate (pd_model.PD1) to the JSON read by cloud/pd/developSeason.pd.basketball.ts, with the age-21
self-test moments computed by a Python port of that TS formula (ratings 50, default coaching, 200k draws).
usage: 307_pd_export.py PD1        -> cloud/pd/PD1.json
       307_pd_export.py OLD        -> cloud/pd/OLD.json (name only: the OLD arm runs the untouched base file)
"""
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pd_model as M  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "cloud/pd")


def spec_of(model, name):
    L = model.L
    return {"name": name, "keys": M.KEYS, "knots": M.AGEK,
            "mean": {k: [float(x) for x in model.mean[k]] for k in M.KEYS},
            "sd": {k: [float(x) for x in model.sd[k]] for k in M.KEYS},
            "L": [[round(float(L[i, j]), 6) for j in range(i + 1)] for i in range(14)],
            "kappa": [float(model.kappa * x) for x in M.KAPPA_MASK], "ref": [float(x) for x in M.REF],
            **({"lam": [float(x) for x in model.lam]} if getattr(model, "lam", None) is not None else {})}


def port_selftest(spec, n=200_000, seed=21, age=21):
    rng = np.random.default_rng(seed)
    L = np.array([r + [0.0] * (14 - len(r)) for r in spec["L"]])
    m = np.array([np.interp(age, spec["knots"], spec["mean"][k]) for k in spec["keys"]])
    s = np.array([np.interp(age, spec["knots"], spec["sd"][k]) for k in spec["keys"]])
    z = np.clip(rng.standard_normal((n, 14)), -3, 3)
    e = z @ L.T
    if "lam" in spec:
        lam = float(np.interp(age, spec["knots"], spec["lam"]))
        e = np.sqrt(1 - lam ** 2) * e + lam * np.clip(rng.standard_normal((n, 1)), -3, 3)
    x = 50 + m + s * e - np.array(spec["kappa"]) * (50 - np.array(spec["ref"]))
    d = np.clip(np.floor(x + rng.uniform(0, 1, (n, 14))), 0, 100) - 50
    C = np.corrcoef(d.T)
    iu = np.triu_indices(14, 1)
    return {"age": age, "mean": [round(float(v), 3) for v in d.mean(0)], "sd": [round(float(v), 3) for v in d.std(0)],
            "corrMean": round(float(C[iu].mean()), 4)}


def main(name):
    os.makedirs(OUT, exist_ok=True)
    if name == "OLD":
        spec = {"name": "OLD"}
    else:
        model = {"PD1": M.PD1, "PD1b": M.PD1b, "PD1k0": lambda: M.PD1(kappa=0.0, name="PD1k0"), "PD2": M.PD2, "PD3": M.PD3, "PD3m": M.PD3m, "PD4": M.PD4, "PD5": M.PD5, "PD6": M.PD6, "PD7": M.PD7, "PD7x": M.PD7x, "PD8": M.PD8, "PD9": M.PD9, "PD9A": M.PD9A, "PD9C": M.PD9C, "PD9R": M.PD9R, "PD9U": M.PD9U}[name]()
        spec = spec_of(model, name)
        spec["selftest"] = port_selftest(spec)
        # cross-check the port against the Python model's own step (same parameters, independent code path)
        rng = np.random.default_rng(5)
        R1, _ = model.step(np.full((200_000, 14), 50.0), np.full(200_000, 50.0), np.full(200_000, 21.0), rng)
        dm = np.abs((R1 - 50).mean(0) - np.array(spec["selftest"]["mean"])).max()
        ds = np.abs((R1 - 50).std(0) / np.array(spec["selftest"]["sd"]) - 1).max()
        print(name, "port vs model: max |mean diff|", round(float(dm), 3), "max sd rel diff", round(float(ds), 4))
    path = os.path.join(OUT, f"{name}.json")
    json.dump(spec, open(path, "w"), separators=(",", ":"))
    print("wrote", path, os.path.getsize(path), "bytes")


if __name__ == "__main__":
    for nm in sys.argv[1:] or ["PD1", "OLD"]:
        main(nm)
