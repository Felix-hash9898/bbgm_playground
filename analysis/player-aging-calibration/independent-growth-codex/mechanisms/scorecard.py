"""Summarize common native checks at the league-cell level."""
import argparse
from pathlib import Path

import pandas as pd

from audit_native import CELL, table

FIVE = ["ins", "dnk", "drb", "fg", "tp"]


def rates(frame, totals, group):
    return frame.groupby(group, observed=True)[totals].sum().reset_index()


def summarize(folder, arms):
    trajectory = folder / "trajectories"
    loss = pd.read_csv(trajectory / "stable_body_loss.csv")
    cells = pd.read_csv(folder / "verified_cells.csv")[CELL].drop_duplicates()
    loss = loss.merge(cells, on=CELL, validate="many_to_one")
    loss = loss[loss.years.eq(3) & loss.points.eq(8) & loss.floor.eq(50) & loss.body_tolerance.eq(4) &
                loss.skill.isin(FIVE) & loss.band.isin(["21-24", "25-29"])]
    tech = rates(loss, ["loss", "abs_gain", "n", "observed_next", "still_down"], [*CELL, "band"]).assign(
        loss_rate=lambda v: v.loss / v.n, gain_rate=lambda v: v.abs_gain / v.n,
        retained=lambda v: v.still_down / v.observed_next)
    separate = loss.assign(loss_rate=loss.loss / loss.n, gain_rate=loss.abs_gain / loss.n)
    person = pd.read_csv(trajectory / "stable_body_players.csv").merge(cells, on=CELL, validate="many_to_one")
    person["affected_rate"] = person.affected_players / person.eligible_players
    mature = pd.read_csv(trajectory / "mature_trajectories.csv").merge(cells, on=CELL, validate="many_to_one")
    mature = rates(mature[mature.years.eq(4) & mature.band.isin(["25-29", "30-32"])],
                   ["n", "observed", "sustained", "late_rotation", "lost_rotation"], [*CELL, "band"])
    result = pd.read_csv(folder / "league_competition.csv")
    result = result[result.scope.eq("all native years") & result.season.ge(result.start + 4)]
    outcome = result.groupby(CELL, as_index=False)[["spread", "ovr_spread", "top_five_retained_3", "high", "low"]].mean()
    p = pd.read_csv(folder / "player_production_spread.csv")
    p = p.groupby([*CELL, "measure"], as_index=False)[["p10", "median", "p90", "p97", "p97_minus_median"]].mean()
    early = pd.read_csv(trajectory / "early_support_rates.csv")
    early = early[early.view.eq("draft group") & early.years_pro.eq(1) & early.draft_age.le(20)]
    early = early.merge(cells, on=CELL, validate="many_to_one")
    for metric in ["all8", "any10", "two10"]:
        early[metric] *= early.n
    early = rates(early, ["n", "all8", "any10", "two10"], CELL)
    early["all8_rate"] = early.all8 / early.n
    draft = pd.read_csv(folder / "validation/draft_exposure.csv").query("round == 1")
    veteran = pd.concat([pd.read_csv(folder / f"matched_veteran_{arm}.csv") for arm in arms], ignore_index=True)
    return [("tech", tech), ("tech_axes", separate), ("people", person), ("mature", mature),
            ("rookie", early), ("draft_exposure", draft), ("veteran", veteran), ("competition", outcome), ("production", p)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--arms", nargs="+", required=True)
    args = parser.parse_args()
    out = args.folder / "scorecard"
    out.mkdir(exist_ok=True)
    for name, frame in summarize(args.folder, args.arms):
        table(frame, out, name)


if __name__ == "__main__":
    main()
