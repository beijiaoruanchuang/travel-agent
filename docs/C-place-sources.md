# 地点扩展与体验证据方案

## 当前可重放

运行 python -X utf8 -m routes.place_search 北京市 书店 --size 25 --summary。隐藏输入 Key 或设置进程 AMAP_WEB_KEY。去掉 --summary 查看当页，--page 2 请求下一页。只发公开城市与关键词，每次一页。结果按本页 providerId 去重，同名分店分开。非空字段统计不能证明值正确。营业时间保留原文，人均消费不可充当门票。限流或网络错误与空结果分开。尚未接入手机或自动排行程。

## 建议的调用顺序

1. A 从当前地图或行程拿城市、时间与位置授权，拒权可手选区域。B 只向 C 给当次可用的结构化目标和证据引用。C 将“陪同学毕业拍照，我喜欢窗边自然光”拆成可公开检索的地点类别与只在本地使用的拍摄条件，不发送整句、身份或历史轨迹。
2. C 通过[高德地点检索](https://lbs.amap.com/api/webservice/guide/api/newpoisearch)按城市、附近或沿途召回。先去重、核对分店与入口，再选少量候选查路程。结果只供当次展示，遵循[高德协议第 7.3 条](https://lbs.amap.com/pages/terms/)，未经许可不镜像到自建库。
3. 仅在会影响首选时补查[百度千帆搜索](https://cloud.baidu.com/doc/qianfan-api/s/Jmwbl4qxs)。预约和临时闭馆优先场馆公告；窗光和机位用本人收藏或有授权的现场记录。核对分店、发布时间、适用日期、证据种类。只有摘要时标待核。证据不全仍可列备选，不能承诺开放、允许拍摄或赶得上。
4. 初期用关系表实现图关系。Place、Entrance、Activity、Condition 各有内部 ID。关系记录主语、谓词、宾语、来源链接或证据 ID、适用时段、核验时间、有效期、使用权限、状态。场馆与入口分离，连锁分店不能只凭名字合并。B 维护个人偏好和撤销，C 只持有授权范围内的查询结果。撤权、过期或纠正后重算。可用 [Wikidata](https://www.wikidata.org/wiki/Wikidata:Data_access) 的开放结构化资料补充别名、类别及文化关联，另核验图片版权。
5. 海外可另做 Google Places 提供方。按[具体服务条款第 15、16 节](https://cloud.google.com/maps-platform/terms/maps-service-terms)和[展示政策](https://developers.google.com/maps/documentation/places/web-service/policies)区分标准 API 与 UI Kit。不要将标准 Places 内容叠加在高德图上。先验证实际目标地区的字段覆盖、可访问性、费用与授权。

## 验收

同一批真实任务对比只有地图、地图加公开来源、再加本人纠正。记录前五项有效地点数、分店误匹配、推荐理由能追溯比例、额外追问数、调用量和延迟。硬约束冲突、泄露私密信息和撤权后仍展示须阻止发布。
