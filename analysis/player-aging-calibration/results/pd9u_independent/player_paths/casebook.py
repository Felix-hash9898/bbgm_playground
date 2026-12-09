"""Render the individually reviewed trajectories with every rating and the game evidence."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

from build_paths import ABILITY, TABLES, OUT, require

LEGEND = {
    "opening_receipt": "开档", "opening_export": "归档开档", "direct": "成长",
    "predraft": "选秀前", "inferred": "归档相邻年", "first_export": "入场",
    "missing": "缺席", "unattributed": "评分记录",
}


def render_table(head, rows):
    return "\n".join([
        "| " + " | ".join(head) + " |",
        "| " + " | ".join(["---"] + ["---:"] * (len(head) - 1)) + " |",
        *["| " + " | ".join(str(cell) for cell in row) + " |" for row in rows],
    ])


def number(value, digits=0):
    return f"{value:.{digits}f}" if pd.notna(value) else "—"


def changed(value, signed=False):
    if pd.isna(value):
        return "—"
    return f"{int(value):+d}" if signed else str(int(value))


def shooting(made, attempts):
    if pd.isna(attempts) or attempts == 0:
        return "—"
    return f"{int(made)}/{int(attempts)}"


def efficiency(r):
    return [
        number(r.gp) if r.season_complete else "—",
        number(r.mp82) if r.season_complete else "—",
        number(r.pts36, 1),
        number(r.ast36, 1),
        number(r.tov36, 1),
        number(r.orb36, 1) + "/" + number(r.drb36, 1),
        number(r.stl36, 1) + "/" + number(r.blk36, 1),
        shooting(r.ft, r.fta),
        shooting(r.tp, r.tpa),
        shooting(r.fgMidRange, r.fgaMidRange),
        shooting(r.fgAtRim, r.fgaAtRim),
        shooting(r.fgLowPost, r.fgaLowPost),
    ]


def stage_label(r):
    if r.source == "missing":
        if pd.notna(r.retired) and r.season > r.retired:
            return "已退役"
        return "无现役记录"
    if r.source == "predraft":
        return "选秀前"
    if r.end_of_window:
        return "末季后季前赛"
    bits = []
    if pd.notna(r.team_pre):
        bits.append(r.team_pre)
    if pd.notna(r.last_team) and r.last_team != r.team_pre:
        bits.append(r.last_team)
    if r.active_pre == "free_agent":
        bits.insert(0, "自由球员")
    if r.n_teams >= 2:
        bits.append("多队")
    if r.inseason_damage:
        bits.append("季内掉分")
    return "→".join(bits) if bits else "无开季球队"


def ability_rows(frame):
    for r in frame.itertuples(index=False):
        label = LEGEND[r.source]
        if r.end_of_window:
            label += "／仅季前"
        row = [r.season, r.age, label]
        for k in ABILITY:
            value = getattr(r, "r_" + k)
            delta = getattr(r, "d_" + k)
            damage = getattr(r, "end_" + k) - value
            cell = changed(value)
            if pd.notna(delta) and delta:
                cell += f" ({changed(delta, True)})"
            if pd.notna(damage) and damage:
                cell += f" → {changed(getattr(r, 'end_' + k))}"
            row.append(cell)
        yield row


def sim_performance(frame):
    titles = ["赛季", "角色／球队", "场次", "分钟82", "分/36", "助/36", "误/36", "攻板/守板",
              "断/帽", "罚球", "三分", "中投", "篮下", "低位", "伤病预计缺阵"]
    lines = []
    for r in frame.itertuples(index=False):
        lines.append([r.season, stage_label(r), *efficiency(r),
                      number(r.injury_expected_games) if r.season_complete else "—"])
    return render_table(titles, lines)


def nba_performance(frame):
    stat_labels = ["赛季", "年龄", "球队", "场次", "分钟82", "分/36", "助/36", "误/36", "攻板/守板",
                   "断/帽", "罚球", "三分", "中投", "篮下", "低位"]
    x = frame.sort_values("season").copy()
    if x.empty:
        return "可用的 NBA 数据中无该球员的常规赛记录。"
    x["season_complete"] = True
    rows = []
    for r in x.itertuples(index=False):
        team = r.last_team if r.n_teams == 1 else f"{r.first_team}→{r.last_team}"
        rows.append([r.season, r.age, team, *efficiency(r)])
    return render_table(stat_labels, rows)


def review(case, native, nba, archived):
    slug, start = case["slug"], case["start"]
    batch = native[native.slug.eq(slug) & native.start.eq(start)]
    require(not batch.empty, f"No independent archive for {slug}/{start}")
    name = batch.iloc[0]["name"]
    real = nba[nba.slug.eq(slug)]
    blocks = [f"# {name}　{start} 开档", "", f"**{case['result']}**　{case['selected']}", ""]
    for note in case["notes"]:
        blocks.extend([note, ""])
    if case.get("links"):
        blocks.extend([" · ".join(f"[{caption}]({url})" for caption, url in case["links"]), ""])
    blocks.extend([
        "## 真实 NBA 逐季表现（数据覆盖 1997–2025）",
        "",
        nba_performance(real),
        "",
        "## 现行候选和 OLD 的完整观察时间线",
        "",
        "括号内是当次 Growth 的净变化。箭头后的数值来自同一赛季最后一次存档评分。"
        "赛季为结束年份。分钟82按球队赛程折算。命中列为命中数／出手数。"
        "赛季末界限后的季前赛只有评分。成长前提、明细和术语见 [逐人审计](../PLAYER_PATH_AUDIT.md)。",
        "",
    ])
    for arm in ("PD9U", "OLD"):
        for seed, frame in batch[batch.arm.eq(arm)].groupby("seed"):
            rows = frame.sort_values("season")
            blocks.extend([f"### {arm}　种子 {seed}", "",
                           render_table(["赛季", "年龄", "节点", *ABILITY], ability_rows(rows)), "",
                           sim_performance(rows), ""])
    for seed in case.get("archived_seeds", []):
        batch_old = archived[archived.slug.eq(slug) & archived.start.eq(start) & archived.seed.eq(seed)]
        require(set(batch_old.arm) == {"PD9", "PD9U"}, f"Incomplete comparator {slug}/{start}/{seed}")
        blocks.extend([f"## 研发归档对照　种子 {seed}", "",
                       "技术评分从相邻赛季原档恢复。这里保留归档自然开档条件。", ""])
        for arm, frame in batch_old.groupby("arm"):
            values = frame.sort_values("season")
            blocks.extend([f"### {arm}", "", render_table(["赛季", "年龄", "节点", *ABILITY], ability_rows(values)), "",
                           sim_performance(values), ""])
    return name, "\n".join(blocks) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tables", type=Path, default=TABLES)
    parser.add_argument("--notes", type=Path, default=OUT / "case_notes.json")
    parser.add_argument("--output", type=Path, default=OUT / "cases")
    args = parser.parse_args()
    cases = json.loads(args.notes.read_text())
    sim = pd.read_parquet(args.tables / "native_screened_years.parquet")
    nba = pd.read_parquet(args.tables / "nba_player_years.parquet")
    historical = pd.read_parquet(args.tables / "historical_player_years.parquet")
    args.output.mkdir(parents=True, exist_ok=True)
    index = ["# 逐人审查记录", "",
             "每页同时保留两枚种子的 PD9U 与 OLD、所有 15 项评分和同人 NBA 比赛记录。"
             "案例包括合理、值得怀疑和无法由比赛数据判别的路径。",
             "", "案例从用途和年龄分层挑选，并纳入典型路径、边缘球员、退出路径、健康极端事件和两种结果的同人对照。",
             "", "| 年龄／角色 | 球员与开档 | 结论 | 选取理由 |", "| --- | --- | --- | --- |"]
    keys = set()
    for case in cases:
        key = (case["slug"], case["start"])
        require(key not in keys, f"Duplicate case {key}")
        keys.add(key)
        name, text = review(case, sim, nba, historical)
        file = f"{case['start']}-{case['slug']}.md"
        (args.output / file).write_text(text)
        index.append(f"| {case['group']} | [{name} · {case['start']}]({file}) | {case['result']} | {case['selected']} |")
    (args.output / "INDEX.md").write_text("\n".join(index) + "\n")
    print(f"Rendered {len(keys)} manually reviewed dossiers.")


if __name__ == "__main__":
    main()
