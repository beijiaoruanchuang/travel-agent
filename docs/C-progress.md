# 途拾记 · C 开发计划与交接

## 基线与协作

首次 fetch 后本地 feature/route-creative 干净，与 origin 同名分支、develop、feature/client、feature/memory-agent、feature/video 均为 6ac4600，Python 3.12.0 基线 6 项通过。main 0c17ca1 含 B 的 Agent API v1。rxr 34a7915 另有串行化、无图经历、公开稿移除证据图和 guide 类型检查。只读核对，不合并。待负责人同步 develop 后，复查 creative/__init__.py、重跑全套和跨模块测试。PR 指向 develop。仓库缺 v6 引用的 22 项验收文件，独立样例单独计数。

## 设计与实施顺序

调研 HTML 的能力表是调研判断。照片重建、偏好和规划已有重合。我们要演示一次纠正能改变下一次行动，同时保留真实经历和已有作品。把意图、已发生、愿意分享分开。订单不证明到访，临时跳过不证明讨厌，换片不改变旅行偏好。

1. **P0-3 离线验证**。与 A、B 评审增量 route-v1。B 的 suggest/revisePlan 仅给提案，保留 candidateId 和来源引用，为每次停靠单独分配 stopId。A 提供当前站、时间、顺序、锁与行程版本。C 通过可替换的路段查询器，按实际出发时间逐段递推，展示到达、等待、最紧约束和费用缺口。缺段断开。先枚举单站跳过，最多 O(n²) 次查询，仅用于小样例。首屏只给一个消除冲突的选项、代价和余量，可保持原计划。用版本校验、幂等重试、撤销后仍排队验证。A 决定服务或原生适配并负责事务，不能把 Python 测试当作手机能力。
2. **P0-3 实地**。与 A、D 确认能实勘的连续街区。整理 12–20 条地点与玩法，记录坐标系、适用时间、费用区间、来源、核验人和日期、授权范围。高德授权与坐标核验后再接真实查询，按起终点、方式、出发时间隔离结果，许可内缓存。按预约切段，拖动、替换或插入后重算下游，对比新增交通，复查跨日与拒权手动选站。真机逐段与地图对照，记录失败与延迟。现场只展示本人收藏中与当前站及时段匹配的一个动作。
3. **P0-5 贯穿验证**。B 提供当前用途、同行、授权范围内仍有效的证据与偏好。先排除硬冲突，再按本次明确目标、未完成愿望、确认的情境偏好、绕路、资料完整度排序。固定候选比较纠正前、纠正后、撤销和换同行。窗光证据只支持摄影条件。若两种解释首选相同就免问，改变选择才问一句。记录首稿追问数、无关变化和用户实际采纳。仅展示过的候选可反馈给 B。
4. **P0-4 创作**。基于 B 的 Work schema 2 和确认经历，按事件去重选图，先做封面、单图引语、双图、结尾，按素材缩到 2–6 页。用归一化矩形、素材和经历 ID、版式版本及锁与 A 共用预览。测试替图、裁切、缺图、长文、重开、真实文件解码。朋友清单重新从 visited 且 share 严格为 true 投影 place、tip，保留无图经历。撤权或事实变更阻断旧稿，分享前重建并预览。A 负责系统分享，D 只接收脱敏演示画面。

风险与取舍：不要把锁定等同固定数组下标，跳过前站可使车站下标变化，但不能改其约束。避免为赶时间默认牺牲本次核心目的，接入意图前只做可拒绝的提案。不要要求用户先填完整资料，起点只在查路时需要，未知费用不作零元。

## 第一轮结果 · feature/route-creative · b045181

已本地提交路线实现，无后台任务，未推送。仓库根运行：

~~~powershell
python -m unittest discover -s tests -v
python -m routes.demo
~~~

Python 3.12.0 全部 19 项通过，原有 6 项，新增查询 2、计划 6、重排 4、完整 JSON 回归 1。git diff --cached --check 通过。见 [协议](../contracts/route-v1.md)、[输入](../test-fixtures/route-delay.json)、[输出](../test-fixtures/route-delay.expected.json)。实现位于 routes/providers.py、planner.py、replan.py、demo.py，测试在 tests/test_providers.py、test_routes.py、test_replan.py、test_route_demo.py。

|合成步骤|版本|含缓冲|余量|复核|
|---|---|---|---|---|
|原顺序|0|17:20|10|预计到站 17:10，C 开放与费用未知|
|排队 40 分钟|1|18:00|−30|原顺序不变|
|提案后采纳跳过 C|2|16:45|45|重复采纳返回原回执|
|撤销|3|18:00|−30|保留排队，另测更新到 50 后撤销仍为 50|

已覆盖锁定、预约、跨日、同名不同 ID、拒权、缺段、超时、未知费用、版本冲突及篡改。单次仅试跳过一站，未做替换和真实交通。固定表不随时间变化，整份提案比较只适合确定性查询。不能将最宽裕等同于用户最想保留的方案。下一步先用固定候选做窗光纠正对照并加入核心目的保护，再接授权街区与真实路段。与 A、B 复核行程版本、锁、意图和查询快照有效期。Android debug 自动包含 test-fixtures，MainActivity 仍只读 trip.json。未改 Android，未构建 APK、未跑真机、未联调 B、未验收创作或真实地图，P0-3/4/5 保持未通过。

## 第二轮 · feature/route-creative · 79b27a2

已 fetch，远端分支与首轮一致。Python 3.12.0 执行 python -m unittest discover -s tests -v，30/30 通过（原 19，推荐与传递 7，目的保护 4）。python -m routes.recommend 输出固定候选对照。无后台任务，未推送。

[合成输入](../test-fixtures/route-memory.json) 经 [推荐](../routes/recommend.py) 首选书店（绕路 4 分钟），确认窗光后变为长廊（9 分钟），停用偏好或换父母同行恢复书店。首选书店源于绕路短，未推断喜爱书店。[改道](../routes/replan.py) 保留唯一必做站，另一站也能满足才可跳过。见 [增量协议](../contracts/route-v1.md)、tests/test_recommend.py、tests/test_required_intents.py。

