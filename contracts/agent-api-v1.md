# Agent API v1（B · 假接口与离线后处理）

状态：**内存假接口 + 离线后处理**，位于 `memory/service.py`。不接真实 OCR 引擎、图像/语音/语言模型、网络、Android 收件箱或持久化；不计算路线；作品只生成占位可编辑页，导出返回 `not_connected`。

后续补充：`memory/ocr.py` 负责 OCR 后处理（文本规范化、长图分块坐标还原与重叠行合并），`memory/extract.py` 负责无模型时的本地草稿提取（来源回指、预约/取消/建议区分、无 GPS、重复照片、同名分支候选、意图）。`reconstruct` 可直接接收 `ocrChunks` 或从已保存文字自动生成草稿；仍不调用任何外部模型。

与本仓库既有 v1 `trip.json` 协议兼容：`AgentService.snapshot()` 可还原为既有 `version=1` 形状，供 `memory.visits`、`creative.guide`、`video.storyboard` 消费。新增对象和命令为增量协议，不改动已有字段语义。

## 1. 对象

| 对象 | 必需信息 | 关键约束 |
|---|---|---|
| Source | sourceId、owner、sourceType、receivedAt、timeRole、locationPrecision、status、assetIds、revision | `receivedAt` 与 `observedAt` 分开；`timeRole` 取 captured/imported/ordered/event/unknown；无定位允许 `location=null`，粗定位不得补写历史坐标；`scope` 默认 private；原始分享文字、规范化链接、摘要和来源失效状态保留 |
| Asset | assetId、sourceId、owner、kind、uri/text、hash、status、timeRole、revision | 原件与导入副本可追踪；`kind` 取 image/audio/video/text；重复分享按 owner+kind+hash 折叠；`tripId` 可空 |
| Intent | intentId、owner、statement、sourceIds、conditions、purpose、status、scope、revision | 原句与来源必填；状态 open/paused/completed/abandoned；与计划站分开；`tripId` 可空；`scope` 取 this_trip/global/once |
| Episode | episodeId、owner、tripId、place、assetId、status、share、tip、privateNote、claimIds、sourceIds、placeCandidates、revision | status 仅取 planned/candidate/visited/unknown/cancelled/skipped；**只有 visited 进入回忆/公开投影**；`share=true` 才允许公开 place、tip，且非 visited 不能 share=true；`privateNote` 永不进入非 private 作品；纯文字经历可显式 `assetId=null`，保留在已确认经历中；`placeCandidates` 保存同名分店/同名地点的未定位候选 |
| Claim | claimId、owner、episodeId、field、value、evidenceIds、sourceIds、status、confidence、revision | field 取 time/place/activity/amount/feeling/booking/companion/purpose；status 取 candidate/confirmed/denied/conflict；每条 claim 至少一条证据；证据类型必须能支持该 fact，如 order 只支持 booking/time/place/amount，image 不支持 feeling/amount；`confidence` 可选，缺省取证据最小值，仅内部保留 |
| Evidence | evidenceId、owner、sourceId/assetId、kind、locator、snippet、stance、confirmation、confidence、revision | 指向原句、OCR 区域、画面、音轨时间段或订单/支付；stance 取 supports/refutes；共同出现不必然互相证明；文本类需原句，OCR 需图片与框，图片/音频需 assetId；`confidence` 可选 0–1，仅内部保留，不展示为未校准的百分比 |
| Hypothesis | hypothesisId、owner、statement、useScope、companionScope、evidenceIds、basisClaimIds、alternatives、status、scope、confirmed、revision | 状态 candidate/enabled/disabled/denied；模型只可提出 candidate；只有 `explicit=true 且 confirmed=true` 才 enabled；依据 claim 被纠正/遗忘时自动停用 |
| Feedback | feedbackId、owner、targetType、targetId、action、before、after、presentedIds、scope、operationId、undone、revision | 只记录用户实际看到/选择的候选；未被展示过的素材不能算被拒绝；默认只影响当前作品，跨独立旅程需再次确认 |
| Work | schema=2、workId、owner、tripId、revision、graphRevision、audience、format、pageMm、pages、locks、status、needsReview、blocked、createdRevision | audience 取 private/friends/public，默认 private；公开投影先按 visited+share 过滤，不拷 privateNote；事实/权限变更后 `needsReview=true`，对外作品撤权后 `blocked=true`；切换受众必须重新过滤，不能直接复制私册 |
| Job | jobId、kind、operationId、inputDigest、baseRevision、status、attempts、owner、sourceIds、assetIds | `inputDigest` 由内容指纹（来源/素材 hash、原文/规范化链接）、目标旅程、处理步骤和版本组成；独立于用户数据版本；过期模型结果只能丢弃，不能覆盖新纠正；队列任务在来源/素材遗忘或导入撤销时取消 |

