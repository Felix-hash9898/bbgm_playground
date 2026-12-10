# Growth G8：以玩家体验为核心的成长研发（2026-12-09 起）

用户于 2026-12-09 调整目标：不再区分 Claude 与 Codex 路线，不再围绕统计合格线迭代，以重视真实篮球逻辑、历史开档、选秀培养、交易续约和长期建队的玩家体验为准。完成标准：相对 Playground 有明确可感知的整体提升，不引入严重的新问题，不丢失 Playground 的重要优势，剩余缺陷经过调查且可接受。

此前的 R8L 统计确认按原计划完成并存档（`../g7/EVIDENCE_R7.md` §28–29）。

## 1. 统一口径：玩家体验评分（脚本 801）

**数据来源**：所有臂都使用同一审计格式的原生球员赛季档案、同一组历史开档和同一套引擎。
- OLD、PD9U、R8L、R8N：本研究的 42 格面板。
- C4、C4S、V5：取自 Codex 档案，覆盖 6 格，与本研究的 OLD 是同一份原生数据。核验方法：两边 OLD 的出场分钟逐行一致。
- OFF 与 G8 候选：本阶段新跑的原生模拟。
- NBA：1990–2014 年起的 10 季窗口。

**计算方法**：每个指标在每格（或每个 NBA 窗口）单独计算，再报告各格的均值与格间标准误。

**八个维度及其指标**（"仅模拟"表示需要评分数据，没有 NBA 对照）：

| 维度 | 指标 |
|---|---|
| 年轻球员 | 首轮新秀季分钟中位数；首轮 4 季内无 1000 分钟赛季（失败）；有 2000 分钟赛季（首发）；1–5 顺位与 15 顺位后 6 季内出现 z ≥ 2 赛季；首轮 OVR 前 4 年变化的离散与中位（仅模拟） |
| 技术特色 | 21–23 岁 4 年技术变化的个人内离散（仅模拟）；三分出手占比、罚球率、助攻、三分出手与罚球出手 4 年变化的离散，相对 NBA |
| 能力可靠 | 21–30 岁任一技术单年跌 ≥ 5（仅模拟）；21–27 岁 3 年内任一技术跌 ≥ 8（仅模拟）；罚球 ≥ .80 的射手 4 年后仍 ≥ .80 |
| 成型后发展 | 24–25 岁 z ≥ 1 者在 26–29 岁再升 1；25–27 岁 4 年内 OVR 升 ≥ 6（仅模拟） |
| 身体 | 30 岁及以下任一身体评分单年跌 ≥ 4（仅模拟）；30–33 岁速度加弹跳的年变化（仅模拟） |
| 老将 | 33–35 岁打 1800+ 分钟者 3 年后仍打 750+；32–35 岁 BPM 年变化；33 岁以上分钟占比 |
| GM 与 POT | 20–21 岁 POT 与 25–27 岁最高 OVR 的相关；POT 被超出（仅模拟）；顺位与 6 季内最佳 z 的相关 |
| 联盟 | 23 岁及以下分钟占比；按分钟加权的平均年龄；OVR ≥ 70 / ≥ 60 人数的早晚期对比（仅模拟）；后期球队前 8 人平均 OVR 的队间离散（仅模拟）；每季最佳 z |

## 2. PX 家族的设计与固定球员检查（脚本 800）

**设计思路**：把技术的"学习"与"退步"分开。
- 学习：非负。按能力组（内线、投射、组织、阅读）给出方向冲击，另有一个年度"好年份"乘数，集中产生突破。
- 退步：非负，只出现在成熟期，主要表现为整体性的"下滑年份"。投射手感与阅读退步最少，运动型终结与篮板退步最多。
- 身体评分：采用已验证的稳定规则，有独立的小噪声，不跟随学习冲击。
- 每项能力、每个年龄的年均变化与 Playground 相同，从而保留 Playground 的联盟节奏。成熟期的技术均值取 R8L 的证据值；Playground 的成熟期均值 −0.2 主要是向下取整造成的偏差。

