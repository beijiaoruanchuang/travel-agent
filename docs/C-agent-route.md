# 路线与 Agent 联调 · C 端

代码 21a852f。适用于单日行程。A 的调用方通过 routes.route_agent.RouteAgent 处理 suggest、revisePlan 和 undoTrip。B 原有 AgentService 负责提案、证据引用和锁定校验。C 在副本上填充交通、预算和变更结果。直接调用未接适配器的 B 服务仍会得到原占位结果。其他记忆命令继续走 B。

## 本地复核

在 C 项目根目录执行。第一条全程合成；第二条需 AMAP_WEB_KEY，查询北京公共地点和真实路程。两者都自动确认测试提案，仅写临时数据库，结束即清理。当前 C 分支尚无 memory/service.py，自动临时加载已核对的主分支 bc4df78 的 B 包，需要本地有该 Git 对象。合入后优先使用同一源码树中的 B 服务。

```powershell
python -X utf8 -m routes.check_agent_trip
python -X utf8 -m routes.check_agent_trip --live
```

使用持久化入口时请选择本人私有目录。SQLite 文件未单独加密。下例使用 Git 已忽略目录，第一条规划命令还需硅基流动和高德凭据。最后一条独立进程离线读回。CLI 采用新建的 B 内存服务，不加载真实账号，不与外部 --memory-file 混用。

```powershell
New-Item -ItemType Directory -Force private-data
python -X utf8 -m routes.outing_chat --owner local --trip-id beijing-1 --trip-db private-data/trips.sqlite --request "明天下午两点从国家大剧院出发，必须去博物馆，想去美术馆，五点前到北京南站"
python -X utf8 -m routes.trip_cli --owner local --trip-id beijing-1 --trip-db private-data/trips.sqlite
```

依次输入“采纳行程”和“确认采纳”。前者重新核算当前站序并展示已知费用及待核项，后者保存已复核方案。也可输入“查看已存行程”“撤销采纳”。普通改线和撤销预览不写库。无中途站时由 C 直接计算起终点，仍需复核并确认采纳。

## A、B 接入示例

下面的 service 由宿主传入，为当前已登录账号对应的 B AgentService 实例。outing 是同一账号的 OutingSession。owner 必须从可信登录态获得，数据库按 owner 和 tripId 隔离，不能把传入的标识符当作身份认证。store 为 routes.trip_store.TripStore，父目录需存在。每个独立操作使用新的 operationId，网络重试使用原 ID 和相同参数。示例省略前端交互，不可自动确认用户行程。

```python
from uuid import uuid4
from routes.route_agent import RouteAgent

agent = RouteAgent.from_outing(service, store, outing, owner, trip_id)
base = dict(owner=owner, tripId=trip_id, baseRevision=service.revision,
            tripRevision=agent.current()["revision"])
reply = agent.execute("suggest", dict(base, operationId=uuid4().hex))
p = reply["data"]["proposal"]

# 可选。由页面指定要移除的非锁定候选，修改后需展示新的提案和 delta。
reply = agent.execute("revisePlan", dict(base, operationId=uuid4().hex,
    proposalId=p["proposalId"], changes=[dict(op="remove", candidateId=selected_id)]))
p = reply["data"]["proposal"]

# 仅在用户确认该版本且明确核对 unknowns 后提交。
if reply["data"]["canAdopt"] and user_confirmed:
    save = dict(base, operationId=uuid4().hex, proposalId=p["proposalId"],
                confirmationId=p["confirmationId"], adopt=True,
                acknowledgeUnknowns=user_acknowledged_unknowns)
    receipt = agent.execute("revisePlan", save)
```

