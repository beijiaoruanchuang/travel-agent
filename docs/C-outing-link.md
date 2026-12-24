# 北京出发前改线与个人记忆联调

代码 e006a42。入口为 routes.outing_chat，单写者、内存预览，默认独行。没有写入正式行程。已有本地环境变量 SILICONFLOW_API_KEY、AMAP_WEB_KEY 时可尝试以下命令。首句会发给硅基流动，请只填可公开的行程信息。具体候选由实时搜索决定。

```powershell
python -X utf8 -m routes.outing_chat --request "明天下午两点从国家大剧院出发，必须去博物馆，想去美术馆，五点前到北京南站" --follow "和朋友一起，少换乘，返程延后半小时" --follow "博物馆停留60分钟" --follow "撤销"
```

去掉 --follow 参数进入交互。后续轮次本地解析，一次最多四项，以逗号、分号、然后或同时分隔。可试“步行不超过4000米”“取消步行上限”“最晚17:30”“按我的偏好”“一个人去”“不去美术馆了”。必去站需先单独改为可选。换地点和撤销单独说。无法识别、条件冲突或无可行解时放弃整轮。预览十分钟后需重建，交通查询上限 32 次。暂不支持任意自然语言增站或跨日。

## A、B 对接

```python
from routes.outing_memory import AgentMemory
from routes.outing_chat import OutingSession

memory = AgentMemory(service, owner, trip_id, read_approved_bindings)
session = OutingSession(discovery, intent, provider, memory=memory, contributions=read_public_tips)
view = session.current()
view = session.edit("和父母一起，少换乘", view["revision"], operation_id)
```

- 由调用方提供可信账号、行程 ID 和唯一操作 ID。展示前重读 current()。接到 REVISION_CONFLICT 时刷新预览，避免自动重放相对时间调整。记忆变化会重算、递增版本并清理旧回执，撤销只恢复行程指令。
- B 需提供 revision 和 get("hypotheses", hid, owner=owner)。绑定回调返回含 owner、hypothesisId、revision、feature 的已审核记录，revision 对应假设自身版本。交通支持 less_walk、few_transfers、fast。本次明确指令优先。需已确认、启用、作用域及同行人符合、出发时有效且有可用证据。只有 sourceIds 且返回假设无 evidenceIds、basisClaimIds 或 feedbackIds 时不采用。C 不解析私人陈述。
- 本地可用 --memory-file PATH --owner OWNER --trip-id TRIP。UTF-8 JSON 对象含 owner、tripId、revision、hypotheses 数组和 bindings 数组。该文件需要上游重新导出才会同步变化。勿提交私人数据。
- 投稿回调或 --tips-file PATH 提供当前授权 JSON 数组。每条需唯一 contributionId、与 visit.sourceId 一致的 branchId、status 为 visited、active / moderated / allowQuote 均为 true、近 90 天的 observedOn（YYYY-MM-DD）与 publicTip。近期优先，命令行最多显示两条。撤回后重新读取即不显示，不进入排序、模型或回执。上游负责确认到访及审核，C 不认证文件来源。
- --web 单独启用千帆搜索，最多两站。经授权时才用 --allow-model-url 指定可交给模型的完整网址。网页线索与授权投稿分开显示。

## 可复核记录

运行 python -X utf8 -m routes.check_memory_link。需要本地 Git 含 origin/rxr 的 34a7915 对象。临时读取固定版本 B 实现，使用内存服务、合成记录和模拟交通。独行、朋友加入、撤销、延后、B 停用偏好、撤销延后，步行依次为 500、1100、500、500、1100、1100 米。没有读取真实用户档案。

北京实测直接传入结构化意图，未重测首句模型。高德地点查询 4 次、路线查询 11 次，部分候选不可用。国家大剧院经中国钱币博物馆、大千画廊美术馆至北京南站。模拟 2026-12-25 14:00 出发、每站 20 分钟、排队 0、进站缓冲 30 分钟。以下为当次估算。

|轮次|截止|预计抵达|步行米数|扣缓冲后余量|
|---|---|---|---:|---:|
|初始|17:00|15:41|3200|49 分钟|
|和朋友一起，少换乘，返程延后半小时|17:30|15:44|3781|76 分钟|
|博物馆停留60分钟|17:30|16:24|3781|36 分钟|
|撤销|17:30|15:44|3781|76 分钟|

两处活动依据见 [北京市文物局](https://wwj.beijing.gov.cn/bjww/362771/362773/743761773/index.html)、[北京旅游网](https://s.visitbeijing.com.cn/index.php/attraction/120399) 和 [行政区调整说明](https://www.beijing.gov.cn/gongkai/zfxxgk/zfxxgknb/2010nb/qzf/202009/t20200929_2102770.html)。按实查名称地址离线复核，仍需确认营业、门票、预约、展览与入口。千帆两次各返回 20 条，名称命中 11、6 条，近期 HTTPS 候选 0、3 条，其中 1 条匹配名称和地址。没有向模型转发网页，没有获得可展示的真实授权短评。
