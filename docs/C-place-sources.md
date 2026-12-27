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

## 动态步行预览（C 内部接口）

运行 python -X utf8 -m routes.city_walk，通过进程 AMAP_WEB_KEY 或隐藏输入提供密钥。命令使用北京万宁桥、银锭桥和两个公开类别查询。网络预算为 2 次锚点检索、2 次关键词检索、最多 17 次有向步行请求。每次网络调用前间隔 1.1 秒，供本地验证。坐标仅用于本次请求，禁止把原始响应提交仓库。

shortlist 按高德 ID 合并重复项，保留同名分店。根据地点分类过滤，使用相对两端的近似距离和缩小范围，最多两类各两项。这个局部筛选可能漏掉隔河但实际更近的店。generate 对每个单站及跨类别的两站组合正反向试算。WalkingSnapshot 只在本次步行比较中复用同一有向路段。核对直达、截止和 maxDetour 后交给 recommend，按目标、有效偏好和绕路比较。当前只表达类别目标，无法证明窗光、可拍照等具体条件。未关联个人愿望 ID，显式必做项无法对应时不给提案。

输入是两类均为软目标的演示，时间不足可以只选一类。起终点由调用方映射 start/end。只解析同一当地日期的单段 HH:MM-HH:MM，等开门计入行程，关门前须结束停留。多段、跨夜、跨日及缺失字段均待核实。即使有营业字段也不承诺开放。费用未知不可当成免费。外层 preview_only，缺路段或冲突见 trials，首选 suggestion 为空时不生成替代时间。此流程不经过写入接口。

下一步把串行验证工具和 Android 请求链路分开。先呈现可浏览的候选，再优先查最有价值的组合，限制等待时间，并在用户换起点或撤销后取消旧请求。

## 体验证据与分店复核

运行 python -X utf8 -m routes.web_evidence --probe 核对登记的政府网页。只读固定网址，不跟随重定向，不持久化原文。markers_found 仅表示同页出现名称、地址和关键词，无法说明正反语义或当前营业。输出中的 leads 是同句词语共现，缺少对应句时可为空。不可自动升级为已确认。

可选 python -X utf8 -m routes.web_evidence 北京市 广福观 使用进程 QIANFAN_API_KEY 调用[百度千帆网页搜索](https://cloud.baidu.com/doc/qianfan/s/nmweljpt3)。仅传公开城市与公开地点名。搜索摘要可能包含否定、旧闻、同名分店或错误，结果只进入人工复核。无密钥返回 missing_key，不回退到非授权接口。未连接系统搜索 UI。

routes/experience_sources.json 为 C 维护的内部调研记录。ExperienceGraph 按店名索引分店，关联体验、特征、URL 和复核期限。正向证据需名称、区和地址匹配，reviewed 且处于复核日到到期日前，按计划离站日复查。日期是编辑复审策略，不是官方有效期。historical 只作历史线索。conflict 对同类地点暂缓推荐，不推断永久停业；解除前人工重审。北京荷田书苑同名同址的住宿服务记录和书店类别存在冲突。历史文创资料不证明鲁迅书店当前活动，广福观石门额不证明允许入内摄影。

调用 routes.city_walk.generate 时，C 将有效特征与 B 提供的授权偏好匹配，按站点返回与当次推荐相关的证据。候选集生成后本地重排，不将个人记忆发给搜索商。尚未做自动语义核验、分店别名推理和长期图数据库。待 A 在私人预览中展示来源、待核原因，B 负责授权与纠正快照。

### Windows 本地联调

在 C 仓库根目录使用 PowerShell 7 执行以下命令。仅传公开地点和城市，禁止传用户原句。

~~~powershell
& ./routes/search-public.ps1 北京市 广福观
~~~

入口优先使用当前进程 QIANFAN_API_KEY，也可读取当前 Windows 用户加密的 .env.qianfan.dpapi（Git 已忽略）。若密钥只设置在其他窗口，在该窗口切到 C 仓库后运行以下命令可创建本地加密文件。不要提交或分享文件。

~~~powershell
ConvertTo-SecureString $env:QIANFAN_API_KEY -AsPlainText -Force | ConvertFrom-SecureString | Set-Content -Encoding ascii -LiteralPath .env.qianfan.dpapi
~~~

脚本退出时恢复原进程变量。missing_key 表示当前进程没有配置，unavailable 表示网络、鉴权或响应异常，empty 表示无网页结果，no_match 表示有网页但未检出同句线索，review_required 表示有待核实线索。后两者的 referenceCount 为接口返回的参考记录总数。摘要不自动成为推荐证据。

交互终端也可运行 python -X utf8 -m routes.web_evidence --prompt 北京市 广福观 进行单次隐藏输入，不保存 Key。若标题包含地点名，允许摘要中的体验词成为待核线索；否则要求同句出现。结果可能有同名、否定或历史活动，仍须复核。

## 路线与网页检索联调

仓库根执行 python -X utf8 -m routes.city_walk --quick --tomorrow --web 。高德和千帆分别读取 AMAP_WEB_KEY 与 QIANFAN_API_KEY，终端缺失时按提示隐藏输入。不要将密钥写进命令。关闭 --web 后不发起千帆请求。--tomorrow 指北京时间次日 14 点，仅用当前步行估算，忽略并隐藏当日营业字段。--quick 每类取一家，可能漏掉更优分店；比较两条单站及两条双站路线，最多 4 次高德地点、7 次步行、2 次千帆。完整模式仍最多 17 次步行。次数上限并非延迟承诺，当前命令串行执行。

webReview 与 suggestion 分开。仅检索前两个不同的公开店名，复用同名结果但逐站核地址。按去除常见追踪参数和片段的 URL、完全相同的长摘要去重。标题或摘要须出现完整分店名称或紧邻的品牌和分店名。name_only 与 name_address 都是文本线索，不能证明真实业态或当前营业。以查询日为基准，超过 90 天标记 historical，未知与未来日期分开处理。90 天是本地筛查策略。仅近期、名称和地址共现的 HTTPS 记录中的预约、闭店和搬迁关键词触发复查提示，仍可能包含否定句。普通 HTTP 不提供点击链接。每站返回前三条供复核。不同域名不代表独立证据，检索无命中不表示商户不存在。

本轮不自动改写体验图谱、事实、个人偏好或路线。网页检索失败时仍返回已有地图预览。优先补充有授权的商户分店目录与入口依据，后续由 A 将网页检查移到可取消的后台请求。
