# 多日行程编辑联调

对照产品方案 v6 的跨日拖动、锁定、预算和采纳后写入要求。[Wanderlog](https://wanderlog.com/travel-maps) 提供按天优化和地图站间信息，[TripGenie](https://www.trip.com/newsroom/tripgenie-new-features-2/) 支持多目的地定制。此次参考公开功能描述，未登录竞品做实机速度比较。

## C 接口

沿用 [多日 Agent](C-route-P1.md) 的 revisePlan 请求。arrange 是编辑涉及的完整日期列表，每个日期的 ids 是编辑后的中途站 ID 列表，不包含酒店、起点、返程站。下例只展示新增字段。

```json
{
  "arrange": [
    {"date":"2026-12-27","mode":"manual","ids":["gallery"]},
    {"date":"2026-12-28","mode":"manual","ids":["museum","park"]}
  ]
}
```

- 宿主可用 routes.day_edits.drag(route, 1, 1, 2, 2) 生成上述结构，天数、站序均从 1 开始，目标序号按移动后计算。示例要求原第一天为 park、gallery，第二天为 museum，且两天均提供 park 的有效候选。详见 tests/test_day_edits.py 的 test_cross_day。
- mode 选 fast 或 less_walk 可省略 ids，保留当前选点，分别优先缩短当天总耗时或步行距离。多天同时指定时按日期顺序比较各日目标。全程仍受预算、锁定、预约和返程限制，保留原有搜索边界。arrange 传字符串 reset 可恢复未结束日期的自动排序与选点。旧 move 命令与手排模式互斥。
- 成功读取 data.dayChanges，逐日展示前后站序、预计抵达时刻、风险，以及步行米数、费用分、余量分钟差值。失败时检查 canAdopt，若 preserved 为真则 proposal 是原预览，rejectedEdit 为失败试排。conflictHints 列举搜索中遇到的冲突，不承诺只改这一项就能满足所有条件。日期资料缺失、锁定或重复站直接拒绝。不得自动确认。
- 再次明确采纳后才写入 SQLite。重启需提供相同的可信地点与交通输入。自动优化可能改变未手排日期的可选点，需展示所有变化。

## 验证

在 C 仓库执行 python -X utf8 -m unittest discover -s tests -p test_day_edits.py -v。运行原多日命令并指定 --trip-db，可输入“第1天省时”“第1天少走路”“第1天第2站移到第1天第1站”“恢复自动排序”。原两日样例缺少公园次日开放时间和票价，因此拒绝跨日移动是预期行为。完整跨日成功算例见上述测试。所有价格和交通均来自合成样例。

未修改 Android。A 需把按天拖放与选择优化方式接入上述接口。地图实测需要宿主提供授权服务，候选地点名不能替代日期对应的营业与票价数据。