所有记录带 `owner` 与 `revision`。查询默认只返回当前 owner 可见内容；跨 owner 视为不存在。

## 2. 命令与版本规则

- 每次写命令带 `operationId`、`baseRevision`。当前服务用一个单调递增的图版本 `revision`（从 0 开始）做保守版本校验；`baseRevision != revision` 返回 `REVISION_CONFLICT`。
- 同一 `operationId`、同一命令与载荷重复提交，返回首次结果，不重复写入。同一 `operationId` 配不同载荷返回 `OPERATION_ID_REUSED`。
- 一条命令内部的校验与写入为一个事务：任一校验失败，不留下部分对象、版本或任务变化。
- 读取型命令 `suggest`、`revisePlan` 不递增版本；它们只生成提案，不写行程路线。
- 响应信封：

```json
{
  "ok": true,
  "command": "capture",
  "operationId": "op-1",
  "revision": 1,
  "changed": [{"type": "source", "id": "source-1", "revision": 1}],
  "unknowns": [{"type": "episode", "id": "episode-1", "field": "status", "reason": "需用户确认到访"}],
  "nextActions": ["recognize"],
  "data": {}
}
```

失败时抛出 `memory.AgentError`，`error.code` 为稳定错误码（如 `STORAGE_FULL`、`SOURCE_NOT_IN_INPUT`、`MISSING_EVIDENCE`、`UNSUPPORTED_FACT`、`SHARE_REQUIRES_VISIT`、`LOCKED_STOP`、`UNDO_CONFLICT`）。异步旧结果不是异常：`applyAsync` 返回 `accepted=false, reason="stale"` 并丢弃。

## 3. 命令（九个基础命令 + feedback 增量）

