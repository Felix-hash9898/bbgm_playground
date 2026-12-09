"""Ridge solve: per-year mean shifts of the visible skill ratings (ft and tp excluded) that bring R8L's
league-relative yearly box-score changes to NBA's, using the native growth-draw Jacobian.
Prior sd 0.8 rating points per year per rating. Reports the implied raw-ovr change and predicted z."""
import sys, json
import numpy as np, pandas as pd
J = pd.read_csv(sys.argv[1], index_col=0); t = pd.read_csv(sys.argv[2])
W = dict(diq=.159, oiq=.133, pss=.062, drb=.059, dnk=.0286, ins=.0126, fg=.01, reb=.01)
V = list(W); PRIOR = .8; out = {}
for band in ["19-22", "23-25", "26-28"]:
    q = t[t.band == band].set_index("ch"); ch = list(q.index)
    g = (q.nba - q.sim).values; se = q.se.values; A = J.loc[V, ch].T.values
    d = np.linalg.lstsq(np.vstack([A / se[:, None], np.eye(len(V)) / PRIOR]), np.concatenate([g / se, np.zeros(len(V))]), rcond=None)[0]
    out[band] = dict(zip(V, np.round(d, 2).tolist()))
    print(band, out[band], f"raw ovr {sum(W[k] * x for k, x in zip(V, d)):+.3f}/yr")
    print("   z before", dict(zip(ch, np.round(-g / se, 1))))
    print("   z after ", dict(zip(ch, np.round((A @ d - g) / se, 1))))
json.dump(out, open("comp_shift.json", "w"))
