# Route v1 · C 提议，待 A、B 复核

新增独立 DTO，不修改 trip.json、Agent 服务、remaining_minutes 或 guide。对照 [输入](../test-fixtures/route-delay.json) 与 [完整响应](../test-fixtures/route-delay.expected.json)。仅用于本地合成验证，所有 fixture 结果在界面上必须标注模拟。不要把已有用户素材放进测试目录。

## 输入

- 外层 source=fixture、plan、delay、queriedAt、legs 属于示例驱动。业务入口 evaluate(plan, provider)、propose(plan, provider)。plan.version=1，tripId 为非空字符串，baseRevision 为非负整数行程版本，与 B 的图版本独立。时间均为带 UTC 偏移量的完整 ISO 日期时间，精确到分钟，按绝对时间比较。当前不做跨时区日历分组。
- departure 为离开当前站的时间。deadline 是终站处理完毕加 buffer 后的最晚时刻。若约束是到站，终站 stay 和 queue 设 0。mode 是整段出行方式。origin 为 manual、location 或 denied，拒权后允许在客户端手动选起点并用新快照重算。
- stops 是站点目录，保留跳过项。stopId 为旅程内稳定非空字符串，同名可重复。place、source 供展示追溯。completed 是已完成 ID，order 从当前站到终站，至少两项，两个列表间和内部均不可重复。completed 不参与剩余费用或耗时计算。实际到访由 B 独立确认。
- 后续站要求 stay、queue 为非负整数分钟，locked、openingKnown 为布尔值，feeFen 为非负整数分或 null。可选 opensAt、appointment、closesAt。先等开门，再排队，再等预约开始，最后停留。预约前须排完队，关门前须完成停留。当前只支持单一连续窗口。openingKnown=false 始终提示核实。budgetFen 为剩余开支上限，null 表示未提供限制。站费和路费均为合成确定值或 null，未知单列。估价区间待扩展。
- Provider.query(start,end,mode,departure) 逐段取 minutes、meters、feeFen、queriedAt，来源由 provider.source 给出。固定表仅按有向起终点与方式查询，刻意不模拟交通波动。缺段、超时、定位拒权、上游时间未知分别标 missing_leg、timeout、location_denied、unknown_departure，未查询不填查询时间。

## 输出与写入边界

timeline 按后续顺序给 arrival、wait（不含排队）、queue、begin、stay、departure。legs 与之逐项对应。buffered 为末站离开加缓冲，slack 为截止余量，minSlack 同时考虑预约和关门。断路则下游时间及总余量为 null。knownFen 只加已知项，unknowns 中 leg 从 0 编号。status 优先 conflict，其次 unknown，最后 within_constraints 仅表示输入约束内，不能代替真实路线核验。

propose 返回 before、candidate（可空）、blocked。仅已知冲突触发跳过尝试。当前站、终站、已完成、预约及锁定项不可跳过。逐一试删并重算，取满足已知条件且无未知项、最小余量最大的一条，同分取先出现者。affected 从被跳过站到终站，reason 引用原冲突。保留原方案无需写入。此选择尚未评估体验损失。

RouteSession 是单写者内存参考。observe_queue(operationId, revision, stopId, queue) 更新现场，adopt(operationId, proposal) 以 before.baseRevision 和重新计算的完整提案校验，undo(operationId, revision, target) 仅恢复最近采纳的顺序。成功返回新快照，版本加一。同操作同参数重放首次回执，不代表当前状态。参数变更 OPERATION_ID_REUSED，旧版本 REVISION_CONFLICT，提案不一致 INVALID_PROPOSAL，非栈顶撤销 UNDO_CONFLICT。只用于稳定的固定查询器，动态地图接入前需改用带有效期的查询快照并在结果变化时重新确认。