| 命令 | 输入要点 | 输出要点 | 失败/降级 |
|---|---|---|---|
| `capture` | owner、tripId 可空、原始分享文字/URL、assets 列表（uri/hash/kind/时间/位置）、可选 sourceId 追加 | 收件 Source/Asset（含 invalid 逐项列表）、识别 Job；重复内容折叠不新建素材 | 空间不足 `STORAGE_FULL` 且不保存；失效素材逐项列出且 `saved=false`，不假报成功；只给链接仅保存书签与文本资产，不声称已读正文 |
| `reconstruct` | 本次 sourceIds（必须属于本次输入）、可选 assetIds 限定、proposals、可选 ocrChunks/placeHints、可选 intents；省略 proposals 时走本地离线草稿 | 候选 Episode/Claim/Evidence/Intent；未归组项、重复照片、冲突、未确定项；本地草稿另返回 `ocr`、`excluded`、`cityHints`、`bookmarkOnly` | 校验来源归属→时间→证据类型；OCR 先做文本规范化、分块坐标还原与重叠行合并；整批失败不写入，可单独重试；状态由程序推导：预约订单→planned，取消→cancelled，visited 的模型建议最多降为 candidate/unknown；永不直接产生 visited；share 永远初始 false；同一截图可支撑多个不同地点，但同一 (assetId, place) 的重复照片会折叠；`placeCandidates` 多于一个时保留为未确定项 |
| `suggest` | 本次需求、愿望、候选地点/玩法（candidateId/place/sourceIds/intentIds）、锁定项 | 提案顺序、每站依据、route/budget=unknown、未确定项 | 无地图/路线服务时明确 unknown，不下“来得及”结论；候选无来源标记 unknown，不编造推荐理由；不写库 |
| `revisePlan` | proposalId 或 proposal、changes（order/move/add/remove/lock/unlock/replace）、可选 adopt | 新提案与差异后顺序、锁定保持、未确定项 | 锁定站不可移动/删除/替换（`LOCKED_STOP`）；冲突保留原提案；`adopt=true` 时明确 `adopted=false`，行程写入由 A/C 的 Trip 存储完成（本服务不直接改路线） |
| `correct` | targetType/targetId、changes、可选 scope | 新版本、受影响 claim/episode/hypothesis/Work、需重算列表 | 只能改用户可编辑字段；`share=true` 仅允许 visited；状态离开 visited 时自动收回 share 并阻断对外作品；依据变更停用依赖理解、标记相关作品需复核；旧异步结果版本过期后不能覆盖 |
| `undo` | targetOperationId | 新版本、恢复后的对象差异 | 目标操作之后相关对象又被修改时 `UNDO_CONFLICT`，不覆盖新工作；只回滚该操作触碰的对象，撤销路线不丢新收素材；撤销本身产生新版本 |
| `learn` | 明确陈述、至少一个 source/evidence/claim/feedback 依据、scope、用途/同行范围/有效期、explicit/confirmed | Hypothesis（默认 candidate，明确确认才 enabled）与未确定项 | 无依据 `MISSING_BASIS`；隐式行为不能启用长期偏好；已被否认的同一陈述不会被隐式重扫写回 |
| `forget` | targetType/targetId（source/asset/episode/claim/intent/hypothesis/work）、`purge` | 遗忘结果、级联受影响的 claim/hypothesis/Work/episode、取消的 Job、说明 | 删除 Source/Asset 时移除派生 Evidence/索引、取消未处理 Job、重算 Claim 并停用依赖理解；`purge=false` 保留拒绝记录，`purge=true` 清除目标记录；已导出独立文件无法远程收回，明确提示 |
| `compose` | tripId、audience、format（zine/guide）、episodeIds 可空、locks、可选 export | 可编辑 Work 草稿、被排除项、导出状态 | 非 private 只取 visited+share 且绝不包含 privateNote；无确认到访 `NO_CONFIRMED_CONTENT`；版面是第 1 周占位，正式 Zine/攻略版式由 C 适配；`export=true` 返回 `not_connected` 而非假报成功 |
| `feedback`（增量） | targetType/targetId、action（replace/keep/reject/export/edit/remove/highlight/unhighlight）、presentedIds、可选 before/after/reason/scope/explicit、`externalTarget`、`context` | Feedback 记录与新版本；默认只影响当前作品 | `reject/replace` 必须有 `presentedIds`，否则 `MISSING_PRESENTED_IDS`；候选未展示过返回 `NOT_PRESENTED`；`scope=global` 需 `explicit=true`，否则 `EXPLICIT_REQUIRED`；不自动启用长期 Hypothesis；`externalTarget=true` 仅支持宿主侧 work/recommendation id（如创作小刊的 IndexedDB Work），`context` 保留 layer/pageId 等来源信息 |

补充：`reconstruct` 的 `intents` 是可选增量字段，用于把用户原句/愿望落为 `Intent`（要求来源或证据）；`applyAsync` 为内部异步接缝，不列为公开第九命令之外的业务命令。`ocrChunks` 结构见下节，`placeHints` 为 `{place: [同名分支候选...]}`，只作为未定位候选，不自动选分支。

### OCR 后处理与本地草稿

`ocrChunks` 每项：

```json
{"sourceId":"source-1","assetId":"asset-1","page":1,"offsetY":0,
 "blocks":[{"rawText":"展览馆 预约成功","box":[10,10,200,40],"confidence":0.9}]}
```