本轮输入为人工结构化快照，撤销通过停用快照模拟。尚未调用 B 的纠正和撤销、未接 A 的事务或真机。P0-3/4/5 仍未整体验收。下一步与 B 对齐绑定版本、意图覆盖与撤销，与 A 对齐候选插入和地图授权。优先把 detour 与 constraints 改为前后两次路线计算所得，验证绕路和时间窗，确定实勘街区并建立有来源的体验库。测试中首次多站算例删除次要站后仍超时，已修正合成时间以覆盖两种选择。

## 第三轮 · feature/route-creative · cbe5dde

fetch 后远端不变。python -m unittest discover -s tests -v 通过 43/43，新增 tests/test_placement.py 9 项和 tests/test_amap.py 4 项。python -m routes.placement 输出 [候选样例](../test-fixtures/route-placement.json) 的 JSON。35 分钟直达，书店和长廊各停 20 分钟，交通分别新增 4 和 9 分钟，含缓冲余 21 和 16 分钟。确认窗光后选择长廊。均为合成。见 routes/placement.py、routes/replan.py、routes/amap.py 和 contracts/route-v1.md。

完成插入、替换、固定快照采纳撤销。当前进程未发现高德密钥，仅模拟 HTTP 响应，未发起真实路线请求。未跑 APK、实勘、跨端联调，P0-3 仍未通过。无后台任务，未推送。下一步确认实勘街区，核验 12–20 项地点体验来源，使用获授权的 Web 服务 Key 和坐标逐段实测。真实服务接入前需限制请求数量并与 A 对齐快照有效期、重新确认与事务。保留此前 5 项仅换行符差异。

## 第四轮 · 北京 · feature/route-creative · 8efff5e

用户选北京，C 暂选什刹海—钟鼓楼。fetch 后远端不变。routes/beijing.json 收录 12 个公开资料候选，7 个来源，未实勘。routes/experiences.py 支持资料检索与本人分时收藏找回。python -X utf8 -m routes.experiences 返回广福观和四项待核信息。python -m unittest discover -s tests -v 通过 50/50，新增 tests/test_experiences.py 7 项。收藏为合成测试，未接 B 或 A。未跑 APK、真实地图或现场验证，P0-3 保持未通过。无后台任务，未推送，原 5 项换行符差异保留。

下一步按 [北京实勘单](C-beijing.md) 先核对烟袋斜街、广福观、银锭桥入口及重复停留问题，再用授权坐标与高德 Web 服务密钥做逐段对照。与 A、B 复核收藏授权刷新、手动选站和提示忽略。

## 第五轮 · 北京高德首次联调 · feature/route-creative

2026-12-23 北京时间 10:38。python -X utf8 -m routes.check_beijing 真实请求高德 v5 地点检索与步行路径，三处西城区 POI 匹配，两段均成功。首次检索烟袋斜街存在道路名与特色商业街两项，按商业街筛选。商业街标记点至广福观仅 9 米，不能代替街口距离或计两次完整停留。广福观至银锭桥 157 米。模块按段向上取整为 1、3 分钟。仅为地图估算，未现场计时。未存坐标、原始响应或密钥。入口支持隐藏输入或进程环境 AMAP_WEB_KEY。聊天中提供的 Key 建议轮换，后续使用新 Key。

python -m unittest discover -s tests -v 离线 52/52，含 tests/test_check_beijing.py 两项回归。无后台任务，未推送。下一步确认实际集合入口、验证步行与停留时间，再接 A 的地图和版本事务。P0-3 未整体验收。

## 第六轮 · feature/route-creative · 860ebc5

远端无变化。2026-12-23 14:47 北京时间真实调用 python -X utf8 -m routes.check_beijing --preview，12/12 匹配，5 段步行成功。万宁桥至银锭桥直达 7 分钟。固定题字目标，广福观 9 分钟，模拟确认文创后改为荷花市场 25 分钟。按 60 分钟窗口、15 分钟停留、零排队、10 分钟缓冲，分别余 26、10 分钟。开放、费用、实际入口未核实。随后添加 JSON 输出分流、差值字段和绕路上限，仅离线回归。python -m unittest discover -s tests -v 通过 59/59。见 [北京说明](C-beijing.md)、routes/beijing_preview.py 和 tests/test_beijing_preview.py。

无后台任务，未推送，保留原换行符差异。未实勘、未接 B 实际偏好和 A 真机，未构建 APK。P0-3 未整体验收。下一步核实入口与现场可用性，推进私人小册和朋友攻略。切勿把合成偏好当作真实用户验证。

## 第七轮 · 城市检索 · feature/route-creative · 1e5c093

python -X utf8 -m routes.place_search 北京市 书店 --size 25 --summary 实查首屏 25 项，今日及周营业时间和评分各 25 个非空字段，人均消费 0 个非空字段。无持久化。python -m unittest discover -s tests -v 离线 63/63。见 [地点扩展方案](C-place-sources.md)。当前仅高德按需搜索，12 项体验库仍独立。下一步把候选消歧、证据核验和少量路线试算串起来。未接 Google、网页搜索 API、图谱或 Android。未推送，无后台任务。原 6 项仅换行差异保留。

## 第八轮 · 动态步行 · feature/route-creative · 6b9c0ff

fetch 后远端无变化。python -X utf8 -m routes.city_walk 于 2026-12-23 北京时间 15:48 实查，两个关键词共 50 条原始结果，入围 4 个，17 次有向步行请求，比较 12 种顺序。万宁桥至银锭桥直达估算 7 分钟，经咖啡馆和书店共 10 分钟。演示输入为 90 分钟、每站 20 分钟、排队 0、缓冲 10 分钟、最多绕路 35 分钟，计缓冲余 30 分钟。未用真实个人偏好。实查后加同日单段营业时间约束，仅离线验证。python -m unittest discover -s tests -v 通过 73/73。见 [接口和局限](C-place-sources.md)、routes/city_walk.py、tests/test_city_walk.py。

