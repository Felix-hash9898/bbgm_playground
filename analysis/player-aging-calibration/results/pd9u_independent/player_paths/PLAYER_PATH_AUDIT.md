# PD9U 球员成长与职业生涯独立审计

**长期经营验收未通过。暂缓用 PD9U 替换 Playground OLD。** 与 PD9 相比，PD9U 的额外技术波动确实让一些球员发展出持续数年的不同打法。24–27 岁本该逐渐好判断的技术也更容易突然改写，28 岁一到，同类变动骤减。多数大幅技术下滑保持了两年以上，部分直接改变球权和出手。老将另有一项早在 PD9 可见的偏差，足量出手下的多年罚球下跌过于常见。

逐人记录共 **30 份**。每份保留两枚种子下的 PD9U 和 OLD 逐季 15 项评分、伤病和比赛明细，并对照同人的 NBA 生涯记录。两份还附上自然开档的 PD9／PD9U。全样本筛查和原先关于新秀轮换、三分职责及年龄结构的报告均可独立查看。 [逐人记录](cases/INDEX.md) · [全球员筛查表](tables/career_screen_index.csv) · [原审计](../AUDIT.md) · [原初判](../INDEPENDENT_FINDINGS.md)

![技术波动的年龄断点、四年中投成长和老将罚球下跌发生率](personal_growth_findings.png)

## 样本与判断口径