- `offsetX/offsetY` 是该分块在长图中的偏移；还原后的绝对 `box=[x0,y0,x1,y1]`、`page`、原始 `rawText` 与规范化 `text` 一起保留。
- 重叠分块中坐标相交且文本相同/包含的行会合并，保留更长文本、较高置信度与并集框；不相似的相邻文本不会强行合并。
- 块按页、纵向、横向阅读顺序排序并生成行组；提取出的每条 Evidence 仍回指原句、OCR 区域或元数据。
- 本地提取只产生候选：预约/计划词→`planned`，取消词→`cancelled`，建议/攻略/推荐→`candidate` 且不产生 booking；愿望/条件落为 `Intent`（默认 `scope=this_trip`），不会写成 `visited` 或启用的长期 `Hypothesis`。
- 图片没有文字时不猜店名，保留为待处理素材；截图/票据的保存时间不作为出行时间，照片拍摄时间可作候选时间并以 `metadata` 证据回指；同一截图的多个不同地点可各自形成候选；同名分支保留在 `placeCandidates` 并列入未确定项。

### 异步结果

`capture` 创建的 `Job.baseRevision` 记录任务开始时的版本。`AgentService.apply_async_result({operationId, baseRevision, jobId, proposals, intents?})`：

1. `baseRevision` 必须等于当前版本，否则按普通冲突失败；
2. 若 Job 自身的 `baseRevision` 已落后于当前版本，结果被丢弃（`accepted=false, reason="stale"`），Job 标记 `discarded`，不修改任何记忆对象；
3. 仅当版本仍一致才校验并写入，写成功后 Job 标记 `done`。

这条规则保证“旧模型迟到结果不能覆盖用户新纠正”。

### 可选持久化

`AgentService(..., storage_path=PATH)` 是宿主可选的私有 JSON 持久化：

- 写命令在校验、写入和生成响应后、返回前原子落盘（同目录临时文件 + `os.replace`）；落盘失败会回滚内存状态并返回 `PERSISTENCE_FAILED`，不假报保存成功。
- 重启加载同一路径后，revision、对象、Job、Feedback、操作回执与撤销记录保留；重复 `operationId` 仍返回首次结果。
- `suggest`/`revisePlan` 只读提案不持久化，重启后需重新生成；JSON 文件应由宿主放在私有目录，不提交仓库，也不存 API Key。
- 文件损坏或 schema 不符时构造失败（fail-closed），不会覆盖原文件。

### 可选推理适配器

`memory/inference.py` 提供硅基流动适配器（独立于 `AgentService`，不自动调用）：

- `SILICONFLOW_API_KEY` 由服务端环境或构造参数提供，不写入仓库、日志或异常；无密钥构造即 `MISSING_API_KEY`。
- 每次 `chat`/`analyze_images`/`transcribe` 必须显式 `allow_cloud=True`；图片只接受 `data:image/...;base64` 或 `https://` 引用，拒绝本地路径；不存在静默供应商回退。
- 模型返回的 JSON 只是候选，宿主仍须以 `proposals` 交给 `reconstruct`，由程序校验来源、事实类型与版本后再写候选记忆。
- 当前环境没有 `SILICONFLOW_API_KEY`，真实云端调用未验证；离线测试使用注入 transport 校验请求结构、授权与错误。

### 与创作小刊衔接（`memory/creative.py`）

- `creative_snapshot(service, trip_id, owner=..., media=[...])` 输出 C 的 Studio 可消费的 v1 形状：包含 `revision`、`assets`、`episodes`，可合并宿主提供的 `media` 索引，并设置 `blocked/needsReview`。默认不含 `privateNote`；只应把宿主确认可用的素材放进 media。
- `record_zine_feedback(service, work_id, records, owner=...)` 把小刊本地记录（`action=replace/highlight/unhighlight`、`from/to`、`presentedIds`、`layer/pageId`）写成 B 的 Work 级 Feedback；`work_id` 是宿主侧 IndexedDB Work 时使用 `externalTarget`，不会自动形成长期偏好。
- `enable_zine_preference(service, preference, owner=..., feedback_id=...)` 仅在用户明确“以后私册也推荐类似光色”后，以对应 Feedback 为依据调用 `learn`，创建 `useScope=private_zine`、`scope=global`、已确认启用的 Hypothesis；语句只使用结构化光色/比例描述，不复制私人手记。
- `forget_zine_preference()` 停用/清除该理解；`zine_preferences()` 列出当前 owner 的 private_zine 理解。
- `AgentService.snapshot()` 增加 `revision`；`list_objects()` / `get_operation()` 供宿主桥接和幂等适配使用，仍按 owner 过滤对象。

