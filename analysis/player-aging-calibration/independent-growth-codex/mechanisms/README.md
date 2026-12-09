# C4 根因研究复现说明

以 `codex-growth-c4-validated-20261208` 冻结模型为对照。本目录的模拟通过免费 Actions 运行。固定球员实验和 GameSim 在工作流签出目录的临时副本中启用对照，完整赛季使用同一个原生篮球 worker 和同一开局。研究分支为 `research/bbgm-codex-c4-mechanisms-20261208`。原工作区的 `src`、联赛存档和其他研究目录不需要作为写入目标。

## 档案和复现顺序

1. 运行 `audit_native.py`。脚本自动读取该研究树此前的原生 Parquet。使用 `--native` 将新校准或留验结果放在首位，同时保留先前的对照档案。
2. 从 Actions 运行 48208918508 和 48208784905 下载压缩档案。分别运行 `score_fixed_audit.py` 和 `score_games.py`，传入档案目录、已知提交和输出目录。固定消融核对四层 C4 模型、起始球员、原生 OVR 树、已归档固定输入上的全部重复基线评分。
3. 使用 `interpret_paths.py` 和 `score_cases.py`，为每个原生 Parquet 指定一个 `--native`，输出逐球员的 NBA 与模拟赛场轨迹和阵容方差。
4. 使用 `score_leagues.py` 读出对应种子的原生候选和 C4。它核对提交、完整性、工作流装入的实际引擎文件、每季完成记录、开局名单与市场、能力分布和首次选秀班级。用 `audit_native.py` 对已经重建的 Parquet 评分，检查全部能力、连续退步、入行集中增长和职业寿命。
5. 运行 `Rscript plot_scoring_paths.R results/fixed/scoring_paths.csv results/fixed/scoring_paths.png` 绘制固定输入的两种尾部。

主要统计定义以及开局控制集中在 [根因报告](CAUSAL_FINDINGS.md) 和 [独立留验协议](NEW_HOLDOUT.md)。固定球员档案和原生多赛季档案含完整输出，生成的评分表用于常规复查。

## 独立留验与归档

[独立留验结论](HOLDOUT_FINDINGS.md) 列出 C4 与技术修复的成对表现和本轮决策。云端评分入口为 `cloud-score.sh`，由校准和留验工作流调用。固定输入、校准联盟、留验联盟和评分结果分别由 [归档清单](FINAL_EVIDENCE.json) 标识。完整工作流产物已在这个工作区的 `native` 和 `results` 目录保存。
