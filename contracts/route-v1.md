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
