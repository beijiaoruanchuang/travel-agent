# 路线 P1 验收与原方案复核 · 2026-12-26

代码 693ba4a，feature/route-creative。对照[产品与开发方案](产品与开发方案-v6.0.md)第 102–123、232、249 行和成员 C 交接第 3–5 节。仅修改 C 的 routes、tests 和文档。

## 可重复验收

从 C 仓库根目录运行，使用合成日程、合成票价、合成交通。请选择新的测试行程 ID，避免覆盖已有方案。

```powershell
python -X utf8 -m unittest discover -s tests -p test_route_p1.py -v
New-Item -ItemType Directory -Force private-data
python -X utf8 -m routes.multiday test-fixtures/route-multiday.json --owner local --trip-id test-two-days --trip-db private-data/trips.sqlite
python -X utf8 -m routes.trip_cli --owner local --trip-id test-two-days --trip-db private-data/trips.sqlite
```

第二条 Python 命令需要输入“确认采纳”才会写入行程。实测临时库保存 12 月 27–28 日两天，预算 200 元，预计 195 元，剩余 5 元。测试将预算调整为 230 元后，第一天从公园改选画廊，全程预计 225 元。以上为算法算例，未接铁路余票与预订。仅在明确配置 --beijing 时使用授权地图补齐缺失路段。

## A/B 联调

- 宿主根据行程类型选择 TripCommands.multiday(service, store, owner, trip_id, data, provider_factory=..., memory=...)，沿用 execute(command, payload)。data 格式见[两日样例](../test-fixtures/route-multiday.json)，由宿主提供当次核验的日期、站点、开放时间、住宿衔接、票价与时刻。地图工厂每次提供新实例。memory 传同一账号、旅程的 AgentMemory。多日路线由 C 适配器处理，B 原服务不变。
- 每次带 owner、tripId、operationId、baseRevision（B）、tripRevision（行程库）。suggest 返回 data.proposal、data.canAdopt。revisePlan 携 proposalId 和 budgetFen 或 move（id、date）重算。只允许换到已给出该站资料的日期，必去锁定日和预约受保护。每次新预览替换上一次。
- 用户确认后 revisePlan 携最新 proposalId、confirmationId、adopt=true。五分钟内重新计算并比较结果，价格、时间、版本或记忆变化时需重审。重复提交同一保存请求返回原回执。undoTrip 的 target 指向最新写操作。只读重开用 TripStore.read，重新规划需宿主再次提供候选与交通，恢复预算和选定日期并检查锁定项。禁止混用单日进度接口。
- 单日 route.risk 和多日 route.days[].risk 给出关键约束、余量和 10/20/30 分钟假设下的超时分钟。固定行驶时长，等待可吸收延误。定班车先扣乘车缓冲，后续风险从班车发车重新独立计算。最紧余量不足 10 分钟标 tight，10 至不足 30 分钟标 watch，阈值是展示规则。关闭时间只在有数据时参与。无解查看 rejected，单日缺路程不输出准点结论。未引入实时拥堵分布或通知。
- “北海公园不去了，合照还想拍”在非锁定可选站试排。支持合照、古建筑、书画、钱币、慢跑和题字。先找已有候选，必要时最多检索两个已核验公开名称。按区县、地址和有效期匹配，再核验交通、步行上限、保留站和时间。一次比较最多三个可行选项。无依据保留原方案等待用户决定。改动仍是预览，可撤销。此项用测试交通和模拟地点解析验证，未实测现场取景。

## 资料与来源

[玩法索引](../routes/experience_sources.json)有 13 条资料，8 条 reviewed 覆盖 7 处。另有 3 条待核、1 条冲突、1 条历史记录。拍摄建议依据[景山寿皇殿视角](https://gygl.beijing.gov.cn/xxgk/xxgk_gyxx/202405/t20240506_3661462.html)，建筑建议依据[北海公园](https://gygl.beijing.gov.cn/mlgy/mlgy_lsmy/201911/t20191129_732583.html)和[恭王府博物馆](https://wwj.beijing.gov.cn/bjww/wwjzzcslm/1737418/1738088/1742745/545949/index.html)。取景构图是产品建议，旧活动信息不代表当日开放。

[公开点评索引](../routes/public_reviews.py)从 2 处 4 条扩至 7 处 12 条。新增携程[北海公园](https://you.ctrip.com/sight/beijing1/232.html)、[恭王府](https://you.ctrip.com/sight/beijing1/5174.html)、[广福观](https://you.ctrip.com/sight/beijing1/132934.html)、[什刹海风景区](https://you.ctrip.com/sight/beijing1/140172.html)、[中国国家博物馆](https://you.ctrip.com/sight/beijing1/62722.html)。依据公开页面整理游客观点摘要，含日期和景点页链接，超过 90 天标历史，不推断当前客流或预约状态。链接指向动态列表，原评论可能移位。两类索引覆盖地点不同，不能相加当作独立地点数。

## 离原设想还有多远

|原目标|可验证现状|下一项验收|
|---|---|---|
|一片街区 12–20 处可体验地点|7 处分散在北京，来源覆盖少，未完成实勘|集中补一片街区，逐点核实玩法、费用、时段、核验人和使用范围，分开统计点评命中率|
|多日可改、可走、能恢复|可采纳、改预算、按已有日期选项移动、撤销及离线查看。最多 7 天，每日最多 6 候选、3 个中途站，有限搜索|补跨日执行进度、当天晚点联动次日、换乘失败后的下一班和住宿重算。A 对接拖动与恢复|
|记忆驱动且少输入|支持经确认偏好与固定体验表达，多日仍依赖结构化数据|从授权收藏和旧行程直接形成候选，验证“像上次那样”及纠错后改线；B 提供可追溯引用|
|行中找回个人理由|可展示公开玩法、短评和风险，未验证手机在站触发|A/B/C 联调手动选站或授权前台定位后只显示一条个人参考，撤权即消失|
|出行回到个人作品|本轮没有实现创作导出，creative 目录仅有初始化文件|独立开发 Zine、朋友清单、渲染和隐私复核，禁止把 planned 写成 visited|
