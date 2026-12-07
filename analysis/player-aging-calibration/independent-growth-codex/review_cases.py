"""Build comparable 15-rating, game, and NBA paths for representative profiles."""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from score_native import DATA, HERE, KEY
from build_paths import ABILITY, nba_paths
from casebook import ability_rows, nba_performance, render_table, sim_performance


def profiles(frame, arm):
    d = frame[frame.arm.eq(arm) & frame.real & frame.slug.notna() & frame.source.ne("missing")].copy()
    d = d.sort_values([*KEY, "season"])
    group = d.groupby(KEY)
    small = group.agg(name=("name", "first"), slug=("slug", "first"), position=("pos_group", "first"),
                      start_age=("age", "min"), last_age=("age", "max"), start_ovr=("ovr", "first"),
                      max_minutes=("mp82", "max"), life_minutes=("mp82", "sum"))
    small["growth_count"] = group.growth.sum()
    small["holds_750"] = d.mp82.ge(750).groupby([d[k] for k in KEY]).sum()
    small["age34_minutes"] = d.mp82.where(d.age.eq(34), 0).groupby([d[k] for k in KEY]).sum()
    small["post32_minutes"] = d.mp82.where(d.age.ge(32), 0).groupby([d[k] for k in KEY]).sum()
    small["tp_shift"] = group.r_tp.last() - group.r_tp.first()
    small["ft_shift"] = group.r_ft.last() - group.r_ft.first()
    small["body_shift"] = group.r_spd.last() - group.r_spd.first()
    small["creation_shift"] = group.r_drb.last() + group.r_pss.last() + group.r_oiq.last() - (
        group.r_drb.first() + group.r_pss.first() + group.r_oiq.first())
    tallies = d[d.clean_growth & d.age.between(25, 30)].copy()
    tallies["prime_move"] = tallies[["d_" + k for k in ("ins", "dnk", "fg", "drb", "tp", "ft", "oiq")]].abs().max(axis=1)
    small["prime_move"] = tallies.groupby(KEY).prime_move.max()
    small["stable_club"] = group.last_team.nunique().eq(1)
    return small[small.growth_count.ge(2)].reset_index()


def choose_cases(x):
    young = x[x.start_age.le(23)]
    prime = x[x.start_age.between(24, 28) & x.holds_750.ge(3)]
    veteran = x[x.start_age.ge(29) & x.last_age.ge(34)]
    choices = [
        ("零场新秀", young[young.max_minutes.eq(0)], "start_ovr", .50),
        ("未进入稳定轮换的新秀", young[young.max_minutes.between(1, 749)], "life_minutes", .50),
        ("早期较弱、后来进入轮换", young[young.start_ovr.lt(52) & young.holds_750.ge(3)], "life_minutes", .50),
        ("持球能力成长的年轻后卫", young[young.position.eq("guard") & young.holds_750.ge(3)], "creation_shift", .88),
        ("正常巅峰技术波动", prime[prime.stable_club], "prime_move", .50),
        ("巅峰技术变化较大", prime, "prime_move", .98),
        ("速度下降后仍有轮换", veteran[veteran.body_shift.lt(0) & veteran.age34_minutes.ge(750)], "body_shift", .50),
        ("晚期发展外线", veteran[veteran.post32_minutes.ge(1000)], "tp_shift", .97),
        ("晚期手感下行", veteran[veteran.post32_minutes.ge(1000)], "ft_shift", .04),
    ]
    picked, seen = [], set()
    for label, sample, metric, quantile in choices:
        s = sample.dropna(subset=[metric])
        s = s[[ (r.start, r.seed, r.slug) not in seen for r in s.itertuples() ]]
        if s.empty:
            continue
        target = s[metric].quantile(quantile)
        r = s.loc[(s[metric] - target).abs().idxmin()]
        seen.add((r.start, r.seed, r.slug))
        picked.append((label, r))
    return picked


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("results", type=Path, help="Output folder of score_native.py")
    cli.add_argument("--arm", default="CODEX_V1")
    args = cli.parse_args()
    frame = pd.read_parquet(args.results / "native_ratings_and_stats.parquet")
    nba = nba_paths(HERE.parent)
    target = args.results / "cases"
    target.mkdir(exist_ok=True)
    entries = ["# 典型与异常的生涯路径", "", "按能力、年龄和出场分层选择。模拟表逐季保留全部 15 项评分，括号内为当次 Growth。箭头后的分数来自该季最后一次评分。", ""]
    for label, r in choose_cases(profiles(frame, args.arm)):
        name = f"{r.start}-{r.seed}-{r.slug}.md"
        entries.append(f"- {label} [{r['name']}]({name})")
        cohort = frame[frame.start.eq(r.start) & frame.seed.eq(r.seed) & frame.slug.eq(r.slug)]
        real = nba[nba.slug.eq(r.slug)]
        blocks = [f"# {r['name']}　{r.start} 开档", "", label, "", "## 真实 NBA", "", nba_performance(real), ""]
        for arm in [args.arm, "OLD", "PD9U"]:
            values = cohort[cohort.arm.eq(arm)].sort_values("season")
            if values.empty:
                continue
            assert not values.season.duplicated().any(), (r.slug, arm)
            blocks.extend([f"## {arm} 逐季", "", render_table(["赛季", "年龄", "节点", *ABILITY], ability_rows(values)), "",
                           sim_performance(values), ""])
        (target / name).write_text("\n".join(blocks) + "\n")
    (target / "INDEX.md").write_text("\n".join(entries) + "\n")
    print(f"Wrote {len(entries) - 4} comparable player dossiers.")


if __name__ == "__main__":
    main()
