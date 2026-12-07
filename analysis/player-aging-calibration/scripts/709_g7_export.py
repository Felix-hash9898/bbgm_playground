"""Export the G7 candidates to cloud/pd/<name>.json for cloud/pd/developSeason.pd.basketball.ts (yearly knots),
with the age-21 self-test moments from the Python port of the TS formula (script 307) and a cross-check against the
offline model's own step.  usage: 709_g7_export.py G7A G7B
"""
import json
import os
import sys
import importlib.util

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import pd_g7 as G  # noqa: E402

spec307 = importlib.util.spec_from_file_location("s307", os.path.join(ROOT, "scripts/307_pd_export.py"))
s307 = importlib.util.module_from_spec(spec307)
spec307.loader.exec_module(s307)


def main(name):
    model = G.CANDIDATES[name]()
    spec = G.spec_of(model)
    spec["selftest"] = s307.port_selftest(spec)
    rng = np.random.default_rng(5)
    R1, _ = model.step(np.full((200_000, 14), 50.0), np.full(200_000, 50.0), np.full(200_000, 21.0), rng)
    dm = np.abs((R1 - 50).mean(0) - np.array(spec["selftest"]["mean"])).max()
    ds = np.abs((R1 - 50).std(0) / np.array(spec["selftest"]["sd"]) - 1).max()
    print(name, "port vs model: max |mean diff|", round(float(dm), 3), "max sd rel diff", round(float(ds), 4))
    path = os.path.join(ROOT, "cloud/pd", f"{name}.json")
    json.dump(spec, open(path, "w"), separators=(",", ":"))
    print("wrote", path, os.path.getsize(path), "bytes")


if __name__ == "__main__":
    for nm in sys.argv[1:]:
        main(nm)
