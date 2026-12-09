"""Monte Carlo of one PD growth year from a spec: share of draws with any technical |d| >= 8, by age."""
import json, sys
import numpy as np
TECH = ["ins", "dnk", "ft", "fg", "tp", "oiq", "diq", "drb", "pss", "reb"]
def load(path):
    s = json.load(open(path)); n = len(s["keys"]); L = np.zeros((n, n))
    for i, row in enumerate(s["L"]): L[i, :len(row)] = row
    return s, L
def any8(s, L, age, N=200000, rng=np.random.default_rng(0)):
    kn = s["knots"]; keys = s["keys"]
    m = np.array([np.interp(age, kn, s["mean"][k]) for k in keys]); sd = np.array([np.interp(age, kn, s["sd"][k]) for k in keys])
    lam = np.interp(age, kn, s["lam"]) if s.get("lam") else 0
    z = np.clip(rng.standard_normal((N, len(keys))), -3, 3) @ L.T
    f = np.clip(rng.standard_normal((N, 1)), -3, 3)
    e = np.sqrt(1 - lam**2) * z + lam * f
    d = m + sd * e
    d = np.floor(d + rng.random(d.shape))
    idx = [keys.index(k) for k in TECH]
    return (np.abs(d[:, idx]) >= 8).any(axis=1).mean()
if __name__ == "__main__":
    for p in sys.argv[1:]:
        s, L = load(p)
        v = {a: any8(s, L, a) for a in range(20, 39)}
        r = {a: v[a] / v[a + 1] for a in range(20, 38)}
        print(p.split("/")[-1], "any8:", " ".join(f"{a}:{v[a]:.3f}" for a in range(22, 33)))
        print("   adjacent ratio a/a+1:", " ".join(f"{a}:{r[a]:.2f}" for a in range(20, 38)), "| max", round(max(r.values()), 2))
