# 复现 PD9U 独立验收

| 实物 | 标识 |
|---|---|
| OLD | `fb38275a0620da10cad5aef1955cf86ce4e45931` |
| PD9U 研究分支冻结点 | `a95cfd740b4f01407317c0600273b347b4a9905f` |
| 独立测试提交 | `2ccd58547d5e2172319d7b066ef379008c0a83f0` |
| 相同生产源树 | `e57386bdde1509a7427c5c4033beb61aa24a6a7b` |
| 独立的云端原生产物 | [47738518202](https://github.com/Felix-hash9898/bbgm_playground/actions/runs/47738518202) |
| 本地原始工件与摘要 | [工件目录](native/run_47738518202/) · [SHA-256 和开档收据](tables/integrity.json) |

云端工作流的正式配对为 2011 的 201111、201129，2016 的 201611、201629，以及 2018 的 201811、201829。每个种子跑 OLD 与 PD9U 各十季。另在每个开档的第一个种子用 PD9U 原样开档并打首个比赛日。所有 15 个 CI 工作单元成功。每个 Job 只运行一个篮球 Vitest worker，并关闭文件并行。定制测试仅发生在隔离研究分支和云端临时副本。 [工作流](https://github.com/Felix-hash9898/bbgm_playground/blob/2ccd58547d5e2172319d7b066ef379008c0a83f0/.github/workflows/pd9u-independent.yml) · [原生测试](https://github.com/Felix-hash9898/bbgm_playground/blob/2ccd58547d5e2172319d7b066ef379008c0a83f0/analysis/player-aging-calibration/cloud/pd/pd-audit.test.ts)

评分和复现只读封存数据。原始工件包括运行日志、单元公式自检、逐季进度、源文件哈希和十季结果。克隆只用于校验冻结的源文件对象。NBA 常规赛面板来自仓库中的真实比赛统计和球员身份资料，复现使用已有的 `data/nba_player_seasons.parquet`、投篮分区面板和全季比赛日志。核对研发 PD9 的脚本另外读取项目既有的 `results/g6_native` 三组归档。 [真实 NBA 初始面板生成](../../scripts/01_build_nba_panel.py) · [比赛日志聚合](../../scripts/13_nba_gamelog_panel.py) · [研究组原生结果](https://github.com/Felix-hash9898/bbgm_playground/blob/a95cfd740b4f01407317c0600273b347b4a9905f/analysis/player-aging-calibration/results/g6/RESULTS_R6.md)

在 Playground 根目录执行。Python 需要 pandas、NumPy、PyArrow，图使用基础 R。

```bash
audit_dir='analysis/player-aging-calibration/results/pd9u_independent'
audit_revision=2ccd58547d5e2172319d7b066ef379008c0a83f0
audit_clone='/private/tmp/bbgm-pd9u-independent-source'
audit_native="$audit_dir/native/run_47738518202"

git clone --single-branch --branch research/pd9u-independent-audit-20261207 \
  https://github.com/Felix-hash9898/bbgm_playground.git "$audit_clone"

# 工件已在研究目录，缺少时可以重新下载。
gh run download 47738518202 -R Felix-hash9898/bbgm_playground --dir "$audit_native"

python3 "$audit_dir/validate.py" "$audit_native" "$audit_revision" --git "$audit_clone"
python3 "$audit_dir/audit.py" "$audit_native" "$audit_revision" --git "$audit_clone"
python3 "$audit_dir/longitudinal.py" "$audit_native" "$audit_revision" --git "$audit_clone"
python3 "$audit_dir/diagnostics.py"
python3 "$audit_dir/reconcile.py" --git "$audit_clone"
Rscript --vanilla "$audit_dir/plot.R"
```

`mp82` 是按 82 场球队赛程折算的常规赛分钟。`plays36` 是每 36 分钟的 FGA + 0.44×FTA + TOV，用于两边一致地衡量结束回合的负担。`injury_scheduled_days` 沿用代码字段的场数，不能逐人解释为实际缺席的独立场次。中投、篮下、低位分区均按各自数据源记录。估计投篮能力波动时同时列出原始变动、出手门槛和近似扣除二项抽样噪声后的变动。空白是没有对应统计或达到边界仍未观察到结果的位置。

| 产物 | 如何定位 |
|---|---|
| 验收裁定和逐人例证 | [完整报告](AUDIT.md) · [逐年数据](tables/individual_seasons.csv) · [球员轨迹图](career_paths.png) |
| 原始成长与作用机制 | [15 项评分源码表](SOURCE_MAP.md) · [逐次变化](tables/offseason_transitions.csv) · [年龄与相关](tables/rating_correlations.csv) |
| 新秀和老将实况 | [首季同人](tables/matched_first_rookie_season.csv) · [五季同届生涯](tables/five_season_careers.csv) · [老将三分角色](tables/three_point_role_diagnostics.csv) · [长期留存](tables/career_horizons.csv) |
| 与研发旧实验对照 | [独立初判](INDEPENDENT_FINDINGS.md) · [PD9 与 PD9U 归档](tables/archived_pd9_vs_pd9u.csv) · [三分精确分解](tables/three_point_decomposition.csv) |
