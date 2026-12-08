"""Read fixed starting snapshots from the verified V5 archives."""
from pathlib import Path
import json

import pandas as pd

HERE = Path(__file__).resolve().parent
RESULTS = HERE.parent / "results"
SKILLS = "hgt stre spd jmp endu ins dnk ft fg tp oiq diq drb pss reb".split()
PROFILES = [
    ("v5", "youngtr01", "predraft", "high-use rookie guard"),
    ("v5", "brunsja01", "predraft", "lower-rated rookie ball handler"),
    ("v5-validation", "vanvlfr01", "predraft", "undrafted rookie guard"),
    ("v5", "brownbr01", "predraft", "lower-rated rookie wing"),
    ("v5", "bridgmi01", "predraft", "advanced rookie wing"),
    ("v5", "cartewe01", "predraft", "young interior rookie"),
    ("v5-validation", "okafoja01", "opening_receipt", "young post scorer"),
    ("v5-validation", "thompkl01", "opening_receipt", "prime perimeter shooter"),
    ("v5", "lopezbr01", "opening_receipt", "veteran interior player with touch"),
    ("v5", "jordade01", "opening_receipt", "veteran dependent on movement at the rim"),
    ("v5-validation", "jamesle01", "opening_receipt", "elite veteran primary option"),
    ("v5-validation", "korveky01", "opening_receipt", "late-career shooting specialist"),
]

fields = ["arm", "source", "slug", "name", "start", "seed", "pid", "season", "age", "draft_year", "pos", "ovr"]
panels = {stage: pd.read_parquet(RESULTS / stage / "native_ratings_and_stats.parquet",
                                  columns=[*fields, *["r_" + key for key in SKILLS]])
          for stage in ("v5", "v5-validation")}
profiles = []
for stage, slug, source, role in PROFILES:
    table = panels[stage]
    selected = table[table.arm.eq("CODEX_V5") & table.slug.eq(slug) & table.source.eq(source)]
    if source == "predraft":
        selected = selected[selected.draft_year.eq(selected.season)]
    row, = selected.itertuples(index=False)
    profiles.append({
        "id": slug, "name": row.name, "role": role, "pos": row.pos,
        "startAge": int(row.age), "yearsPro": int(row.season - row.draft_year), "initialOVR": int(row.ovr),
        "opening": {"start": int(row.start), "seed": int(row.seed), "pid": int(row.pid), "source": source},
        "ratings": {key: int(getattr(row, "r_" + key)) for key in SKILLS},
    })
(HERE / "fixed_profiles.json").write_text(json.dumps(profiles, indent=2) + "\n")
