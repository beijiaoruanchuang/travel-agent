# 途拾记 · 交互路线地图

参考 [Polarsteps](https://www.polarsteps.com/travel-planner/ai-trip-planner) 的个人旅行规划和[圆周旅迹](https://www.pitravel.cn/ourblog/detail?blogId=66)的地图选点。示例采用 OpenStreetMap，地点坐标采用公开的[鼓楼](https://en.wikipedia.org/wiki/Drum_Tower_and_Bell_Tower_of_Beijing)、[北海](https://en.wikipedia.org/wiki/Beihai_Park)、[景山](https://en.wikipedia.org/wiki/Jingshan_Park)、[故宫](https://en.wikipedia.org/wiki/Forbidden_City)参考位置。示例虚线仅表示游览顺序，未计算交通或确认入口。

## 前端

在 C 仓库运行 python -m routes.desktop_bridge --port 8787，打开 http://127.0.0.1:8787/map 。Android 模拟器通过 http://10.0.2.2:8787/map 访问。仅本地联调，不对公网开放。A 可从路线页打开此页面。未改 Android 客户端。

桌面拖动地图、滚轮缩放，手机双指缩放。点击列表定位，拖动两个中途站标记或列表手柄换序，起终点固定。选“在图上加一站”后点击地图命名。手机端顶部短横展开面板。草稿仅当前页面有效，刷新后重置。简洁图与街区图均为同一底图，切换对比度。底图需联网。

python -m routes.export_map ../../outputs/途拾记-交互路线地图.html 可导出单文件版。直接打开支持示例站序和自选点编辑。在线规划需从服务页面进入，运行服务的进程需配置 AMAP_WEB_KEY。后端处理[高德静态底图](https://lbs.amap.com/api/webservice/guide/api/staticmaps)请求，使用 GCJ-02 路线与标记。示例 WGS84 点不上传高德。真实预览按站点 ID 提交 order，重新计算时间、费用和路线，支持撤销。页面无高德权限时保留示例。会话限 32 个，服务重启清空。

## 多日逐站续排

TripCommands.multiday 增加 leaveStop 操作，沿用账号、行程、双版本与操作 ID。必填 stopId 和带时区 departure。只接受当前第一未完成站。可填 variableFen（当日累计费用，不含固定费）和 walkMeters（当日累计步行），缺项沿用计划估算并标记。随后 suggest 和确认采纳使用最新版本号。离站事实不能被撤销。finishDay 的 spentFen 为当日全部实际费用，已报离站会合并，不推断其他站到访。原多日 CLI 可加 --leave-stop park 2026-12-27T10:55+08:00 --operation-id leave-1。原计划需已确认采纳。

候选班次中 cancelled 为 true 的班次不参与规划。晚点后仅对提供的后续时刻试排，dayChanges.connections 包含前后发车时间。不代表查询了实时余票或执行了改签。多日命令暂未接入单日地图页面。

## 验证范围

tests/test_desktop_bridge.py 覆盖资源加载、按稳定 ID 改线、非法顺序、重试与撤销。tests/test_day_progress.py 覆盖重启续排、实际费用与步行、取消班次、超时和撤销边界。浏览器检查使用禁用 GPU 的 Chrome 和模拟触控。未进行 Android 真机或使用真实高德密钥的端到端验证。