- 传入 budget_fen 和 fees={stopId: 金额分} 可启用硬预算。未提供票价时默认未知。单日预算仅涵盖传入站费与交通。金额全部用分，时间用带时区的 ISO 分钟，参考 [Route v1](../contracts/route-v1.md)。
- C 将 candidateId 映射到可信目录同名 stopId。自定义候选可传已由 B 登记的 sourceIds、intentIds、hypothesisIds。地图 POI 编号不能伪装为 B 的素材 ID。B 会按账号校验引用。服务端目录负责地点、开闭馆、预约、费用与交通约束。对于独立调用，可用 RouteAgent(service, store, plan, provider_factory) 传入含 order、stops、owner 等字段的计划。provider_factory 返回支持 query 或 mixed choices 的可信查询器。
- B baseRevision 是记忆版本，tripRevision 是 SQLite 行程版本。预览 response.data.proposal.route.travelStatus 为 computed 表示路程已算出；route.status 仍可能因开放时间或费用未知而为 unknown。预算 partial 仅显示已知部分。硬预算缺价、路程缺段、超时冲突、超支、缺失必需意图均不能采纳。预览过十分钟、会话发生修改或记忆版本变化须重算。只接受本实例发出的提案 ID 与确认标识，忽略客户端展示副本的修改，禁止修改和采纳合并提交。
- SQLite 每次确认以 BEGIN IMMEDIATE 检查版本、写入完整快照和持久化回执。TRIP_REVISION_CONFLICT 时重新读取，不要使用旧操作覆盖新版本。read(owner, trip_id) 返回 revision、operationId、trip 等字段。trip.status 固定为 planned，不能据此写入真实到访。历史撤销为新增版本，不是隐私删除。撤销最新一次操作调用 agent.execute("undoTrip", dict(owner=owner, tripId=trip_id, tripRevision=current_revision, target=current_operation_id, operationId=new_id))。
- 重启后用 RouteAgent.reopen(service, store, owner, trip_id, provider_factory) 重新发 suggest，按原站序重新查询再修改。需由宿主提供同一地点目录的交通服务。重开核对依赖的记忆及权限，失效偏好需重新复核，无关新增不阻断。提交旧提案仍检查版本。旧行程可离线查看，不能把旧估时当成实时路况。
- A 仍需在 Android 接入调用、确认页面和应用私有存储。此处为 Python 本地参考实现，未建立移动端传输服务，未修改 B 的共享协议或内部提案缓存。

## 本轮证据

高德实测国家大剧院 → 中国钱币博物馆 → 大千画廊美术馆 → 北京南站。模拟次日 14:00 出发、17:00 截止、各站 20 分钟、无排队、进站缓冲 30 分钟。初始余量 49 分钟，移除美术馆后增加 24 分钟；两版已知费用均为 300 分，场馆费用待核。实际执行保存、重开、重复确认、撤销，版本从 0 到 1 再到 2。未操作真实用户订单。C 分支 231 项通过，临时 origin/main 副本叠加 C 路线、测试和样例后 271 项通过。

## P0 联调更新 · 21a852f

宿主按账号和行程建立 routes.trip_cli.TripCommands(service, store, session, owner, trip_id)。所有请求携带 owner 和 tripId，调用 execute(command, payload)。路线命令由 C 核算，其他命令交给传入的同一个 B 实例。A 应展示修改前后差值、锁定站、费用缺项与复核提示。确认采纳后用 session.edit 报告离站或结束，操作重试沿用原操作 ID。实际离站后不能撤销回已走完的原计划。离站不自动写成 B 的到访记忆。

重启先离线读，再用 TripCommands.resume(service, store, owner, trip_id, provider) 恢复单日会话。硬预算行程走 RouteAgent.reopen 重新核价。旧路程标记需刷新时，不能沿用旧预计到达时间。以下示例沿用前文已采纳行程的库、账号和 ID，联网刷新需要 AMAP_WEB_KEY。

```powershell
python -X utf8 -m routes.trip_cli --owner local --trip-id beijing-1 --trip-db private-data/trips.sqlite
python -X utf8 -m routes.outing_chat --resume --owner local --trip-id beijing-1 --trip-db private-data/trips.sqlite
```

CLI 的 --trip-db 与 --memory-file 仍互斥。宿主负责提供可恢复的 B 服务和私有存储，SQLite 本身未加密。A 可按 GCJ-02 绘制分段折线，缺几何时保留未知。参见[高德路径规划](https://lbs.amap.com/api/webservice/guide/api/newroute)和[导航 URI](https://lbs.amap.com/api/uri-api/guide/travel/route)。已生成链接，尚未验证 Android 唤起。
