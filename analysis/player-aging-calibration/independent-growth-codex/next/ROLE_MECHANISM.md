# 原生角色与上场机会

同一场景在原生 GameSim 中用配对随机数重复 12 场。十个画像各有自动和指定轮换，六种评分或年龄条件，共 1,440 场。两项测试通过，包含由原生 POT 使用已兑现进攻成长状态的检查。同一评分只改变年龄时，所有配对赛果逐行相同。本实验的伤病率为零。 [固定输入](fixed_profiles.json) · [新秀输入](entry_profiles.json) · [运行记录](https://github.com/Felix-hash9898/bbgm_playground/actions/runs/48182916210)

![固定队友下自动轮换与指定轮换的分钟对照](results/mechanism-c3/rotation_minutes.png)

| 球员 | V5 自动分钟 | C3 自动分钟 | C3 指定计划与实际分钟 |
|---|---:|---:|---:|
| Anfernee Simons | 2.2 | 7.5 | 14／13.2 |
| Jarred Vanderbilt | 2.3 | 5.3 | 14／11.8 |
| Troy Brown Jr. | 6.8 | 19.2 | 14／13.5 |
| Josh Okogie | 19.5 | 19.4 | 14／14.0 |
| Kyle Korver | 0.4 | 2.7 | 24／22.0 |

Simons 和 Vanderbilt 从相同的 37 OVR 起步，C3 的成长后评分分别为 48 和 46，两人均到自动轮换第九位附近。进攻和防守角色使他们的分钟与每分钟表现有差异。Troy Brown Jr. 从队内第九升到第七。Okogie 的分钟近似持平，C3 评分低 2 点。各行使用单次评分路径和重复比赛，用于验证机制。 [逐行结果](results/mechanism-c3/fixed_game_effects.csv)

低龄年轻球员和高龄射手在得到固定机会时都能上场。C3 的 40 岁 Korver 按指定轮换每 36 分钟有约 4.9 次三分出手，自动轮换实际只打 2.7 分钟。38 岁 LeBron 依然是自动轮换首位，场均约 37 分钟，终结出手较 V5 少。老将技术变化、进攻回合归属、自动排序和退役各自改变结果。 [分钟和出手](results/mechanism-c3/fixed_game_effects.csv) · [原生退役风险](results/mechanism-c3/fixed_retirement_risk.csv)

## 成长方向的持续时间

固定球员的 20–23 岁攻筐与外线成长差，减去同画像同年龄的均值后，在 C3 的一年与四年滞后相关分别为 0.67 与 0.24。C2 为 0.49 与 0.20，V5 为 0.40 与 −0.02。四年后的 C3 配对中，两次差值都至少两分的 262 个窗口有 34.7% 改变了方向。差异来自相同起点上的配对随机重复。 [逐年方向变化](results/fixed-c3/skill_change_timing.csv)
