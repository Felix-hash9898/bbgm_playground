# BBGM 2018–2025 Draft Classes V3 candidate — 尚未通过实际模拟验收

## 交付状态
八份候选 JSON 已真实生成，原始文件和 V2 未覆盖。918 人逐条对齐原始 JSON、V2 JSON、V2 审查表并验证全部15项基础属性。实际调整64人69项；不是全部918人重新进行球探研究，也不是完成了正式 V3 的模拟验收。原版→V2→候选 V3 的平均 OVR 为38.8420→41.5316→41.6002。候选修正并未解决 V2 的整体实力上移风险；没有证据证明这一实力变化本身错误，也没有通过机械回调去固定原 OVR 分布。

## 证据与文件
- `draft_classes/`: 8份候选导入 JSON，保留原始玩家、顺序、年龄、年份及非授权字段。
- `changes_v2_to_v3.csv`: 69项实际基础属性改动及每项理由和证据层级。
- `review_decisions.csv`: 额外记录保留原值的筛查决定。
- `derived_field_changes.csv`: 16个当前 POT<OVR 的记录，不人工给定 POT；省略 ratings.pot 和 draft.pot，由游戏导入时自身重算并同步。此路径来自本地源码，未实际导入验证。
- `all_918_audit.csv`: 全量原始、V2、候选V3基础/派生分值，含V2理由和风险标记；`retained_V2_pending_sim` 不代表完成独立球探核验。
- `static_distributions.csv`、`grouped_static_distributions.csv`：按全体、年份、位置、原始OVR区间分布。所有 comp 指标均为公式输出，非实战统计。
- `priority_simulation_cases.csv`: 重点模拟对象，非判定有错名单。
- `evidence_combine.csv`、`evidence_ft.csv`: 体测与罚球筛查；`summary.csv`、`validation.json`（含输入SHA256）；`build_v3.py` 为本次文件生成脚本，依赖原始与V2文件在当前会话原有目录。

真实数据来源：
- NBA season totals: https://github.com/sumitrodatta/bball-reference-datasets/blob/master/Data/Player%20Totals.csv ; SHA b91e7dfacc0877085926400815b3f0c5ce65cda4。以 srID 和 Draft year+1 NBA赛季匹配，812/918，不保证是每个人首个NBA赛季；多队优先汇总行。不是选秀前能力的直接测量。
- Combine: https://github.com/BryanDfor3/nba-draft-combine-command-center/blob/main/data/nba_draft_combine_data.csv ; SHA 1dccfcbda58b3459f4b6f39c48908bcc3814680a；2000–2025体测表，按年份、规范化姓名匹配451人，其中351有弹跳。原始试训发布方为NBA；第三方整理可能存在错误，48个筛查点中47项修改。评分分值不是英寸/秒的固定换算；部分调整属于候选推断，不是已验证最佳值。

## 本地引擎审计
实际读取 playground 中 `src/common/constants.basketball.ts`、`src/worker/core/player/compositeRating.ts`、`ovr.basketball.ts`、`skills.ts`、`fuzzRating.ts`、`augmentPartialPlayer.ts`、`src/worker/api/index.ts`、`src/worker/core/GameSim.basketball/index.ts` 等。基础属性对所有相关 Composite 的线性/截断变换以及三分出手基础非线性分支已复算。实际比赛还包含阵容、防守、协同、角色、随机数、疲劳及设置，不能将这些数当作真实统计。

- dIQ 同时提高 stealing、blocking、defensive rebounding、defense 等并降低 foul 倾向。V2 136人上调至少12；不能用某项大学抢断或盖帽直接证明所有联动改善合理。
- Pss 同时提高 passing（影响球队组织及助攻者权重）、提高 turnovers composite 的个体分配权重；oIQ 在 turnovers 中为负。队伍失误事件概率与传球/控球另有关联，不能将Pss上调直接解释成个人失误减少。111人Pss上调至少12；172人两项及以上dIQ/Pss/Drb/oIQ同时上调至少8。须分开测试球队失误率和个人失误分配。
- 三分 Composite=(TP+0.1*oIQ)/110。基础出手分支在.35/.45及.55附近存在斜率变化，242人跨至少一个拐点。平均基础分支概率22.27%→24.11%→24.11%，不等于实际联盟三分率。实际还包括末节条件、倾向设置等。命中率基础项也同步变化。
- 两分类型互相竞争：mid=(FG−0.5*oIQ+0.2*Str)/70，经截断。FG下降和oIQ上调会叠加削弱mid。14人同时大幅降低Ins、FG，需重点验证主攻手。Dnk参与篮下、使用率、造犯规等，并非纯扣篮指标。Hgt在篮下及盖帽中权重较大，不能多重补偿。
- 罚球默认公式 clip(0.45+0.006*FT,0,.95)。20个跨赛季大偏差，9项调整，11项因同期证据不足或后来技术变化保留；真实赛季罚球不等于选秀时属性。
- OVR按本地分段公式复算，Skills按fuzz及本地cutoff同步，只改实际基础属性有改动的记录。位置保留（有值时导入保留，不擅自重分类）。未重算正常 POT；POT低于OVR时，augmentPartialPlayer会重算ratings.pot，而现有draft.pot不自动覆盖，因此候选省略二者让游戏自身处理。此处理尚未经原生schema及导入测试，不应在唯一正式存档上直接测试。

## 实际模拟限制与必须通过的 gate
本次未执行原版/V2/V3三组 GameSim 对照，也未执行长期模拟；没有任何实战Pace、ORtg、TS、Usage、球员产出或FA价格结果可报告。原因：本地Mac playground连接可读源码和既有测试，处于 handoff-only 写入模式，当前无运行中的local executor；会话生成的JSON文件与本地引擎位于不同环境。无法将三臂输入交给现有测试入口，也不能在容器下载完整工程并执行依赖。已有历史研究的模拟不能视作本次三组输入的验证。现有 `aging_arms.test.ts` 确实调用GameSim，但它从本地gzip存档读取且会强制 realPlayerDeterminism=0，不能直接当作符合用户当前存档设置的实验。`full_league.test.ts` 与实际长期演进相关；其输入和配置需针对这八届类文件重新建立。

正式验收需从同一现有联盟存档复制三臂，在各届选秀阶段注入对应原版/V2/候选V3；确认选秀名单、真实球员成长设置、是否提前生成年龄、POT重算及选秀顺序一致，固定种子/初始阵容/联盟配置。首先用固定阵容、对手和可比随机流做新秀受控比赛测试，再用真实选秀、轮换、签约、成长、自由市场逻辑运行多种子8届连续导入及后续数年；区分同一seed内政策反馈导致的分支变化，不误称相同seed必然每次随机调用完全相同。所有指定比赛统计、联盟分布、轮换和市场指标需真实输出，并据此迭代候选。尤其注意：平均OVR较原版高2.76，低实力球员增幅偏大、dIQ/Pss等联动上移仍基本保留；是否回调、回调哪些球员需要数据支持。目前候选不可冠以已验证V3。