**固定球员检查**：用 2018/201811 开档的全部真实球员起始评分，只模拟成长，不跑比赛，也不处理退役。

| 指标（19–21 / 25–27 岁起） | OLD | R8L | PX6（V6） |
|---|---|---|---|
| 4 年 OVR 变化 sd | 9.0 / 5.7 | 4.6 / 3.4 | 6.5 / 2.8 |
| 最差 10% 的 4 年变化 | −0.7 / −9.5 | +2.2 / −4.2 | +3.5 / −2.7 |
| 4 年内任一技术单年跌 ≥ 5 | 0 / 0 | .82 / .83 | 0 / .10 |
| 个人技术分化 | 4.3 / 1.2 | 6.3 / 4.8 | 7.4 / 2.8 |
| 4 年 OVR 升 ≥ 6 | 73% / 8.8% | 70% / 6.3% | 77% / 3.5% |

这一设计的代价是成型后的大幅上升比 R8L 少。只靠非负学习和确定性退步时（P1A、P1B），离散度太小：最差 10% 也能涨 6 点，成型后几乎不再变化。加宽学习、加入好年份乘数和随机退步，才得到 V6。

## 3. 基线玩家体验评分（运行 48413531305；全部格）

| 指标 | NBA | OLD | R8L | PD9U | C4 | C4S | V5 |
|---|---|---|---|---|---|---|---|
| 首轮新秀季分钟中位数 | 1095 | 734 | 208 | 415 | 1061 | 1025 | 213 |
| 首轮失败 | .191 | .233 | .293 | .317 | .237 | .229 | .329 |
| 首轮首发 | .488 | .529 | .440 | .411 | .541 | .526 | .426 |
| 1–5 顺位成星 | .171 | .270 | .233 | .190 | .311 | .267 | .117 |
| 15 顺位后成星 | .044 | .129 | .201 | .220 | .155 | .152 | .137 |
| 顺位与成就的相关（负值为好） | −.243 | −.129 | −.010 | +.024 | −.023 | −.020 | −.012 |
| 个人技术分化 | — | 2.16 | 5.73 | 6.27 | 7.20 | 6.04 | 6.00 |
| 风格变化离散 / NBA | 1 | .76 | .79 | .80 | .86 | .79 | .90 |
| 技术单年跌 ≥ 5 | — | .000 | .338 | .404 | .173 | .084 | .097 |
| 技术 3 年跌 ≥ 8 | — | .038 | .281 | .385 | .300 | .089 | .135 |
| 罚球射手保持 | .783 | .764 | .772 | .735 | .718 | .726 | .759 |
| 成型后上升（BPM） | .173 | .146 | .199 | .214 | .129 | .166 | .171 |
| 25–27 岁 OVR 升 ≥ 6 | — | .051 | .023 | .011 | .003 | .012 | .081 |
| 身体单年跌 ≥ 4（≤30 岁） | — | .143 | .015 | .014 | .005 | .005 | .004 |
| 30–33 岁速度加弹跳年变化 | — | −6.6 | −2.5 | −2.5 | −3.0 | −3.0 | −3.3 |
| 老将 3 年后仍在打 | .569 | .468 | .634 | .644 | .639 | .565 | .557 |
| 33 岁以上分钟占比 | .144 | .103 | .131 | .143 | .125 | .120 | .093 |
| 23 岁及以下分钟占比 | .146 | .188 | .143 | .145 | .181 | .179 | .151 |
| 按分钟加权的平均年龄 | 27.86 | 27.14 | 27.83 | 27.96 | 27.45 | 27.42 | 27.32 |
| POT 与成就的相关 | — | .569 | .779 | .786 | .720 | .768 | .479 |
| OVR ≥ 70 人数，第 1–3 季 → 第 8–10 季 | — | 7.0 → 23.4 | 6.1 → 7.7 | 5.6 → 4.5 | 6.4 → 14.8 | 7.6 → 19.4 | 6.7 → 32.9 |
| 后期球队强度离散 | — | 2.11 | 1.35 | 1.31 | 1.30 | 1.37 | 1.61 |

**解读**