未接 A 真机、B 实际偏好、网页搜索或知识图谱，未实勘、无后台任务、未推送。P0-3 尚未整体验收。原有六项换行差异保留。下一步处理移动端延迟、引入分店级体验证据和来源时效复核。

## 第九轮 · 分店体验证据 · feature/route-creative · b786fbc

fetch 后远端不变。python -X utf8 -m routes.web_evidence --probe 三页直连两页匹配，鲁迅书店为历史资料、广福观为建筑看点。西城区同名住宿条目来自网页搜索，直连失败，不能证明当前业态。python -X utf8 -m routes.city_walk 于 2026-12-23 15:58 复测，50 条原始结果、4 项入围、17 次步行查询。上轮北京荷田书苑书店类别需复核，本轮实际触发 category_review。改选新华书店地安门店和瑞幸咖啡什刹海新地佰店，地图估算步行 13 分钟，按演示停留与缓冲余 27 分钟。此后补重复时段去重，仅离线测试。python -m unittest discover -s tests -v 通过 81/81。

见 [接口说明](C-place-sources.md)、routes/experience_graph.py、routes/web_evidence.py。千帆适配器缺 QIANFAN_API_KEY，仅模拟响应测试；摘要只提取线索，不参与打分。未实勘、未接 B 实际偏好和 Android。未推送，无后台任务，原五项换行差异保留。下一步验证千帆真实返回、扩充分店证据、复核营业信息和来源失效，继续私人小册。

## 第十轮 · 千帆联调 · feature/route-creative · f5f39aa / 2539a74

已 fetch，远端不变。python -X utf8 -m routes.web_evidence --prompt 北京市 广福观 隐藏输入真实调用两次。首次返回 20 条、0 线索。扩充建筑与展览规则后复测 20 条、7 条待核线索，含西城区政府域名。两次独立搜索不能视为固定样本对照。未自动写入图谱或用于评分。用户原终端变量未继承，未持久化 Key，建议轮换。参见 docs/C-place-sources.md。python -m unittest discover -s tests -v 离线 84/84。无后台任务，未推送，未改 Android。下一步做来源去重、同名实体与时效复核，再按授权连接路线发现。未验证本机加密文件实际解密流程。

## 第十一轮 · 高德与千帆联调 · feature/route-creative · 249d49d

已 fetch，远端不变。python -X utf8 -m routes.city_walk --quick --tomorrow --web 真实返回 50 条原始结果，入围 2 家，7 次步行，2 次网页检索。模拟 2026-12-24 14:00 至 15:30，从万宁桥经新华书店地安门店、瑞幸咖啡什刹海新地佰店至银锭桥。按每站 20 分钟、零排队、缓冲 10 分钟，估算步行 13 分钟、余 27 分钟。首次两店各 20 条未匹配。调整店名写法与链接筛查后另用 2 次千帆复测各 20 条，前者 2 条仅名称匹配，后者 0 条。均无地址佐证，不写入图谱。独立请求不作为固定样本前后对照。之后仅离线回归状态命名和跨日营业字段隐藏。

python -m unittest discover -s tests -v 通过 92/92。见 [联调说明](C-place-sources.md)、routes/source_review.py、tests/test_source_review.py。未实勘、未接 Android 或 B 实际记忆、未验证移动端速度。未推送，无后台任务。其余 8 项原有换行差异保留。下一步补充分店官方来源及人工复核，推进私人小册。

## 第十二轮 · 模型辅助证据理解 · feature/route-creative · e751263

GitHub fetch 重试成功，分支基线无变化。python -m unittest discover -s tests -v 通过 100/100，新增 8 项离线检查，含模拟模型响应。python -X utf8 -m routes.check_opinions --model ernie-4.5-turbo-32k 真实合成输入请求返回 HTTP 401，无模型结果；此前搜索成功不能证明生成鉴权。未接入第三方评论库、真实投稿、B 记忆服务或 Android。未推送、无后台任务，其他文件原有换行差异保留。

[路线对照与口碑接口](C-evidence-and-benchmark.md) 记录复现命令和待验证项。下一步核对 ModelBuilder V2 应用权限后复测否定句、时段与不同意见。与 A、B 对齐投稿授权、撤权和真机行程版本。路线先做 3–6 站加固定返程、公交与步行、现场改道实走对照。当前不能宣称与竞品持平。

## 第十三轮 · 硅基流动 · feature/route-creative · dd4538d

C 的 routes/evidence_cli.py、opinions.py、check_opinions.py、city_walk.py 已分离检索与推理。硅基流动列表鉴权成功，合成输入真实生成共 9 次，含对照两轮和单次诊断。默认选 Qwen/Qwen3.6-35B-A3B。复现 python -X utf8 -m routes.compare_opinions，详见 [模型选择](C-evidence-and-benchmark.md)。python -m unittest discover -s tests -v 通过 105/105。未持久化密钥，建议轮换。未联跑真实网页与新推理服务，未接真实投稿、Android 或 B 服务。无后台任务，未推送，未动原有 8 项换行差异。下一步用独立授权评价评估来源与否定语义，再推进多站返程约束。

## 第十四轮 · 北京公开体验来源筛查 · feature/route-creative · e9eb662

运行 python -X utf8 -m routes.check_opinions --public 北京市 银锭桥 --screen-only 可只用千帆筛查。可选 --recent 请求近月，--address 提供公开地址做本地匹配。真实探针合计 8 次搜索（含 2 次不支持的时间范围请求、2 次接口诊断），未留存原文。初查新华书店地安门店和银锭桥各 20 条，名称匹配 8 和 12，原排序各前三均超过 90 天。独立近月复测各 1 和 3 条，均无名称匹配，未核实分店地址。故保留普通召回，近月可选。仅近期有日期 HTTPS 摘要可候选，明确同品牌括号标注不同分店的混合文本排除，不能覆盖所有分店写法。发布日期不代表到访时间。未将网页交给硅基流动，未获得授权真实短评，不能宣称口碑联调完成。

python -m unittest discover -s tests -v 通过 111/111。未改 Android、B 服务或其他分支，原 8 项换行差异保留。未推送，无后台任务。下一步优先用经审核且允许模型处理的独立到访短评做盲测，另推进多站返程约束。

