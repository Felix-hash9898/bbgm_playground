# 独立初版与原生实验

初版在 `6f606af12f597bc29aad3ab91f67587f0e2800fd` 封存，继续使用生产源树 `e57386bdde1509a7427c5c4033beb61aa24a6a7b`。封存文件记录独立设计输入、开发样本及代码校验和。此后才打开 OLD 和早先的研究配置与结论。 [初版设计](DESIGN_V1.md) · [封存收据](V1_FREEZE.json)

PD9U 研发将较年轻球员的四项进攻技能差异放在年度变动里，之前的独立审计见到了长期作用，同时观察到明显的年龄断点和巅峰回摆。过去的研发也发现，把持球或整体表现每年都推上相同斜率，和部分 NBA 表现的相关结构不符。独立开发集的成熟期同队年度变化同样缺乏强同向相关。对这次模型重要的检验是个人学习强度和专项是否能产生适量的持续路径，以及这些路径是否真正转成合理的球队职责。 [第六阶段历史研究](https://github.com/Felix-hash9898/bbgm_playground/blob/a95cfd740b4f01407317c0600273b347b4a9905f/analysis/player-aging-calibration/results/g6/RESULTS_R6.md) · [PD9U 逐人审计](../results/pd9u_independent/player_paths/PLAYER_PATH_AUDIT.md)

## V1 校准实验

采用 2011／201111 与 2018／201811，各十季，复用已封存的 OLD 和 PD9U 对照。先通过相同的生产入口创建全部开档，再仅在季前发展及相应的 POT 模拟接入 V1。原工作树的生产代码未参加写入。实际开发追踪同时取调用前与调用后评分。首季将潜在成长状态从联赛数据库回读。两组对照的原始档案已有合法的源代码、校验和、赛季和选秀资料。 [V1 原生运行](https://github.com/Felix-hash9898/bbgm_playground/actions/runs/47895525858) · [已有原生对照](https://github.com/Felix-hash9898/bbgm_playground/actions/runs/47738518202)

验证顺序为开档能力与名单、首届候选人、每个季前调用、原生常规赛表现、逐人对照。把三组的模拟赛程、首选初始化、NBA 数据与保留的 GameSim 规则一并作为背景。2016 开档与 NBA 留验身份留给下一阶段。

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