- **Playground（OLD）的优势**：
  - 技术从不随机大跌；
  - 新秀能上场，选秀顺位有价值；
  - 球队之间强弱分明。
- **Playground 的缺陷**：
  - 球员的技术特色几乎不演化（分化 2.2）；
  - 身体评分不稳定，30 岁后运动能力下降过快（速度加弹跳每年 −6.6）；
  - 老将离场偏早，联盟偏年轻；
  - 评分膨胀：10 年后 OVR ≥ 70 的人数是开档的 3 倍；
  - POT 对成就的预测力偏弱。
- **R8L 的优势**：
  - 技术特色、身体规则、老将与联盟年龄都更接近 NBA；
  - 人才分布在 10 年间保持稳定；
  - POT 可信。
- **R8L 对玩家体验最严重的问题**：
  - 首轮新秀几乎不上场（中位数 208 分钟）；
  - 选秀顺位与成就几乎无关；
  - 34% 的球员季出现某项技术单年跌 ≥ 5。
- **C4 的情况**：用入行加成让新秀上场，选秀价值同样接近 0；技术大跌少于 R8L，但多于 Playground。

"15 顺位后成星"在所有臂都是 NBA 的 3–5 倍。这一项可能部分来自模拟 BPM 的分布形状与 NBA 不同，只用于臂间比较。

> **Correction (study 801, revised draft measures):** the draft rows in the §3 table use the first version of the measures. That version took the best z from seasons of any length. Sim BPM in seasons of a few dozen minutes is extreme, so "stars after pick 15" came out at 3–5 times NBA, and the pick → achievement correlation was close to 0 for every arm. From §4 on, only seasons of 1000+ minutes count, and the correlation is a Spearman correlation that ranks players with no regular season last. On this measure every arm is −.5 to −.63 (NBA −.50), and stars after pick 15 are .003–.02 (NBA .010). **Draft value is not a defect of any candidate.**

## 4. Native results for Official, PX6, PX6B and PX7e (12 calibration cells: 2011, 2016, 2018 × seeds 11, 29, 47, 63)

Runs:
- 48412680758: OFF.
- 48413201713: PX6 and PX6B.
- 48417907734: PX7e.

Scoring: analysis run 48419913631, `cloud_48419913631/g8-analysis/experience_12.csv`.

| Measure | NBA | OFF | OLD | R8L | C4 | PX6 | PX6B | PX7e |
|---|---|---|---|---|---|---|---|---|
| First-round rookie-season minutes, median | 1095 | 1087 | 658 | 227 | 1061 | 614 | 857 | 702 |
| First-round bust / starter | .19/.49 | .19/.59 | .24/.52 | .28/.45 | .24/.54 | .29/.45 | .23/.50 | .28/.46 |
| Picks 1–5 who become stars | .16 | .31 | .28 | .21 | .31 | .19 | .23 | .19 |
| Draft pick → achievement (Spearman) | −.50 | −.52 | −.52 | −.60 | −.59 | −.60 | −.62 | −.63 |
| Individual skill divergence | — | 2.1 | 2.2 | 5.7 | 7.2 | 5.2 | 5.2 | 5.5 |
| Style change spread / NBA | 1 | .78 | .75 | .79 | .86 | .72 | .72 | .97 |
| Any skill down 5+ in one year (age 21–30) | — | 0 | 0 | .34 | .17 | .017 | .015 | .003 |
| Any skill down 8+ within 3 years | — | .04 | .04 | .28 | .30 | .008 | .007 | .003 |
| FT shooter keeps FT ≥ .80 four years on | .78 | .77 | .76 | .77 | .72 | .78 | .78 | .79 |
| Rise after maturity (BPM) | .17 | .14 | .14 | .18 | .13 | .08 | .08 | .175 |
| Physical rating down 4+ in one year (age ≤30) | — | .27 | .14 | .015 | .005 | .015 | .06 | .014 |
| Speed + jumping, yearly change at 30–33 | — | −11.6 | −6.6 | −2.5 | −3.0 | −2.5 | −6.6 | −2.5 |
| Veterans still playing 3 years on | .57 | .27 | .47 | .63 | .64 | .62 | .46 | .67 |
| Veteran BPM, yearly change | −.43 | −.64 | −.53 | −.55 | −.44 | −.50 | −.57 | −.71 |
| Share of minutes at 33+ | .144 | .063 | .102 | .131 | .125 | .137 | .101 | .139 |
| Minute-weighted age | 27.86 | 26.51 | 27.12 | 27.83 | 27.45 | 27.71 | 27.20 | 27.68 |
| POT → achievement | — | .58 | .57 | .78 | .72 | .73 | .72 | .73 |
| OVR 70+, early → late | — | 5.8→18.8 | 7.0→23.4 | 6.5→7.3 | 6.4→14.8 | 6.6→15.3 | 6.3→14.4 | 7.0→22.5 |
| Late team-strength spread | — | 2.37 | 2.19 | 1.34 | 1.30 | 1.72 | 1.90 | 2.00 |