## 第十五轮 · 固定返程多站步行 · feature/route-creative · a872a6e

routes/multistop.py 的 optimize(plan, provider) 和 RouteSession.preview_multistop() 比较剩余行程。使用固定样例或单轮 WalkingSnapshot，固定当前和终站，最多 6 个中间站。锁定及预约站不可跳过或跨越，剩余站须覆盖 requiredIntentIds。无锁 6 站含各种删减共 1957 种顺序。剔除缺路段、超时、关门、预约冲突和已知超预算，依次优先少删站、条件已知、步行短、最小余量大、返程余量大，同分尽量保持原顺序。仅提供一主一备，可能只剩直返或无解。unknown 仍须核实。不支持直接 adopt，不回写行程或偏好。实用时由调用方更新当前位置、已完成站、出发时刻、剩余预算和意图，用新快照重算。

python -X utf8 -m routes.beijing_multistop 通过 AMAP_WEB_KEY 或隐藏输入运行。独立实测 5 次公开地标定位和 12 次高德定向步行查询。模拟 2026-12-25 14:00 出发，15:45 截止，每站 15 分钟，预留 10 分钟，必去广福观。初始顺序余 15 分钟，调整为万宁桥、荷花市场、广福观、烟袋斜街、银锭桥，步行估计 30 分钟，余 20 分钟。出发前模拟广福观排队增加 35 分钟，原路线超时 15 分钟，跳过荷花市场后步行 9 分钟，余 21 分钟。估时为查询当下快照。未验证真实入口、营业、费用或实际排队，未实走。途中已完成站保护仅用固定样例测试。选择目标为行程保留数，尚未比较可选体验价值。

python -m unittest discover -s tests -v 通过 119/119。tests/test_multistop.py 新增 8 项。未改 Android 或共享协议，未推送，无后台任务。保留原有 8 项换行差异。下一步推进公交与步行分段估时，限制查询规模，和 A 对齐现场版本更新与确认，再以实际步行记录验证。

## 第十六轮 · 北京公交、地铁与步行 · feature/route-creative · 8d0e184

python -X utf8 -m routes.beijing_mixed 通过 AMAP_WEB_KEY 或隐藏输入运行。实际联调 3 次公开地标检索，4 次路径请求，两种偏好复用本轮数据。另做了 2 次地点和 1 次公交接口探针。模拟 2026-12-25 14:00 从银锭桥出发，步行 7 分钟到万宁桥，停留 15 分钟。目标 16:00 前抵达北京南站并留 30 分钟。快到和少走路均选 8 号线什刹海到永定门外换 14 号线至北京南站，第二段含步行 41 分钟，预计 15:03 到站，交通费估计 4 元，全程步行 1155 米，扣缓冲后余 27 分钟。备选公交转 4 号线，第二段 58 分钟，预计 15:20 到，交通费估计 5 元，步行 1167 米，余 10 分钟。存在 no_transit 和 unsupported_transit_result，候选不完整。车站为地标，未实测站内步行、安检或乘车，未核实站点费用和营业，整体状态 unknown。

