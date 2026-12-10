import pandas as pd, numpy as np, sys
for tag in sys.argv[1:]:
    P = pd.read_pickle(f"data/pool_{tag}.pkl")
    P = P[(P.gp >= 40) & (P.mpg >= 25) & (P.season >= P.start + 3)]
    for arm in ["OLD", "PX8k", "PX9r"]:
        d = P[P.arm == arm]
        if len(d) == 0: continue
        hi = d[d.ovr >= 68]
        # residual sd of bpm given ovr (linear fit)
        b = np.polyfit(d.ovr, d.bpm, 1); res = d.bpm - np.polyval(b, d.ovr)
        print(f"{tag} {arm}: ovr>=68 seasons {len(hi)}, share BPM<3 {(hi.bpm<3).mean():.3f}, share BPM<1 {(hi.bpm<1).mean():.3f} | BPM~ovr slope {b[0]:.2f} resid sd {res.std():.2f}")