A 需按用户和旅程隔离事务、操作记录与历史，现场或锁变化增加行程版本。B 的 candidateId、intentIds、sourceIds、proposalId 需由适配层映射和保留，不能把 candidateId 当成重复到访的唯一键。B 的 adopt 不落库。本轮未实现跨端传输或持久化。

## 记忆推荐与核心目的增量 · 待 A、B 复核

运行 python -m routes.recommend 重放 [固定对照](../test-fixtures/route-memory.json)。recommend(context, candidates, hypotheses, bindings) 仅返回首选 suggestion 和排除原因 excluded。无候选返回 null。输出属于私人预览，不自动采纳、不写反馈。

- context 提供 owner、tripId、at（带偏移量的当前整分钟）、use、companions、goals（本次体验标签）、wishIds（有效愿望 ID）。候选的 constraints 为上游筛查结果 pass/fail/unknown，detour 为新增分钟或 null。当前示例使用合成输入，未自动查询地图。无来源不使用体验和意图标签。排除 fail 后先选资料完整项，再按目标命中、愿望命中、确认偏好命中降序，绕路和缺项数升序，最后按 candidateId 稳定破同分。仅剩待核实项时展示 unknowns，不承诺可行。
- B 提供同一时刻的最新 Hypothesis 快照并核验依据。仅使用本人 enabled、confirmed 严格为 true、有依据 ID、用途相同、同行相同或 any、未过期、global 或本旅程 this_trip 的记录。暂不消费 once。bindings 是待协商的正向条件映射，owner、hypothesisId、revision 必须一致。feature 与 label 由经核验的结构化映射提供，禁止把用户原句复制到 label。当前按每个特征保留一条解释，未解析自然语言。撤销或改动后传新快照重算。
- 对单个待填行程位置，context.requiredIntentIds 只列这个位置必须满足的意图。候选缺少任一项即排除。A 将选中项的 intentIds 映射到稳定 stopId 对应的站点。plan.requiredIntentIds 列出整条剩余行程仍须实现的意图，不能直接要求每个位置都满足全程目标。改道后所有后续站 intentIds 并集必须覆盖它们，缺项返回 required_intent。已完成和当前站不自动抵扣。上游确认完成后更新必需集合并递增行程版本。省略字段兼容旧行为。

## 路线插入与替换 · C 增量草案

python -m routes.placement 读取 [独立合成样例](../test-fixtures/route-placement.json)。place(plan, provider, context, candidates, hypotheses, bindings, replace=None) 尝试当前站到终站之间各空隙，指定 replace 为某个未锁定、无预约的中间 stopId 时仅替换该站。候选引用预先登记的 stopId，place 和 intentIds 必须与目录一致。只传少量已筛选候选。可省略 constraints，有外部限制时仅 pass 参与。忽略传入 detour。

before 为原方案，trials 逐项记录插入下标、冲突、未知项、剩余分钟和 travelDelta（新旧全程交通分钟之差，负值为节省）。每个候选先取交通最短、再取最紧约束余量最大的可行位置，然后沿用记忆排序。suggestion.detour 只表达非负绕路。基线缺段时不能计算差值，候选有未知项时只供核查。candidate 为空时保留原方案。RouteSession 初始化可传 placement_inputs 字典，包含 context、candidates、hypotheses、bindings。preview_edit(replace=None) 后使用 adopt 和 undo，输入快照变化需重建会话。仅固定查询器支持内存写操作。

AmapWalking(points, key) 从调用方接收授权的 Web 服务密钥和按 stopId 索引的 {crs, lon, lat}，只接受 GCJ-02。仅在获准传输坐标时显式构造。依照 [高德步行路线文档](https://lbs.amap.com/api/webservice/guide/api/newroute) 请求首条路径的距离和耗时，秒向上取整至分钟。步行交通费按 0 分处理，场地费用独立。结果是查询时的估计，不预测未来。仅在单次试算内复用相同参数，未持久化。服务失败或缺授权返回 unknown。动态提供器只允许预览，待 A 对齐快照有效期和重新确认流程。
