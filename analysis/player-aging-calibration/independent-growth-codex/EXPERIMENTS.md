# 独立初版与原生实验

初版在 `6f606af12f597bc29aad3ab91f67587f0e2800fd` 封存，继续使用生产源树 `e57386bdde1509a7427c5c4033beb61aa24a6a7b`。封存文件记录独立设计输入、开发样本及代码校验和。此后才打开 OLD 和早先的研究配置与结论。 [初版设计](DESIGN_V1.md) · [封存收据](V1_FREEZE.json)

PD9U 研发将较年轻球员的四项进攻技能差异放在年度变动里，之前的独立审计见到了长期作用，同时观察到明显的年龄断点和巅峰回摆。过去的研发也发现，把持球或整体表现每年都推上相同斜率，和部分 NBA 表现的相关结构不符。独立开发集的成熟期同队年度变化同样缺乏强同向相关。对这次模型重要的检验是个人学习强度和专项是否能产生适量的持续路径，以及这些路径是否真正转成合理的球队职责。 [第六阶段历史研究](https://github.com/Felix-hash9898/bbgm_playground/blob/a95cfd740b4f01407317c0600273b347b4a9905f/analysis/player-aging-calibration/results/g6/RESULTS_R6.md) · [PD9U 逐人审计](../results/pd9u_independent/player_paths/PLAYER_PATH_AUDIT.md)

## V1 校准实验

采用 2011／201111 与 2018／201811，各十季，复用已封存的 OLD 和 PD9U 对照。先通过相同的生产入口创建全部开档，再仅在季前发展及相应的 POT 模拟接入 V1。原工作树的生产代码未参加写入。实际开发追踪同时取调用前与调用后评分。首季将潜在成长状态从联赛数据库回读。两组对照的原始档案已有合法的源代码、校验和、赛季和选秀资料。 [V1 原生运行](https://github.com/Felix-hash9898/bbgm_playground/actions/runs/47895525858) · [已有原生对照](https://github.com/Felix-hash9898/bbgm_playground/actions/runs/47738518202)

验证顺序为开档能力与名单、首届候选人、每个季前调用、原生常规赛表现、逐人对照。把三组的模拟赛程、首选初始化、NBA 数据与保留的 GameSim 规则一并作为背景。2016 开档与 NBA 留验身份留给下一阶段。

## 迭代与留验

V2 用相同的 2011／201111 与 2018／201811 开档做配对复测。V3 留下相同两个校准单元，并另备 2016／201611 留验。V3 同一冻结提交的推送运行有三个成功的矩阵任务和完整档案，GitHub 汇总状态显示 `startup_failure`。实验依据原生季前调用、完整赛季、检查和及开档回执评分。另一手动运行最初一直停在排队状态。2016 的赛果及留验 NBA 身份在最后一次校准选择后单独读取。 [初版结论](V1_READOUT.md) · [V2 结论与 V3 假设](V2_READOUT.md) · [V2 运行](https://github.com/Felix-hash9898/bbgm_playground/actions/runs/47898259477) · [V3 档案](https://github.com/Felix-hash9898/bbgm_playground/actions/runs/47900442210) · [V3 手动运行](https://github.com/Felix-hash9898/bbgm_playground/actions/runs/47900402786)

读取 V3 结果前固定判断口径。进攻分化看 21–23 岁起步窗口的终结回合变动标准差和上升至少 3 次的比例，同队及全体分别统计。入行机会看 2011 和 2018 两组中首轮逐届首年分钟，并检查次轮五年无出场和两个顺位组从未进轮换的比例。技术稳定性看 27 岁到 28 岁四项进攻能力大变动的发生率。老将看第五季起的分钟年龄、30–32 与 33–35 岁的罚球下降尾部和低出手者转为外线角色的频率。校准以是否稳定优于 V2、是否缩小真实差距为依据。留验只用于检查这些结论能否换开档复现。

V4 只重新安排年轻进攻专项的分化时间和部分有手感老将的射程训练。观察两处专项收益是否传到比赛，同时核对成熟期的稳定性、老将罚球和新秀出场。沿用相同校准种子及留验计划。 [V3 校准结论](V3_READOUT.md) · [V4 冻结收据](V4_FREEZE.json)

V4 校准选择先写入提交 `8ac8ce0ea`。随后打开 2016／201611 与真实留验身份，确认年轻突破改善，也发现部分老将总出手退化过快。V5 进一步检验保留成熟技术能否修正，复用 2018／201811 并用 2016／201629 做新的种子复验。模板只在临时运行目录转换成 TypeScript 源和测试。 [V4 校准](V4_CALIBRATION.md) · [V4 留验与 V5 实验](V4_VALIDATION.md) · [V4 原生运行](https://github.com/Felix-hash9898/bbgm_playground/actions/runs/47904456317) · [V5 冻结收据](V5_FREEZE.json)

## 本地复算入口

`score_native.py` 从本地下载的云存档读取完整开档和评分回执。它对照封存文件逐份验证源和档案内容，再生成逐人能力表以及按年龄、首发档位、曝光、选秀批次和队伍连续性分层的结果。`review_cases.py` 从这些档案抽取普通与异常球员的完整可观察路径。

```bash
study=analysis/player-aging-calibration/independent-growth-codex
python "$study/score_native.py" \
  --native "$study/native/run_47895525858" \
  --commit 6cea6fa7add9e3b8de62242ffb482d9aa0827a31 \
  --git /private/tmp/bbgm-codex-independent-growth-20261207 \
  --baseline-git /private/tmp/bbgm-pd9u-independent-20261207 \
  --out "$study/results/v1"
python "$study/review_cases.py" "$study/results/v1"
```

V2 用相同命令传 `--arm CODEX_V2`、原生运行 `47898259477` 和提交 `d2d93b30781ffd30afe6c0389b69c0e8b2e7608e`。V3 传 `--arm CODEX_V3`、运行 `47900442210` 和提交 `0abe03678a68fc19bcb24229ddf7f74fba7b3c5b`，校准时加 `--starts 2011 2018`。留验用 `--starts 2016 --nba-sample validation` 单独写入输出路径。生成候选案例时分别给 `review_cases.py` 同样的 `--arm`。

V4 使用 `--arm CODEX_V4`、运行 `47904456317` 和提交 `728cfd1067e1d80f3fa3a7807c0149f51c0d563f`，沿用 V3 的校准与留验参数。