沿用云端封存运行 47738518202。2011、2016、2018 各有两枚配对种子，OLD 与 PD9U 各十季。同一对共用开档名单、评分和首届选秀输入，历史评分收敛设为零。另核对三份候选自然开档探针和 24 份既有研发存档（12 对 PD9／PD9U）。核验源文件和存档校验和后，将独立运行的 **89,881 次**季前 Growth 前后向量全部与原存档逐人对上。研发归档用于判断 U 相对 PD9 的增量，变化从合格相邻年评分恢复。两种开档条件分别读数。 [运行档案](https://github.com/Felix-hash9898/bbgm_playground/actions/runs/47738518202) · [来源收据](tables/provenance.json) · [档案覆盖表](tables/coverage.csv)

| 独立运行 | 有直接 Growth 的球员轨迹 | 在窗口内但无 Growth | 直接 Growth 次数 | 有成长但从未上场 |
| --- | ---: | ---: | ---: | ---: |
| PD9U | 9,370 | 156 | 45,363 | 2,020 |
| OLD | 9,360 | 164 | 44,518 | 1,723 |

一条轨迹是一名球员在一次开档和种子中的记录。同一真实姓名可跨世界出现。全体 18,730 条成长轨迹纳入筛查，包括合成球员。按入场 OVR 分层，PD9U 从 `<40` 到 `70+` 依次有 4,232、3,104、1,606、394、34 条；逐项分析继续按其当年原始单项值与出场量分层。直接记录覆盖 19–44 岁，更早的记录为选秀前基线。每组另保留 2,690 条未入场的未来新秀记录和 832 条历史记录，筛查表标明是否进过窗口。完整路径以每次模拟可见的生涯为限，最后一次季前评分可领先比赛一年。 [全员入场索引](tables/all_player_index.csv) · [逐年原始能力与比赛](tables/native_player_years.parquet)

赛季记结束年，年龄用赛季年减出生年，与引擎取值一致。评分分析按年龄、入场水平、发展前单项评分、场上位置和分钟分组。连续 3、4、5 次纯 Growth 要求上次评分精确带入下一次，排除有永久伤病扣分的桥接。能满足四步条件的球员逐项列出最佳、最差净变化、起点年龄和持续方向。伤病代理较低指相邻赛季的各次伤病预计缺阵总和均低于 20 场，开季伤病低于 10 场，且无永久扣分。预计缺阵可以跨赛季，和最终实际缺阵的场次口径不同。 [逐龄逐项](tables/annual_each_age.csv) · [绝对单项分层](tables/annual_age_and_ability.csv) · [入场水平和出场分层](tables/annual_age_and_career.csv) · [位置分层](tables/annual_age_and_position.csv) · [逐人四步筛查](tables/individual_four_year_skills.parquet)

出场样本用两个各两季的区间，起始年份为 `t`，比较 `t–t+1` 和 `t+3–t+4`，去除联盟同年均值变化。多期窗口可重叠，用于描述现有档案的发生率。真实同人可以跨期开档，归档结论还检查了配对单元间的重复性。案例覆盖典型发展、持续掉分及极端值，有些案例保留零场或少场路径。 [多期路径](tables/native_ability_windows.csv) · [比赛样本](tables/native_four_year_playing_paths.csv)

## 15 项能力的逐人判断

各年龄带列出 PD9U 的平均单次纯 Growth 分数，帮助定位生涯阶段。右栏用连续个体轨迹、能力关系和实战辨别用途。各项在所有实际年龄与初始能力层都有筛查；样本在特别高龄和极低、极高分处较少。 [逐项评级轨迹](tables/native_screened_years.parquet) · [四年按能力和分钟](tables/four_year_by_skill_tier.csv) · [105 对能力的多期关系](tables/native_multiyear_ability_correlations.csv)

| 评分 | 21–23 | 24–27 | 32–35 | 生涯中的实战含义 |
| --- | ---: | ---: | ---: | --- |
| `hgt` 有效身高 | 0.00 | 0.00 | 0.00 | 16 次增加全部在 20–21 岁，所有直接记录都通过 21 岁以后恒定的边界复核。成年人篮板或护筐变化还需看力量、弹跳与判断。 |
| `stre` 力量 | +2.49 | +1.00 | −0.31 | 多年增加的年轻力量可与慢速并存。Bonga 和 Jokić 加强对抗的同时发展出截然不同的进攻职责。Duncan 晚期仍能保留力量。 |
| `spd` 速度 | +0.50 | +0.30 | −1.60 | 年轻人多数稳定或缓慢变快，老将可以在掉速度后靠其他技能留场。27 岁及以下速度和弹跳同年各掉至少 3 分的纯 Growth，PD9U 为 6/27,384，OLD 为 2,630/27,431。 |
| `jmp` 弹跳 | +0.50 | +0.26 | −1.00 | 与速度的四年变化在巅峰仍有关联（`r=0.46`）。弹跳下滑和终结强弱需分开读，GameSim 的普通篮下命中直接读 `dnk` 与身高等组合。 |
| `endu` 体能 | +2.96 | +0.76 | −2.08 | 入行几年显著增加，老年降得比许多技术快。Duncan 的两条路显示同龄也可有不同退化幅度。Carter 开档便为零，他的退出归到开档及后续选人，评分时间线里没有 Growth。 |
| `ins` 低位 | +1.74 | +0.73 | −0.32 | 终结型前锋的差异具有岗位意义。巅峰 Adams 的低位 51→41→50 属于已验证的高幅往返。`ins` 也是使用率里单项权重最大的输入。 |
| `dnk` 篮下终结 | +1.44 | +0.44 | −0.74 | 与低位中期并行（四年 `r=0.54`），仍可有独立起落。单项在比赛里的权重小于有效身高，常见影响经过篮下选择、造犯规与队内职责传导。 |
| `ft` 罚球 | +1.72 | +0.98 | −0.85 | 年轻增长合理，也允许个别跳跃。老将的持续下跌能以大量罚球独立检验，退化过深的例子见 Pierce、Griffin。 |
| `fg` 中投 | +1.89 | +0.81 | −0.36 | Washington 多年保住了进步，LeVert 和 Aminu 出现明显回摆，Giannis 出现持续掉分和出手变化。巅峰期发生率足够高，影响对球员下一季职责的判断。 |
| `tp` 三分 | +2.73 | +0.61 | −1.47 | 成年晚期是下行最明显的纯技术之一。Korver 有保住评分仍失去岗位的路线，Lopez 有未获得新空间技能的路线。原审计确认引擎本身的出手映射也限制打法。 |
| `oiq` 进攻 IQ | +1.38 | +0.49 | −0.90 | 可形成 Jokić 的持续处理球进步，也可在力量与速度稳定时决定边缘球员能否留下。数值牵涉选球、组织和使用率，不能从投篮或总评单项反推。 |
| `diq` 防守 IQ | +0.98 | +0.31 | −0.27 | 长期保持判断的路线存在，Brewer、Ariza 在更慢时仍有防守用途。Duncan 的两条路晚期下滑，实战封盖或抄截不足以独立诊断判断力衰退。 |
| `drb` 运球 | +1.39 | +0.60 | −0.55 | Brunson 的运球与投射互补成为主攻手。速度等权参与运球组合；只改 `drb` 时实战球权反应较弱，不能用助攻变化单独判运球异常。 |
| `pss` 传球 | +1.41 | +0.50 | −0.51 | Bonga 和 Nash 的部分路线把组织保留到更晚，也有年轻选手停滞。真实和模拟的助攻都受用球及队友影响。 |
| `reb` 篮板 | +0.68 | +0.11 | −0.46 | 晚期可凭身高、力量、预判维持卡位。Duncan 的篮板比耐力稳定。攻防篮板和可争抢机会须分别判断。 |

从 24–27 岁开始的四年内，扣篮和低位的个体同向关系约 0.54，中投和三分约 0.38，传球和运球约 0.07，双 IQ 约 0.06。OLD 中这四对都约 0.9。PD9U 能让部分专才变得更突出，也容许两项近邻能力往不同方向走。其幅度是否可信要看多年结果，例如 Brunson 长出互补技术、Collins 在两个世界分别靠低位终结和中投，而同样一季的高幅反向移动要另查。年龄研究支持身体、技术和岗位有不同峰值，不能从总体产出的峰值推导这 15 项的真实联合分布。 [纵向 NBA 生涯研究](https://link.springer.com/article/10.3758/s13428-018-1183-8) · [NBA 年龄与运动／技术表现](https://pubmed.ncbi.nlm.nih.gov/32847370/) · [篮球中的年龄技能补偿](https://doi.org/10.1111/evo.12375)

## U 增加了能持续的打法差异

冻结参数唯一作用于实际 Growth 的差别，是 `ins/dnk/fg/drb` 在 27 岁及以下的年度标准差乘以 1.5。比较了同一份引擎源文件、初入联盟配置和选秀生成源。年龄均值、同年相关结构与教练系数相同，PD9U 的 `kappa` 全为 0。每年重新抽样后，结果永久加入评分。几次随机变化积累到同向时，便能产生长久的能力差。 [PD9 参数](https://github.com/Felix-hash9898/bbgm_playground/blob/a95cfd740b4f01407317c0600273b347b4a9905f/analysis/player-aging-calibration/cloud/pd/PD9.json) · [PD9U 参数](https://github.com/Felix-hash9898/bbgm_playground/blob/a95cfd740b4f01407317c0600273b347b4a9905f/analysis/player-aging-calibration/cloud/pd/PD9U.json) · [Growth 实现](https://github.com/Felix-hash9898/bbgm_playground/blob/a95cfd740b4f01407317c0600273b347b4a9905f/analysis/player-aging-calibration/cloud/pd/developSeason.pd.basketball.ts#L67-L97)

研发归档中，从 21–23 岁开始的四次连续 Growth，能力净变化标准差在低位由 6.69 到 9.91，篮下终结 6.05 到 8.99，中投 7.08 到 10.40，运球 4.91 到 7.28。24–27 岁开始的中投四步净升至少 10 分由 **15.0% 到 22.4%**，净降至少 10 分由 **4.8% 到 9.7%**。净升 10 分且至少三个年份同向的比例也由 **13.6% 到 18.6%**。独立运行的追踪同样显示，24–27 岁中投单次增加至少 8 分后，1,131 次具备两年连续记录，85.0% 两年后仍留下原涨幅至少一半。 [研发四年窗口](tables/historical_ability_windows.csv) · [独立事件跟踪](tables/episode_followthrough.csv)

这些变化进入了比赛。在 21–23 岁起步且两段各季达到 500 分钟的球员中，PD9U 扩大的主要是使用进攻回合与出手构成的个人差别。每 36 分钟终结回合估计量为 `FGA + 0.44 × FTA + TOV` 后折算；下表比较同人近四年变化的样本标准差。三项 12 个归档配对均扩大，且仍低于真实 NBA 样本。助攻和整体真实命中率没有同样一致的改善。 [研发比赛路径](tables/historical_four_year_playing_paths.csv) · [配对结果](tables/historical_four_year_playing_by_cell.csv) · [NBA 比赛窗口](tables/native_four_year_playing_paths.csv)

| 同一球员两段比赛表现的变化量 | PD9 | PD9U | NBA 2011–2025 |
| --- | ---: | ---: | ---: |
| 每 36 分钟终结回合 | 1.75 | 2.27 | 2.92 |
| 每 36 分钟中投次数 | 0.78 | 1.02 | 1.40 |
| 每 36 分钟罚球次数 | 0.62 | 0.73 | 1.16 |
| 每 36 分钟助攻 | 1.09 | 1.11 | 0.96 |

对 GM 而言，Brunson 和 Jokić 的成长能读出培养成果。Brunson 一条路长期保住运球与投射并成为主攻手，另一条路有传球和速度，投篮能力的下跌削弱了他的轮换竞争力。Anigbogu 的一条路进轮换，另一条路只长出终结，体能与防守短板使正面成长转化受限。Foster 与 Papagiannis 的评级证明同样的随机变化也落在零机会或很少机会的人身上。GM 可以接受新秀失败。到手的技能仍须与球员剩余能力和持续实绩一起估价。 [Brunson](cases/2018-brunsja01.md) · [Jokić](cases/2016-jokicni01.md) · [Anigbogu](cases/2016-anigbik01.md) · [Foster](cases/2018-fostemi02.md) · [Papagiannis](cases/2011-papagge01.md)

## P1　巅峰期技术重估过于频繁，28 岁出现统一断点

**影响默认长期游玩，机制归属已确认。** 独立档案过滤长期伤病代理和永久评分扣分后，27 岁有 1,192/3,561（33.5%）至少一项低位、终结、中投或运球同年升降至少 8 分，到 28 岁是 142/2,331（6.1%）。24 至 27 岁每年都在 32.9%–34.8%。研发配对的 PD9U 是 34.3%→6.4%，PD9 是 7.1%→6.3%，12 个配对均见到 U 的降幅更大。公式在 27 与 28 岁相邻节点切换标准差，同一变化适用于不同球队、角色和技术水平。 [独立逐龄事件](tables/native_technical_by_age.csv) · [研发逐龄事件](tables/historical_technical_by_age.csv) · [研发配对逐龄事件](tables/historical_technical_age_by_cell.csv)

独立档案 24–27 岁的中投，当年原始评级 0–19 的大变动率 13.7%（249 次），80–100 的为 15.4%（306 次），中间三档为 15.2%–16.0%。完整窗口始终零分钟的人也有 15.5%，最高分钟达 1,500 的约 15.5%。在四步中投净变动至少 10 分的研发窗口里，某一年独占净变化至少七成的比例由 16.6%（465/2,799）增到 30.0%（1,366/4,547）。永久性本身因此不够判作有说服力的成长。 [评级分层](tables/annual_age_and_ability.csv) · [出场分层](tables/annual_age_and_career.csv) · [多年变化构成](tables/historical_ability_windows.csv)

同队连续三季各至少 750 分钟、无永久扣分且伤病代理较低的严格子集，PD9U 有 **12/1,103** 次低位先变至少 8 分、隔年反向再变至少 8 分。要求三季每季至少 100 中投后，`fg` 有 **4/604** 次。OLD 分别为 0/1,140、0/470。阈值下的稀有往返是很清楚的个例，下行长期保持的代价更广。24–27 岁中投一次掉至少 8 分后，580 次可继续观察两年，其中 **70.3%** 两年后仍承受至少一半损失，14.3% 完全追回。Adams 和 LeVert 的年龄、球队、评分带入和回合得到交叉验证。Giannis 的 27 岁中投 54→38 和 158→53 次出手随后仍处低位，彼时每 36 分钟得分 25.3→20.2。 [Adams](cases/2018-adamsst01.md) · [LeVert](cases/2016-leverca01.md) · [Giannis](cases/2018-antetgi01.md) · [严格往返计数](tables/healthy_same_team_reversal_counts.csv) · [往返逐人明细](tables/healthy_same_team_reversals.csv) · [两年后留存率](tables/episode_followthrough.csv)

GameSim 放大了部分单项变化。中投组合给 `fg` 权重 1，力量 0.2、进攻 IQ −0.5；在未触边、其他评分不变时，`fg` 加 10 分使中投基础命中概率高约 4.6 个百分点，同时可影响选投。独立档案 24–27 岁同队、较少伤病且相邻季各有至少 100 次中投，`fg` 升至少 8 分的 134 次平均命中率上升 **3.6 个百分点**；下跌的 38 次平均下降 **4.1 个百分点**。同年龄的低位大变动更多对应低位次数，篮下评分的命中变化较小，运球的球权响应也较弱。两段同队比赛的中投组合和中投命中率变化 `r=0.44`，使用率组合与终结回合变化 `r=0.77`。 [组合权重](../../../../../src/common/constants.basketball.ts#L36) · [引擎出手与命中](../../../../../src/worker/core/GameSim.basketball/index.ts#L2668) · [同队赛果](tables/healthy_large_move_game_links.csv) · [多年赛果](tables/native_player_skill_links.csv)

现实也会有技术突进。Drummond 的罚球从 38.6% 到 60.5%，后续仍留住相当部分。Lopez 在 29 岁把三分出手从 14 次增到 387 次。模拟里的 Washington 也有比赛支撑的持续中投升级。对于球队正在选人或安排未来角色，最难接受的是在身体和用法已相对确定时，一次季前打分大幅改写已有的能力预期，而这种风险集中在 28 岁前。 [Drummond 技术报道](https://www.nba.com/news/andre-drummond-improved-free-throw-shooting-giving-detroit-pistons-big-edge) · [Lopez 转型报道](https://www.nba.com/nets/news/2016/12/22/reaching-new-heights) · [Washington](cases/2016-washipj01.md)

## P2　老将罚球手感的持续下行过多

**独立确认的多年表现偏差，PD9 已有。** 两段各至少 250 次罚球，用联盟趋势校正。29–31 岁出发的 PD9U 样本里 **23.4%** 下跌至少 5 个百分点，OLD **11.0%**，NBA **12.1%**。32–34 岁分别为 **24.9%、8.9%、9.4%**。限于较近的 NBA（起始赛季 2011 年起）为 11.9% 和 17.0%，后一年龄带只有 47 个窗口。至少 400 次仍有同方向，PD9U 分别 22.1% 和 27.7%，OLD 6.9% 和 7.1%，NBA 10.9% 和 5.9%。这些是窗口发生率。 [老将罚球分层](tables/native_veteran_free_throw_path.csv) · [个人罚球时间段](tables/native_individual_multi_year_free_throw.csv)

剔除五年内有永久扣分的模拟路径后，两年龄段 PD9U 仍有 22.9%（730 个窗口）和 25.6%（215），OLD 为 11.2%（508）和 9.2%（174）。独立用窗口前一年至少 100 次罚球定起点，29–31 岁、原本命中高于 84% 的 PD9U 下跌比例仍有 22.6%（137），OLD 为 11.7%（94），NBA 为 4.8%（84）。进一步剔除曾预计缺阵达 20 场的五年窗口，PD9U 的两个年龄带分别只剩 46 和 16 个窗口，旧归档的严格子组结果也有来回。因此可以把大尾部与评分机制联系起来，较难精确估计各伤病层的差距。研发归档的 PD9 与 PD9U 在 32–34 岁全样本为 24.6% 和 24.9%，罚球参数一致。 [研发罚球对照](tables/historical_veteran_free_throw_path.csv) · [独立前一年手感分层](tables/native_vet_ft_by_independent_baseline.csv)

在 201111 的 Pierce 身上，35–36 岁 504/575（87.7%）到 38–39 岁 379/498（76.1%），期间甚至没有永久伤病扣分。罚球评分均值下去 12 点，期间还有稳定的出场和组织。201829 的 Griffin 同队两段从 563/784（71.8%）到 344/555（62.0%），评分均值差 16 点，组织、低位仍有价值。这类变化会影响该给老核心留怎样的岗位。罚球引擎只用 `ft` 这一项技术评分，其他因素固定且未触及上限时每点评分约 0.6 个百分点。年轻罚球的单次变动和整体命中波动仍可处在合理范围，所以这项判定针对持续下行的尾部。 [Pierce](cases/2011-piercpa01.md) · [Griffin](cases/2018-griffbl01.md) · [罚球源文件](../../../../../src/worker/core/GameSim.basketball/index.ts#L3434) · [同队罚球联动](tables/healthy_large_move_game_links.csv)

## 其他现象的归属与证据边界

- Leonard 的两条路均保住防守与分钟，得分责任明显分开。Duncan 与 Nash 在运动能力下降后仍有内线或组织用途。Brewer 在个别队伍有后期价值后退出。这些个案体现了能力关联减弱后允许更多发展方向的优点。 [Leonard](cases/2011-leonaka01.md) · [Duncan](cases/2011-duncati01.md) · [Nash](cases/2011-nashst01.md) · [Brewer](cases/2018-breweco01.md)
- Carter 开档体能为零、零次现役 Growth，两条 PD9U 路径分别只打约 5 和 0 分钟。真实后面仍有赛季出勤。此例归属开档基础、轮换与退役。严重伤病另写评分行，已在记录中用箭头和缺阵列标记。Isaac 的分钟反弹、当季伤病和季前扣篮升降就是三种不同证据。 [Carter](cases/2018-cartevi01.md) · [Isaac](cases/2018-isaacjo01.md) · [源码与用途](../SOURCE_MAP.md)
- NBA 投篮区域有缺年，尤其低位无法从真实常规赛分区精确重建。中投双段各 200 投后，扣除近似抽样误差的变动在 24–27 岁 PD9U 约 2.8 个百分点、NBA 约 1.9，两数涵盖出手质量及角色。组织、防守意识、速度等也有球队与代理指标的限制。老将投射补偿和双 IQ 的年龄趋势属于证据较弱的观察项。 [比赛面板](tables/nba_player_years.parquet) · [回合与出手门槛](tables/native_four_year_playing_paths.csv)

PD9U 的正面长期差异是可用的。眼下两个优先问题会落到同一个 GM 决策上，巅峰球员下一年的技术预期难以定价，给老将保留的定点手感也更容易丢失。原审计已记录的机会与空间角色问题仍计入结论，球员级审计给出了独立的暂缓依据。 [原审计](../AUDIT.md)

## 本地复算

使用已有的 Python 3、NumPy、pandas、PyArrow。Git 目录需要包含 OLD `fb38275a0`、候选 `a95cfd740` 和第一次独立审计 `2ccd58547` 的对象。`build_paths.py` 只读封存比赛及 NBA 面板，`--out` 默认为本页旁的 `tables`。个案判断手工录入，逐季表由对应档案重建。更多封存运行信息见 [独立运行复现说明](../REPRODUCE.md)。

```bash
audit='analysis/player-aging-calibration/results/pd9u_independent/player_paths'
ref='/private/tmp/bbgm-pd9u-independent-20261207'
python "$audit/build_paths.py" --git "$ref"
python "$audit/screen_paths.py" --git "$ref"
python "$audit/basketball_evidence.py" --git "$ref"
python "$audit/casebook.py"
Rscript "$audit/plot_findings.R" "$audit"
```
