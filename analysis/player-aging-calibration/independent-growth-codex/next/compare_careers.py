"""Export full rating and performance paths for fixed and systematically chosen cases."""
import argparse
import json
from pathlib import Path
import sys

import pandas as pd

HERE = Path(__file__).resolve().parent
STUDY = HERE.parent
sys.path.insert(0, str(STUDY))
from review_cases import ABILITY, ability_rows, choose_cases, nba_paths, nba_performance, profiles, render_table, sim_performance


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("results", type=Path)
    cli.add_argument("--arm", choices=["CONTINUOUS", "ADAPTIVE", "ROLE", "ENTRY", "MATURE"], required=True)
    args = cli.parse_args()
    frame = pd.read_parquet(args.results / "native_ratings_and_stats.parquet")
    real = nba_paths(STUDY.parent)
    baseline_profiles = json.loads((HERE / "fixed_profiles.json").read_text())
    paths = profiles(frame, args.arm)
    active = frame[frame.arm.eq(args.arm) & frame.real & frame.slug.notna() & frame.source.ne("missing")]
    first_observed = active.groupby(["start", "seed", "slug"], as_index=False).age.min()
    chosen = {}
    for profile in baseline_profiles:
        match = first_observed[first_observed.slug.eq(profile["id"])].copy()
        match["age_gap"] = (match.age - profile["startAge"]).abs()
        opening = profile["opening"]
        match["alternate_opening"] = ~match.start.eq(opening["start"]) | ~match.seed.eq(opening["seed"])
        for row in match.sort_values(["alternate_opening", "age_gap", "start", "seed"]).head(1).itertuples():
            chosen[(row.start, row.seed, row.slug)] = "固定输入选中的画像"
    for label, row in choose_cases(paths):
        key = (row.start, row.seed, row.slug)
        chosen[key] = f"{chosen[key]}，{label}" if key in chosen else label
    output = args.results / "cases"
    output.mkdir(exist_ok=True)
    variants = list(dict.fromkeys([args.arm, "ENTRY", "ROLE", "ADAPTIVE", "CONTINUOUS", "CODEX_V5", "OLD", "PD9U"]))
    index = [
        "# 配对职业生涯", "",
        "固定输入画像覆盖在查看赛果前选中的职业阶段。正式案例另按能力、年龄与出场条件选择，包含逐年稳定、突变、退出和没有进入轮换的记录。"
        "模拟与真实 NBA 按球员身份对应，球队、出场和职业进度可能不同。各年龄使用同一计算口径。", "",
    ]
    for (start, seed, slug), label in chosen.items():
        cohort = frame[frame.start.eq(start) & frame.seed.eq(seed) & frame.slug.eq(slug)]
        name = cohort.name.iloc[0]
        filename = f"{start}-{seed}-{slug}.md"
        index.append(f"- {label} [{name}]({filename})")
        page = [
            f"# {name}　{start} 开档", "", label + "。", "",
            "赛季使用结束年份。括号内为季前成长差，箭头后的分数来自当季最后一次评分。"
            "分钟82按赛程折算。最终档案只有季前评分时会标明。", "",
            "## 真实 NBA", "", nba_performance(real[real.slug.eq(slug)]), "",
        ]
        for variant in variants:
            rows = cohort[cohort.arm.eq(variant)].sort_values("season")
            if rows.empty:
                continue
            assert not rows.season.duplicated().any(), (start, seed, slug, variant)
            page.extend([
                f"## {variant}", "",
                render_table(["赛季", "年龄", "节点", *ABILITY], ability_rows(rows)), "",
                sim_performance(rows), "",
            ])
        (output / filename).write_text("\n".join(page).rstrip() + "\n")
    (output / "INDEX.md").write_text("\n".join(index) + "\n")
    print(f"Wrote {len(chosen)} matched career dossiers.")


if __name__ == "__main__":
    main()