### 可选本地引擎（无需云端 Key）

- `memory/ocr.py`：`RapidOcr`（RapidOCR/ONNXRuntime，中文，可选本地依赖）与 `TesseractOcr`（本机 Tesseract + 语言包）。输入是宿主明确选择的图片字节，输出 `ocrChunks` 交给 `reconstruct`；缺引擎/语言包分别报 `OCR_ENGINE_MISSING`/`OCR_LANG_MISSING`，不联网、不静默换引擎。本地已下载 RapidOCR 并用合成中文截图验证真实识别结果。
- `memory/media.py`：`FFmpegMedia` 用本机 ffmpeg 从选定媒体字节提取 16 kHz 单声道 WAV 或代表帧（带近似时间码）；缺 ffmpeg 报 `FFMPEG_MISSING`。本地已下载 ffmpeg 并用合成音视频验证。
- `memory/speech.py`：`VoskSpeech` 用本机 Vosk + 中文小模型转写 WAV/ffmpeg 提取的音频；缺引擎/模型报 `SPEECH_ENGINE_MISSING`/`SPEECH_MODEL_MISSING`，不把未处理音轨写成引语。
- 这些工具/模型放在仓库外的本地目录（开发机 `.tools/`，已被本地 exclude，不提交）；可用 `TESSERACT_CMD`、`FFMPEG_CMD`、`VOSK_MODEL_PATH` 指定安装位置。CI/无引擎环境的相关真实引擎测试会自动 skip，边界失败测试仍执行。

## 4. 样例与测试

- 合成命令样例：[test-fixtures/agent-week1.json](../test-fixtures/agent-week1.json)（capture → reconstruct → correct → learn → compose）。
- 原有样例：[test-fixtures/trip.json](../test-fixtures/trip.json) 未改。
- 运行：仓库根 `python -m unittest discover -s tests -v`；独立 22 项 B 验收输出 `python -m memory.acceptance`（JSON），当前结果见 [test-fixtures/memory-acceptance-22.json](../test-fixtures/memory-acceptance-22.json)。
- 实现：`memory/models.py`（对象定义）、`memory/service.py`（接口与可选持久化）、`memory/ocr.py`（OCR 后处理）、`memory/extract.py`（离线草稿提取）、`memory/inference.py`（可选硅基流动适配器）、`memory/acceptance.py`（22 项独立验收）、`memory/__init__.py`（兼容导出与既有 `visits`）。

## 5. 明确未接入（当前边界）

- 硅基流动云端识别/转写/语言模型实机调用尚未验证（无 `SILICONFLOW_API_KEY`）：适配器代码在 `memory/inference.py`，离线 mock 测试通过；本地 RapidOCR 中文 OCR 与 ffmpeg 音视频提取已真实运行验证；链接正文抓取按产品首版约定仍不做。
- Android 收件箱/持久化/系统分享（成员 A）；main 已有 A 的原生收件箱与 C 的路线适配；`develop` 的 `routes/app_api.py` 有 B 桥接但仍使用无持久化的 `AgentService()`；Android 与服务端 B 的同一实例/重启恢复仍需 A 接入 `storage_path`。
- 地点/玩法数据、真实路程、排队/预算重排与行程写入（成员 C）；`suggest`/`revisePlan` 的 route/budget 为 unknown，adopt 不写 Trip；调用方应走 C 的 RouteAgent/TripCommands 适配入口。
- Zine/攻略正式排版、渲染与导出（成员 C）；`compose` 仅占位页。
- 产品基线引用的 `docs/途拾记-v6-验收样例.json` 仍不在任何分支；[memory/acceptance.py](../memory/acceptance.py) 的 22 项是 B 按已写明要求自建的独立合成验收，结果在 [memory-acceptance-22.json](../test-fixtures/memory-acceptance-22.json)，不冒充缺失的官方 v6 夹具。
