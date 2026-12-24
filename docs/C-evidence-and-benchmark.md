# 途拾记 · 口碑证据与路线对照验收

## 产品判断

当前已支持北京可匹配的公共起终点、最多两个动态体验站和末段公交地铁比较。固定步行快照可另行比较最多六个中间站。真实路线采纳、手机重开和现场改道仍待整体验收。详见[第 23 轮审计与北京六项实测](C-audit-2026-12-24.md)。以下是公开能力对照，未在竞品客户端实测。

|参照|公开能力|先补的差距|
|---|---|---|
|[Wanderlog](https://wanderlog.com/travel-maps)|地图行程、路段距离和时间、顺序优化|把同一批多站结果交给 A 拖动、锁定和重算，断网能看已保存计划|
|[Mindtrip](https://mindtrip.ai/what-mindtrip-does)|地图收藏、个性化探索、协作和行中管理|将历史收藏、分店和当前行程真正打通，验证更正后能跨会话生效|
|[TripGenie](https://www.trip.com/newsroom/tripgenie-new-features-2/)|多目的地、节奏选择、预订、提醒与协同编辑|先让预约、实际进度、返程和公共交通共同约束改道|

## 可验证的优势假设

同一组北京地点，先排 3–6 个体验点和一个返程点。中途新增 40 分钟排队，用户纠正“喜欢窗光，书店只是陪朋友去”。比较地图最短时间、加入体验依据、再加入本人已确认纠正三种方案。单独记录是否保住唯一拍摄机会、是否需要重复解释、是否有更短且同样合适的替代。撤销改道后仍保留排队，撤销偏好后旧理由消失。不要让“纠正”强制改变首选，若硬约束决定结果，应说明为何没有更换。

同一时段、相同起终点和预算，随机展示去品牌方案，与竞品做两轮实走。第一轮只给本次要求，第二轮在竞品中也明确提供纠正，区分“少重复输入”和“路线本身更好”。记录接受率、改动次数、步行分钟、迟到、找错门、来源失实、首张可编辑行程耗时。竞品不支持某操作记缺项，不能直接判失败。未经实际对照不得宣称领先。

## 怎样呈现真人体验

[携程银锭桥点评页](https://you.ctrip.com/sight/beijing1/107582.html)有游客提到桥西岸的构图位置。可供编辑实勘选点，不能据此承诺人流或天气。产品优先显示“在什么时段、哪个位置、做什么、可能遇到什么”，显示来源和日期。对立意见按时段并列，不用两条留言计算好评率。

|来源|允许进入的流程|
|---|---|
|本人或同意发布的同行者|A 提供行后可跳过的单句补充，B 核对到访及撤销，C 按同一分店投影授权文本。分享地点、公开短评、允许模型处理分别确认。|
|[美团技术服务合作中心](https://open.dianping.com/)|先申请并核对合作商户范围、用户展示和模型处理许可。不得假定可以读取任意店全量评论。|
|[Google Places](https://developers.google.com/maps/documentation/places/web-service/policies)、[Tripadvisor](https://tripadvisor-content-api.readme.io/reference/getlocationreviews)|独立适配，先核对署名、展示、存储与加工要求，不将第三方评论套用为第一方投稿。|
|千帆网页搜索|仅筛选搜索线索。网页作者身份、到访、分店、发布时间和否定语义可能不确定。未获得相应用途权限的内容不进入模型或转载流程。|

## C 的接口与验证

- routes.opinions.public_tips 从调用方传入的最新已审核投稿重建视图。要求 branchId、contributionId、status=visited、active、moderated、allowQuote、observedOn、publicTip。仅取近 90 天最多三条，缺失或重复 ID 保守排除。每次展示前重新读取授权，不保存原文副本。与朋友攻略的 share 标记独立。
- contributed 额外要求 allowModel。传入前需由调用方完成内容审核及去身份化。正则遮蔽只能作补充。模型只收公开地点和编号文本，不发送用户画像、原图或路线。当前未接入真实投稿存储。
- python -X utf8 -m routes.check_opinions --model ernie-4.5-turbo-32k 仅调用一次文本生成，三条合成短评。追加 --public 北京市 银锭桥 切换为一次公开检索，最多一次模型调用。通过隐藏输入或 QIANFAN_API_KEY 鉴权，模型需在账户实际可用。参见[千帆鉴权](https://cloud.baidu.com/doc/qianfan-api/s/vmwbl43ut)与[文本生成](https://cloud.baidu.com/doc/qianfan-api/s/wmwbl48n4)。
- python -X utf8 -m routes.city_walk --quick --tomorrow --web --model ernie-4.5-turbo-32k 仅在确认允许模型加工的场景启用。每站最多三条候选，单路线最多两次生成，每次上限 800 输出 tokens。未启用时维持原筛查。错误时保留地图结果。
- 摘要只回传来源、身份匹配、时间词和主题等结构化线索，不展示整条评论。逐字片段、来源编号、时间词和标签均做校验。检查不能保证语义正确，尤其是反讽、断句、否定范围、同名店和过时信息。模型输出不改写图谱、用户记忆或硬约束。mixedTopics 只表示存在不同观点。

## 硅基流动模型选择

- python -X utf8 -m routes.check_opinions 默认用硅基流动 Qwen/Qwen3.6-35B-A3B 检查合成文本。通过 SILICONFLOW_API_KEY 或终端隐藏输入提供凭据。切换模型可追加 --provider siliconflow --model deepseek-ai/DeepSeek-V4-Flash。单独传 --model 保留千帆旧行为。
- python -X utf8 -m routes.city_walk --quick --tomorrow --web --provider siliconflow 需要高德 AMAP_WEB_KEY、千帆检索 QIANFAN_API_KEY 和硅基流动推理凭据。仅在已确认允许向该服务发送摘要时使用。只传 --web 维持本地筛查。无推理凭据或模型失败时保留路线，不向其他服务重试。见[对话接口](https://docs.siliconflow.cn/docs/api/chat-completions-post)。
- python -X utf8 -m routes.compare_opinions 每次发起四次生成，可能计费。两组合成输入覆盖时段冲突、否定、错误分店与指令干扰。按来源、主题、方向和时间词比较本地校验后的集合，同时查看 rejected。首次两款各漏掉一条，Qwen 单独诊断复现引用东街店却指向西街店编号。补充禁止重新编号后，两款单次复测均命中 4 条，无多报和拒收。Qwen 分别耗时 2.69 / 1.74 秒，DeepSeek V4 Flash 为 4.59 / 2.81 秒，暂选前者。样本用于调整提示，不能推断真实质量或长期延迟。下一轮需独立授权样本、人工标注和多次计时。