**Findings**

1. **Official is worse than Playground.**
   - Physical ratings are the least stable (single-year drops of 4+ at .27).
   - Athletic decline is far too fast (−11.6 a year).
   - Veteran retention is .27.
   - The league is far too young (minute-weighted age 26.5).

   Playground's later aging was a correct choice.
2. **PX6 vs PX6B (ablation).** Using Playground's physical path raises rookie minutes from 614 to 857, but brings back fast athletic decline and early veteran exits.
   - Young physical means barely differ between the two. The rookie-minute gap comes from veterans fading quickly in Playground and opening rotation spots.
   - This is a competition effect, not young development. Improving rookie minutes by making veterans decline faster would be using Growth to compensate for the rotation module, so it is not adopted.
3. **PX6's main defect is little development after maturity** (rise after maturity .08). PX7e adds "reading drives mature learning": a player whose reading (oiq, diq) is above 50 keeps learning his other skills more easily from 23 to 30. It also shrinks the random IQ jumps and softens random regression.
   - Every measure reaches the best level so far: rise after maturity .175, near NBA; style spread .97; single-year skill drops .003.
4. **PX7e's casebook exposed a serious defect: runaway stars.** In some worlds:
   - Kawhi goes from 57 to 88 OVR (ins +71, pss +53, BPM +24.5);
   - Drummond reaches 84 (fg +76, ft +65);
   - Beal and others put up 70+ BPM seasons.

   In the fixed-player check, the 99th percentile of a player's largest one-year skill gain over 8 years is **64 points** for PX6 and PX7e (OLD 20). 55–61% of young players have a one-year gain of 15+ (OLD 10%).

   The cause is the multiplicative good-year factor M = exp(ηc): at η = 1 and c = 3 the gain is multiplied by 12. Reading-driven learning compounds this: high reading → every skill learns faster → OVR keeps rising.

   The aggregate scorecard did not catch this (top z was 4.92, the same as OLD). The casebook did. From now on the scorecard also reports the one-year gain tail, the number of OVR 80+ players, and the best OVR and BPM late in the run.

## 5. PX8: bounded learning (study 800, fixed-player check)

**Changes**

- **A year's learning of one skill is bounded:** gain = lcap · tanh(L / lcap).
  - lcap is 18 at 19, 16 at 23, 13 at 26, 10 at 29, 7 at 32 and 4.5 at 40. The reading skills get 1.2 times that.
  - Leaps are still possible, but no single year adds 30 or more.
- **The good-year multiplier is weaker:** η ≈ 0.35, with its draw clipped at ±2.5.
- **Spread between players now comes from a "learning year" shared by all skills.** It is additive, with a share κ of the learning shock: .75 when young, .4 when old. In a good year every skill improves together; in a poor year almost nothing is learned.
  - This produces breakouts and stagnation with no hidden potential trait.
- **The reading term is bounded:** (iq − 50) / 10 is clipped to [−1.5, 1.25], with a slope of 2 from 23 to 30.
- **Each age's mean is recalibrated** with the capped learning, using fixed draws, to the same targets (Playground's realized young means, then the R8L evidence values).

**Result**