routes/mixed.py 的 compare_modes 要求 mode=mixed，固定当前顺序，最多 6 个中间站。max_walk 单位米，max_transfers 是各段内部换乘数之和，prefer 可选 fast 和 less_walk。累计预算以分计，硬预算下未知费用不放行。每步保留早到、少步行，限预算时另保留最廉价前缀。可能漏解，不能证明全局最优。routes/transit.py 按北京时间出发分钟查询公交，步行按当前估时，默认最多 26 次路径请求，演示限 5 次。仅用单次内存缓存。参见[高德路径规划 2.0](https://lbs.amap.com/api/webservice/guide/api/newroute)。本次观察到方案级 cost.transit_fee，无该字段记未知。多条候选车次无法明确对应时舍弃该方案。

python -m unittest discover -s tests -v 通过 128/128，新增 tests/test_mixed.py 9 项。未改 Android、共享协议或其他分支，未推送，未保存凭据，无后台任务。原 8 项换行差异保留。下一步用少量候选站序进行交通复核，接已确认的情境偏好，并验证高德多线路分段与真实进站耗时。

## 第十七轮 · 已确认偏好驱动交通与站点取舍 · feature/route-creative · 0bc4217

已 fetch，远端基线未变。对照 origin/rxr 34a7915 的 contracts/agent-api-v1.md 与 memory/service.py。routes/personalized.py 的 transport 和 walk 读取调用方最新上下文、假设快照和已核准特征映射。计划需附 owner 并匹配旅程。仅启用本人的已确认、未过期、有依据、版本和用途、同行范围一致的映射。有效期按决策与出发较晚时刻检查。原句不进入交通请求。显式交通选择优先，多个交通偏好冲突回退 fast。less_walk 和 few_transfers 为软排序，不自动修改步行上限。versusFastest 比较同批保留候选，数值可为负。走路多站规划同等删站数、同等已知状态下优先保留带来源的偏好特征，不越过必去、锁定和时间限制。仍为预览，依赖上游刷新撤销状态，不解析自然语言。

python -m routes.memory_demo 离线合成对照。少步行节省 600 米，多 5 分钟、1 次换乘和 1 元。少换乘减少 1 次，多 8 分钟，省 1 元。窗光确认后保留窗景站，撤销恢复书店。python -m unittest discover -s tests -v 通过 136/136。tests/test_personalized.py 新增 8 项。无真实用户数据，未调用地图或模型，未接 B 实际服务与 Android，未推送，无后台任务。下一步与 B 对齐结构化特征映射，与 A 接入偏好取舍说明和版本刷新，结合真实候选对照验证。

## 第十八轮 · 北京端到端行程预览 · feature/route-creative · d475730

python -X utf8 -m routes.beijing_outing 默认中文摘要，追加 --json 查看完整候选。通过隐藏输入或 AMAP_WEB_KEY 使用高德。默认示例“明天下午想在什刹海附近逛逛，四点前赶到北京南站”，--request 只支持同句式今天或明天、整点，其他条件拒绝解析。固定万宁桥出发，银锭桥用于街区筛选。两类各取一处，比较直接返程、两种单站及两种双站。区内步行，最后一段比较步行和公交地铁。默认先保留街区体验，再按匹配兴趣和交通目标排序。

真实查询 5 次地点请求（含两类共 50 行），12 次路径请求。模拟 2026-12-25 14:00 出发、16:00 截止、每站停留 20 分钟、零排队，预留 30 分钟进站。默认瑞幸咖啡什刹海新地佰店，预计 15:04 到站，步行 902 米，余 26 分钟。模拟书店偏好选新华书店地安门店，15:07 到站，998 米，余 23 分钟。均估计交通费 4 元。书店后咖啡余 0 分钟，反序无可行结果。部分公交结果无法解析。实际联调撤销的是咖啡偏好，改为撤销书店偏好及中文摘要后仅离线验证。地点和交通为地图查询，偏好为模拟，未验证营业、进站、实际步行和排队。无真实 B 服务或 Android 联调。

python -m unittest discover -s tests -v 通过 141/141。tests/test_beijing_outing.py 新增 5 项。未推送，无后台任务，原 8 项换行差异保留。下一步与 B 对齐结构化请求和真实偏好注入，与 A 对齐站点时间线与确认界面，补齐实际进站耗时。

## 第十九轮 · 硅基流动行程理解 · feature/route-creative · 04867b4

python -X utf8 -m routes.beijing_outing --understand --request "明天下午两点从万宁桥出发，在什刹海一定要去书店，不去咖啡馆，四点前到北京南站，尽量少走路"。显式启用会发送请求文本到硅基流动，不传记忆或路线。仅用非敏感请求，基础联系方式检查不保证识别全部隐私。SILICONFLOW_API_KEY 与 AMAP_WEB_KEY 独立隐藏输入。不加 --understand 保留旧入口。追加 --json 查看候选及合成偏好对照。

routes/outing_intent.py 使用 Qwen/Qwen3.6-35B-A3B，校验日期、原文时间、类别和交通偏好。限今天或明天下午的什刹海演示、固定万宁桥起点、北京南站终点、书店和咖啡馆两类。硬性必去和排除先于偏好，不可行时保留要求。自然语言覆盖有限，模型仍可能遗漏条件，需要核对摘要。4 次真实模型调用均用合成行程，其中 3 条独立探针验证必去与否定、分钟级时间、超范围故宫；另 1 次联跑高德。模拟 2026-12-25 14:00 出发、16:00 截止、停留 20 分钟、零排队、进站缓冲 30 分钟。实际地图估时经新华书店地安门店，107 路转地铁 4 号线，15:12 到站、步行 899 米、估计交通费 6 元、余 18 分钟。部分公交候选无法解析，未实走、未验证营业及进站。中文摘要精简后离线复测。

python -m unittest discover -s tests -v 通过 148/148。未改 B 服务或 Android，未存密钥、未推送，无后台任务。下一步与 B 对齐请求字段，补充多轮纠正、歧义日期和站点范围的独立评测，避免泛化到未支持场景。

## 第二十轮 · 北京公共起终点与周边发现 · feature/route-creative · 8a86617

python -X utf8 -m routes.beijing_outing --understand --request "明天下午两点从望京SOHO出发，想去附近的公园，五点前到北京朝阳站，尽量少走路"。硅基流动与高德联跑成功。模拟 2026-12-25 14:00 出发，经和趣园，乘 445 路转 418 路，预计 15:30 到北京朝阳站，步行 1135 米，交通费估计 4 元。假定停留 20 分钟、无排队、预留进站 30 分钟后余 60 分钟。未实走，无营业、入口或真实用户偏好验证。

routes/outing_intent.py 在新增句式中本地提取“从公共地点全名出发”和“到目的地全名”，替换为占位词后将其余文本交给模型，只用于非敏感请求。routes/beijing_places.py 用北京区域检索前 25 条做全名核对，可加行政区，匹配歧义或失败不自动选第一条。按[高德周边检索](https://lbs.amap.com/api/webservice/guide/api-advanced/newpoisearch)查起点 1800 米内的书店、咖啡、公园、博物馆、美术馆、茶馆，最多两类各一处。只有公园走过新增真实联调，其余新增类别待抽测。非铁路终点默认预留 10 分钟。未覆盖跨城区沿线搜索、非标准地址、多轮纠正。保留原什刹海演示。

python -m unittest discover -s tests -v 通过 156/156。新增 tests/test_beijing_places.py 8 项。实际联跑后补充行政区消歧及未满足意愿说明，离线回归。未改 B、Android 和共享协议，未推送，未保存密钥，无后台任务。下一步验证不同类别的搜索准确性、停留假设和未匹配提示，推进多轮修改。

## 第二十一轮 · 多轮行程预览 · feature/route-creative · 49b6b2d

python -X utf8 -m routes.outing_chat --request "明天下午两点从望京SOHO出发，想去附近的公园，五点前到北京朝阳站"。进入交互模式，退出结束。追加 --follow "这个公园我去过了，换一个" --follow "少走路" --follow "高铁改签了，多出来一个小时" --follow "恢复刚才的路线" 可按顺序回放。第一句使用硅基流动，其余为本地有限句式，每轮一项。使用高德公开地点、单会话最多 32 次路径请求，十分钟后停止编辑。复用路段，重新评估候选。每类最多一个备用，不把换地点写成到访记忆。版本、操作回执、撤销均为内存预览，退出不保留。未支持同行者变化、聊天氛围识别、任意复合指令或行中定位。

联跑一次模型和高德，模拟 2026-12-25 14:00 出发、每站 20 分钟、无排队、进站缓冲 30 分钟。和趣园 15:16 到，步行 1971 米。换望京伯爵城中央公园后 15:28 到，2759 米。少走路改为 854 路转 418 路，15:52 到，2450 米，少走 309 米但晚到 24 分钟。截止从 17:00 延至 18:00 后余量 38→98 分钟，撤销回 38 分钟。部分候选不可用，未实地核实公园开放、入口和交通。差值显示与换点保留其他站的保护在联跑后加入，仅离线回归。

python -m unittest discover -s tests -v 通过 162/162。新增 tests/test_outing_chat.py 6 项。未改共享协议或其他成员模块，未推送，无后台任务。下一步补足多站换点与重算对照、到访权限核实，并和 A、B 对齐会话版本与真实偏好注入。

## 第二十二轮 · 路线体验依据与联网筛查 · feature/route-creative · 607e14e

python -X utf8 -m routes.beijing_outing --web 或在上一轮 outing_chat 命令末追加 --web。默认只用本地公开资料，联网需 QIANFAN_API_KEY，最多检索两个地点，仅发送公开地点名、城市及分类关键词。仅在确认该网址允许模型加工后显式追加 --allow-model-url 及完整 HTTPS 链接。要求近期、名称与地址匹配、链接唯一，模型标注仅作待核线索，不进排序。无授权链接时不对网页调用模型。参见 routes/outing_evidence.py、routes/experience_sources.json。新预览中原始请求解析和网页推理分开授权。

实检高德望京与什刹海四个名称和地址。望京体育公园的慢跑道来自[市园林绿化局](https://yllhj.beijing.gov.cn/ggfw/bjsggml/sqgy/cyq/202206/t20220613_2738618.shtml)，仅严格匹配且未过期时作为活动依据。和趣园在[2024 名录](https://yllhj.beijing.gov.cn/zwgk/2024nzcwj/2024nqtwj/202406/P020240627706391756634.pdf#page=11)和[后续名录](https://yllhj.beijing.gov.cn/zwgk/2024nzcwj/2024nqtwj/202610/P020261020575226021358.pdf#page=12)存在街道差异。地安门书店高德东城区与[市政府介绍](https://english.beijing.gov.cn/travellinginbeijing/hotroutes/202309/t20230927_3267851.html)西城区不同。伯爵城中央公园携程景点页与地图地址描述不同。三者仅作待核资料，不加分、不当作真实游客评价。

千帆四次实检各 20 条。旧关键词两园均无匹配，新公园关键词下和趣园 0，望京伯爵城中央公园 10 条名称匹配，前三均仅名称，未向模型转发。独立请求不能当固定对照。python -m unittest discover -s tests -v 通过 168/168，tests/test_outing_evidence.py 新增 6 项。偏好改变选点、模型授权、换点撤销均离线验证，尚未用真实 B 偏好、授权评价或 Android 联调。未推送，无后台任务。下一步扩充有明确地址与可信来源的玩法，优先核对公园入口和书店分店归属。

## 第二十三轮 · C 端审计与北京六项实测 · feature/route-creative · c79c551 / d6076ff

见 [审计、竞品对照和行动顺序](C-audit-2026-12-24.md)。fetch 已完成，远端无变化。python -X utf8 -m routes.audit_beijing 实查三组公共起终点，六类各一站，采用模拟时间与停留。6/6 可估算路径，6/6 条件未核实，0/6 有可排序的已核实体验，1/6 有待查资料。不可推断全城覆盖。P0-3、4、5 均未通过同一 Android 构建验收。已复现并修复 creative.guide 嵌套对象外泄，creative/__init__.py 与 origin/rxr 同文件无差异，未合并其他分支。python -m unittest discover -s tests -v 通过 174/174。未改 Android 或 B 模块，无后台任务，无密钥持久化，未推送。原 5 项换行差异保留。

下一轮优先私人小册与朋友清单最小可重开作品，另与 A、B 对齐 C 端调用方式和真实版本快照。暂缓继续扩城。

## 第二十四轮 · 多轮改线、地点体验和个人记忆 · e006a42

按最新优先级继续路线。详见 [接入方式与北京验证记录](C-outing-link.md)。C 预览支持一轮多项修改、同行人、步行上限、停留、取消可选站、撤销。新增两处有出处的玩法和可撤回的同店投稿展示。高德真实接口配模拟日程，博物馆延长 40 分钟，预计到站从 15:44 变为 16:24，撤销恢复。千帆仅获得网页线索，可引用真实投稿 0 条。未验证实际营业、排队、预约或到达。

python -m unittest discover -s tests -v 通过 185/185。python -X utf8 -m routes.check_memory_link 通过，B 固定版本 34a7915 内存服务配合成数据，停用后撤销不会恢复旧偏好。未接真实账户或 Android。远端 fetch 无变化，原五项换行差异保留，无后台任务，未推送。

下一步优先与 A、B 对接可信账号、已审核特征绑定和投稿撤回，验证同一 Android 构建上的重开与修改。C 可继续补充临时增站、按实际停留和预约时间重排、无解时给出最小可行调整并等待确认。

## 第二十五轮 · 三站改线和约束建议 · 5d57f09

[操作说明和限制](C-outing-link.md)。点名增站、同类换站、指定顺序、按名称调整停留和移除、无解试算与显式确认。已修复清除停留设置时误保留被移除地点的问题。个人记忆版本变更使未确认建议失效。

python -m unittest discover -s tests -v 通过 193/193，python -X utf8 -m routes.check_memory_link 通过。合成交通中，15:20 截止增站建议推迟至 15:50，100 米步行限制建议放宽至 750 米，确认后重算并支持撤销。当前进程没有 AMAP_WEB_KEY，本轮新增检索与交通适配仅离线验证，未做北京联网实测。未改 Android 或共享协议，未推送，无后台任务。原五项换行差异保留。

下一步实测北京三站改线的查询耗时和额度，补预约入场窗口、提前到达等待和排队变长后的局部调整，优先保护返程与已预约站。

## 第二十六轮 · 预约入场与排队重排 · 63a1c89

见 [操作与时间约束说明](C-outing-link.md)。点名地点支持获取当日营业参考。预约按地点保护，区分排队、等待、入场与离开，保留返程缓冲。模拟 14:00 出发，博物馆预约 14:40–14:50，增加排队 40 分钟后由书店优先改为博物馆优先，14:50 入场、16:00 到站，扣除 30 分钟进站缓冲后距离 17:00 还有 30 分钟。

python -m unittest discover -s tests -v 通过 201/201，含 16416 种组合与直接计算对照。python -X utf8 -m routes.check_memory_link 合成联调通过。当前进程无 AMAP_WEB_KEY，新增时段逻辑仅离线验证。未变更共享协议、Android 或其他成员代码，未推送，无后台任务。此前五项换行差异保留。

下一步做在途重排，锁定已完成站，以实际位置与离开时间重算剩余段。继续补北京真实三站检索与耗时验证，检验地图营业时段可用率。

## 第二十七轮 · 在途重排、异常恢复和结束行程 · fa55873

运行 python -X utf8 -m routes.outing_replay 即可离线回放，加 --interactive 可逐轮输入。见 [操作和状态说明](C-outing-link.md)。合成案例中书店晚离开 45 分钟，博物馆已过最晚入场，保留 15:15 离站进度，按少走路偏好提供步行 200 米的直返备选。确认后预计 15:45 抵达，扣除缓冲余 45 分钟，手动报告抵达后结束。修复连续两站离站时历史 ID 缺失问题。

python -m unittest discover -s tests -v 通过 208/208，python -X utf8 -m routes.check_memory_link 通过，离线回放已执行。当前进程未提供 AMAP_WEB_KEY，本轮未验证真实在途交通。未改 Android、B 或共享协议，未推送，无后台任务，保留原五项换行差异。

下一步按同一条北京路线实测地图检索、改线延迟和错误恢复，与 A、B 联调同一设备上的进度恢复、授权位置及真实到访确认。验收按连续行程，不以单元测试数量代替产品完成度。

## 第二十八轮 · 五项路线能力交付 · 2ad280b

详见 [命令、数据口径、两轮在线验收及限制](C-route-acceptance.md)。高德、硅基流动、千帆真实公开请求跑通，缓存命中与重试已观察，首轮仍需 19.49–26.49 秒。新增可确认的模型后续修改、同类备选偏好比较、四条标日期的公开点评摘要、多日预算求解器。两日真实地图交通费用估算 5 元，其余费用与开放时间为模拟条件。跨城班次需外部提供。未接真实用户账户或 Android。

python -m unittest discover -s tests -v 通过 220/220。routes.check_memory_link 和 routes.outing_replay 通过。未持久化凭据，未改其他成员模块、未推送，无后台任务。原五项换行差异保留。后续优先解决首轮延迟、公交未解析候选、多日对话入口和 A/B 同构建联调。

## 第二十九轮 · 队友反馈核对（只读代码审计）

git fetch origin 后 main 为 bc4df78，已通过 PR #2 合入 C 至 0ccb278。memory/README.md 的第 1 周说明来自 920341b，“只有 remaining_minutes”已过时。main 已有 routes/amap.py、beijing_outing.py、experience_sources.json 和 contracts/route-v1.md。C 本地另有 fa55873 至 52b7a68 共四个提交尚未同步。A 的 Android 收件箱和重启恢复未见实现。B 的 memory/service.py 第 1571、1639 行仍返回路线及预算未知，1655 行未采纳，2767 行导出未接入。routes/replan.py 的 adopt 仅允许 fixture。creative 只有公开字段投影，正式作品、裁切和导出未交付。此次核对未改业务代码、未重跑测试、未推送。

后续优先补 C 的真实路线可采纳提案和 Trip/Stop 映射，与 A 对接持久化、与 B 对接建议结果；另补可重开私人小册、朋友清单和 JPEG/PDF 导出。以主分支端到端结果验收。

## 第三十轮 · 路线与 Agent 业务闭环 · b7f024a

[接口、命令与实测结果](C-agent-route.md)。B 的 suggest / revisePlan 由 C 适配器调用，输出路程、预算和修改差值。用户确认后保存 planned 行程，SQLite 支持版本冲突、幂等重试、重开重算和撤销。命令行 --trip-db 可使用持久化入口。高德真实查询配模拟日程，移除可选站增加余量 24 分钟，已知交通费 3 元，场馆费用未知。临时测试库已清理。

python -m unittest discover -s tests -v 通过 231/231。临时 origin/main bc4df78 叠加 C 分支路线代码和测试共 271/271 通过。python -X utf8 -m routes.check_agent_trip 和 --live 均跑通。没有改 B 或 Android，无后台任务，未推送。原五项换行差异保留。下一步 A 接入确认与重开页面，B 的调用方改走 C 适配入口；直接裸调 B 仍保留旧占位逻辑。创作模块另行处理。

## 第三十一轮 · 路线与 Agent 竞品复核

[对照、复现步骤与验收建议](C-route-gap-review.md)。fetch 确认 PR #3 已合入 origin/main 9505f69，routes 与 C 283363d 一致。test_route_agent.py 11/11 通过；额外复现执行进度未持久化、纯返程采纳抛 AgentError、无关 capture 阻断重开重算。本次只审计与更新文档，未改业务代码、未推送。下一步 C 优先补三项回归和修复，A 对接 Android 统一入口。竞品仅核对官方说明，未实机对测。

## 第三十二轮 · C 路线 P0 · 21a852f

[联调入口和重启命令](C-agent-route.md)。修复采纳后离站与结束进度丢失、纯返程无法采纳、无关记忆阻断重开。新增账号和行程隔离入口、修改差值、地图折线与导航链接。迟到和排队优先保留原站，尝试缩短一个未锁定且未指定时长的可选站 5 或 10 分钟，用户接受才改动。属于有限搜索，未证明全局最优。

python -m unittest discover -s tests -v 本分支 241/241 通过，含 tests/test_route_p0.py 新增 10 项。临时导出 origin/main 9505f69 叠加本次 C 代码及测试，281/281 通过，合成 routes.check_agent_trip 通过。--live 北京真实高德查询配模拟时间，国家大剧院 → 中国钱币博物馆 → 大千画廊美术馆 → 北京南站，三段折线数 8、4、13。保留博物馆去掉画廊，步行减少 444 米，预计早到 24 分钟，余量 49 → 73 分钟。已知交通费 3 元，场馆费用不完整。模拟晚离站 15 分钟，重建会话从钱币博物馆 14:51 继续，保存直返版本 5，16:55 结束。未做 GPS 或手机实测。

未改 A/B/D，未推送，无后台任务。下一步 A 对接 TripCommands、应用私有库和导航唤起，B 提供同一可恢复实例，联合验收进程重启和撤权。多日采纳与恢复另行处理。原五项换行差异保留。

## 第三十三轮 · C 路线 P1 · 693ba4a

[复测、接口、数据来源和产品方案差距](C-route-P1.md)。多日行程支持预览、预算与日期调整、二次核算后采纳、离线读库及撤销。单日和多日新增延误情景试算。保留体验的替代推荐支持本地候选和按核验地点名检索。公开口碑覆盖 7 处 12 条，独立玩法索引有 7 处 8 条已核验资料。

feature/route-creative 下 python -m unittest discover -s tests -v 通过 257/257，含 tests/test_route_p1.py 16 项。临时 origin/main 9505f69 叠加 283363d 之后 C 的 P0、P1 代码与测试通过 297/297，合成 routes.check_agent_trip 通过。多日 CLI 临时库写入及重新读库通过。网页来源已核对，本轮交通和地点检索为测试数据，未实测真机、高德多日或铁路票务。无后台任务，未推送。A/B/D 未改，原五项换行差异保留。下一步优先补跨日执行恢复、一片街区的实勘数据和在站个人素材找回，作品另行开发。

## 第三十四轮 · 授权收藏、在站找回与跨日重排

feature/route-creative，基于 fc2c18a。本轮联调方式如下。

- routes/recall_index.py 的 RecallIndex(owner, trip_id, read_saved, service=service) 传给 OutingSession 的 recall_index。宿主每次提供当前授权列表。独立本地收藏也可用 outing_chat 的 --saved-file 配合 --owner、--trip-id。字段见 tests/test_route_continuity.py 的 Recall。需要 owner、tripId 或 global 范围、companionScope、active、allowRecall、placeId（候选稳定 ID）、savedId、kind（pose、viewpoint、dish）、action、sourceId、from、until。关联历史素材另带 historyTrip 和 episodeId，使用 B 的 snapshot 和 get 重新验证 visited 及素材可用状态。独立 CLI 没有持久化的 B 历史，不可用时不展示。
- 起步按出发时刻从同类候选中优先试排收藏，受预约、用户固定项和路线可行性约束。savedStops 仅提示有收藏。TripCommands.execute 调用 atStop，带 owner、tripId、stopId、at，可带 dismiss 指定 savedId。命令行输入“我在地点全名”。一次显示一个动作，仅当前会话忽略，不写到访。撤权会隐藏提示，不擅改已采纳路线。
- routes/multiday_agent.py 新增 finishDay，沿用版本和操作 ID，传 date、anchor（当日终点 ID）、arrival、visited（本人报告的计划站 ID 列表，可空）、spentFen、可选 readyAt（次日最早可出发时间）。提交后用最新 tripRevision 重新 suggest、确认采纳。原计划前缀和实际事件分存，跳过的必去站若无后续日期候选会阻断。已走天数不参与新优化，剩余预算扣除实际支出。锁定班次错过且无替代时保留事实，待宿主补票务数据。当前按日结算，尚不支持多日中途逐站续排。
- routes/experience_sources.json 增加 12 处，来源为西城区政府[名录第三页](https://www.bjxch.gov.cn/xcsj/sjx/sjyl/pnidpv32pnpagenumpv3.html)和[第四页](https://www.bjxch.gov.cn/xcsj/sjx/sjyl/pnidpv32pnpagenumpv4.html)。2026-12-26 按索引精确匹配可用 19 处、20 项玩法。未实勘，开放与收费须另核。python -m routes.web_evidence --probe 同页复用一次请求，名录按行核对。已用网页工具核对两页，自动探测用模拟响应测试，未实测所有来源可达性。
- python -m unittest discover -s tests -v 通过 265/265，含本轮 8 项。临时 origin/main 9505f69 叠加从 283363d 至本轮的 C 路线与测试通过 305/305。未改 A/B/D，未推送，无后台任务。下一步接入 A 的授权收藏与在站入口、B 的真实历史素材实例，实测高德同店命中和跨日班次变更。

## 第三十五轮 · 多日拖动与按日优化 · bfdeed4

feature/route-creative 的 [C 端联调与复测说明](C-day-edits.md)。支持日内排序、跨日移站、保留选点的省时与少走路优化、失败保留原方案、按日查看时间费用及风险差异。合成测试中省时方案早到 40 分钟，多走 390 米，多花 6 元。另测预约迟到 55 分钟时拒绝改动。

python -m unittest discover -s tests -v 本地 274/274（含已有未提交桥接测试），origin/main 9505f69 临时副本叠加 C 路线和测试 311/311。多日 CLI 临时库验证省时、日期不可用和确认写入。未推送、无后台任务。未改已有桥接文件及客户端。当前进程没有 AMAP_WEB_KEY，未跑高德及 Android 实测。下一步由 A 接入拖动预览并联调真实地图，C 继续完善多日站间进度与中断恢复。本文件已有独立联调记录，保留在工作区。

## 第三十六轮 · 交互地图与逐站恢复

feature/route-creative 基于 bfdeed4。[界面、命令及接口](C-interactive-map.md)。沿用已有 desktop_bridge 和测试，新增 routes/map_ui、export_map、day_progress。Python 本地全量 283/283，临时 origin/main 9505f69 叠加 C 路线与测试 323/323。浏览器实测 390×844 和 1160×740，鼠标和模拟触控换序、侧栏拖动、平移、全程、选点、撤销和单文件导出通过。宿主机本地服务 http://127.0.0.1:8787/map 启动时 PID 33452，五个资源 HTTP 200，后续先查 /health 避免重复启动。输出 ../../outputs/途拾记-交互路线地图.html，预览 ../route-map-mobile.jpg 与 ../route-map-desktop.jpg。当前环境未检测到 AMAP_WEB_KEY，真实高德地图与 Android 客户端内嵌待联调。未修改 A/B/D，未推送。
