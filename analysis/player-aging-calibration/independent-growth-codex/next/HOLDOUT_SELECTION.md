# 留验候选选择

选择 C4 进入留验。实验源码和原生接入来自提交 b4ff9f384268d5cce5971295f01e06e16375c1b9。2016／201629 与 2018／201811 两个校准完成并核验后作出此选择。2011／201129 与 2018／201829 的 V5 对照已保存，选择时只读取它们的源码收据。 [校准运行](https://github.com/Felix-hash9898/bbgm_playground/actions/runs/48185614177) · [已封存 V5](https://github.com/Felix-hash9898/bbgm_playground/actions/runs/48180090267)

- 选秀年龄 ≤20、11–20 顺位首年中位分钟，C4 两组为 259 和 344，C3 为 192 和 120，V5 为 107 和 215。C4 两组 21–30 顺位分别为 42 和 31，仍离真实开发样本的 256 和 552 较远，五年结局随种子而变。C4 训练时点的改动在固定画像的五年总评上已基本吸收。 [首年与五年](results/c4-calibration/rookie_age_by_pick.csv) · [固定反事实](ENTRY_FIXED_READOUT.md)
- C4 的 21–23 岁终结回合年组离散为 2.49 和 2.85，NBA 开发样本为 2.84。三分与罚球出手变化的同队相关为 0.24 和 0.12，V5 为 0.69 和 0.71，NBA 为 0.15。27 岁发生任一大幅进攻技术变化的比例约 0.6%，C3 同样，V5 为 8.5%。 [实绩上下尾](results/c4-calibration/performance_tails.csv) · [同队联动](results/c4-calibration/same_team_skill_covariance.csv) · [逐岁技术](results/c4-calibration/native_technical_by_age.csv)
- 33–35 岁的主力继续降低终结量。按同身份、同年龄、双方基线均达到 1,800 分钟配对，C4 三年后仍出场为 89.5% 和 75.0%，V5 为 71.1% 和 61.4%。C4 的总体留场率在两个校准较 C3 低，2016 与 V5 接近。C4 和 C3 的固定原生老将画像逐项一致，联盟中的差别通过球员池和竞争传导。 [同人留场](results/c4-calibration/matched_veteran_survival.csv) · [全体留场与出手](results/c4-calibration/career_exit.csv)
- 2016 和 2018 的五年窗口里，C4 分别约有 13.8 和 14.0 支不同球队进过当季前五；C3 为 11.7 和 12.8，V5 为 11.3 和 14.6。胜率离散和三年持续性仍需留验。 [赛季与重建](results/c4-calibration/league_competition.csv)

留验使用同种子的 OLD、PD9U 和 V5，对照上一轮留验身份组和新的 2025–26 历史资料。核验条件、数据口径和未完成比较见 [留验协议](HOLDOUT_PROTOCOL.md)。