| Starting age 19–21 / 25–27 | OLD | R8L | PX7e | PX8 (pure caps) | PX8d |
|---|---|---|---|---|---|
| 4-year OVR change sd | 9.0 / 5.7 | 4.6 / 3.4 | 6.6 / 2.9 | 4.8 / 2.1 | 6.0 / 2.6 |
| Worst 10% | −0.7 / −9.5 | +2.2 / −4.2 | +3.7 / −3.2 | +5.0 / −2.7 | +3.6 / −3.0 |
| 8-year 99th percentile | 34.8 / 9.4 | 23.3 / 5.4 | 38.3 / 6.9 | 26.1 / 2.2 | 30.0 / 5.2 |
| Largest one-year skill gain, 99th percentile | 20 / 5 | 16 / 12 | 64 / 48 | 14 / 9.6 | 18 / 11.9 |
| Share with a one-year gain ≥ 15 | .10 / 0 | .06 / 0 | .55 / .20 | 0 / 0 | .18 / 0 |
| Any skill down 5+ in one year | 0 / 0 | .82 / .83 | 0 / .02 | 0 / .01 | 0 / .01 |
| Top-quarter players who rise 3+ in 4 years (25–27) | .18 | .16 | .155 | .08 | .13 |

**Reading**

- Capping alone (PX8) removes the runaway but also the spread: even the worst 10% of young players gain 5, and almost nobody develops after maturity. The heavy tail had been doing nearly all the work of separating players.
- The shared learning year restores the spread, and PX8d keeps the tail below OLD.

## 6. Native results for PX8d and PX8h (12 calibration + 6 holdout cells)

Runs 48421565575 and 48426018153; scoring run 48428033647. Full tables and the rating are in `RESULTS_G8.md`.

| Measure | PX7e (12) | PX8d (12 / hold) | PX8h (12 / hold) | OLD (12 / hold) |
|---|---|---|---|---|
| One-year skill gain, 99th percentile | 38.1 | 14.3 / 14.0 | 14.3 / 14.3 | 12.9 / 13.0 |
| OVR 80+ late / best OVR late | 3.7 / 86 | 0.4 / 78 | 0.06 / 77 | 1.8 / 84 |
| Best BPM late | 25.1 | 16.6 / 17.4 | 15.4 / 16.7 | 21.0 / 20.8 |
| Individual skill divergence | 5.5 | 3.8 / 3.8 | 4.3 / 4.4 | 2.2 / 2.2 |
| Any skill down 5+ in a year | .003 | .001 / .001 | .001 / .001 | 0 / 0 |
| Rise after maturity (BPM) | .175 | .178 / .148 | .135 / .148 | .144 / .183 |
| POT → achievement | .73 | .77 / .77 | .79 / .78 | .57 / .57 |
| First-round rookie minutes | 702 | 626 / 632 | 542 / 630 | 658 / 730 |

**Casebook scan (30 real players × every world of their opening)**

| Version | Worlds with a single-skill change of 40+ | Best season BPM ≥ 15 | Max OVR |
|---|---|---|---|
| PX8h | 6 / 180 | 2 | 79 |
| PX8d | 2 / 180 | 4 | 76 |
| OLD | 11 / 180 | 3 | 78 |
| R8L | 4 / 180 | 2 | 75 |
| Official | 27 / 120 | 4 | 82 |
| PX7e | 15 / 120 | 8 | 88 |

PX8h adds "strengths develop" (+2.5 learning shift per 10 points above the player's own skill mean, clipped to ±1.5) and wider group directions to PX8d. Identity rises from 3.8 to 4.4; the other measures stay within cell noise. PX8h is the final candidate.

The OLD holdout cells were also run in 48420932764, but the 42-cell panel already contains them. That source was dropped from scoring; the de-duplication in 801 had already kept the panel's rows.

## 7. Audit acceptance checks, PX8k and the rotation-entry ablation (runs 48429973398, 48431307887, 48434320844)

- **Audits read in full**:
  - `pd9u_independent/AUDIT.md`;
  - `player_paths/PLAYER_PATH_AUDIT.md`;
  - the judgment text of all 30 cases under `player_paths/cases/`.

  Their acceptance items were re-implemented as study 804 (`scripts/804_g8_audit_checks.py`). On one PD9U cell it reproduces the published figures:
  - the 8+ swing share is 33–35% through age 27 and falls to 5% at 28;
  - .70 of mid-range drops still keep at least half of the loss two seasons later;
  - the veteran FT decline rate is .285.
- **PX8k** is PX8h with these changes:
  - learning sd 13 to age 25, 12 at 28, 8 at 31;
  - learning cap 14 at 26, 12 at 29, 8 at 32;
  - reading term slope 3 from 23 to 30;
  - shared learning year κ = .7 at 25–29.

  Effects:
  - rise after maturity improves from .135 / .148 to .210 / .164 (NBA .173);
  - 25–27-year-olds gaining 6+ OVR in 4 years double, to .025–.027;
  - style spread reaches .77 / .79 of NBA;
  - runaway control holds: OVR 80+ is 0.3–0.6 per season, the best late BPM 15–18.5, and the one-year gain 99th percentile 14.4.
- **Ablation PX8kY** runs the Playground formula through age 23.
  - The draft class that never reaches 750 minutes in 5 seasons stays the same: .567 vs .568.
  - POT → achievement falls to .65, and OVR 70+ inflates to 21.6 late, as in OLD.
  - Together with PX6B (Playground physical path: .561), this shows the entry gap comes from established players keeping their place. Every growth without random collapse sits at .52–.58; OLD's .45 comes from its random declines of established players. Fixing it would take the frozen rotation module.
- **Casebook scan (PX8k)**:
  - 3 / 180 worlds have a single-skill change of 40+;
  - best season BPM ≥ 15 in 3;
  - max OVR 82, in one world (Kawhi 201171, 57 → 82). This is a rare tail.

## 8. Long-run validation, Official holdout, 15-ability casebook (runs 48436385442, 48439674146, 48442049553)

- **20-season runs.** OLD, PD9U and PX8k, 2011 and 2018 openings, seeds 93 and 97. In the harness, `GROWTH_RD_YEARS` now accepts 20, and the ingest accepts 10 or 20.
  - All three versions age: by seasons 16–20 the minute-weighted mean age is 28.6 / 29.7 / 29.6 (NBA 27.1–27.6), and the 33+ share is .19 / .26 / .27.
  - Draft prospects' rookie-season OVR falls the same way in every version: 44.1 → 37.3, 43.4 → 36.2 and 43.9 → 37.1. Rookie ratings are fixed by the frozen generator and the shared pre-draft path, so the driver is outside Growth. OLD's smaller drift comes from its unrealistically fast veteran collapse.
- **Rookie standing (804 additions).**
  - First-round rookies' OVR is about 50 in all versions.
  - The team's 8th man is OVR 52.2 under Official, 54.1 under OLD and 54.0 under PX8k.
  - Official's NBA-level rookie minutes come with veterans collapsing (vet_stay .27–.31).
  - PX8k's 3-year retention of 1500-minute players is about .06 above post-2010 NBA at 21–32 and slightly below at 33+.
- **Persistence check.** NBA 2-year BPM changes are negatively autocorrelated (−.35 to −.38), and the 4-year sd is 2.1, below PD9U's 2.5 and OLD's 3.4. That gives no evidence for a persistent individual-aging factor, so none is added.
- **15-ability casebook (study 805).**
  - 30 cases × 3 versions × 6 worlds, 524 careers. Read in full: PX8k, at least 2 worlds per player. The rest are scanned.
  - PX8k has 19 / 1 single-year skill drops of 3+ / 5+ before 30, against OLD 295 / 0 and PD9U 635 / 353.
  - Learning is lumpy: about half of skill-years don't move, 37% of seasons at 24–29 are fully quiet, and 21–23 bursts (4+ skills +8) occur at .109 vs OLD .084.
  - Veterans keep their skills while losing athleticism.
  - No skill-direction transitions (Lopez, Giannis, Collins).
