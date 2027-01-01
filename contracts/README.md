# v1 联调协议

[test-fixtures/trip.json](../test-fixtures/trip.json) 是合成数据，仅打入 debug。UTF-8，version 为整数 1，tripId 和 city 为字符串。assets 是不含路径的素材 ID 列表。episodes 按经历顺序排列。

每项 episodeId 在旅程内唯一，place 为展示名，assetId 引用一条主证据。status 可取 planned、candidate、visited、unknown、cancelled、skipped。仅 visited 可进入回忆。share 为布尔值，明确为 true 才允许公开 place、tip。privateNote 永不对外。视频草稿仅供本人，durationMs 单位毫秒。

路线接口输入按顺序的各站停留分钟、相邻段分钟和可用分钟。负结果表示超时，缺段拒算。后续多证据、反馈和模型接口先补样例、兼容说明和测试再合并。

## Agent API（B · 假接口、OCR 后处理与离线草稿）

成员 B 在 `memory/` 增加 Source、Asset、Intent、Evidence、Claim、Episode、Hypothesis、Feedback、Work、Job 的数据定义，以及 `capture / reconstruct / suggest / revisePlan / correct / undo / learn / forget / compose` 的内存假接口。全部写入带 `operationId` 与 `baseRevision`，重复操作幂等，异步旧结果按版本丢弃；模型只能提出候选，不能直接写入已到访或启用的长期理解；`privateNote` 不进入非 private 作品，非 visited 不可进入回忆或公开投影。

本次为增量协议：既有 v1 `trip.json` 字段与消费方（`memory.visits`、`routes.remaining_minutes`、`creative.guide`、`video.storyboard`）不变，`AgentService.snapshot()` 可还原 v1 形状。完整字段、命令与失败行为见 [Agent API v1](agent-api-v1.md)，合成样例见 [agent-week1.json](../test-fixtures/agent-week1.json)。

当前未接入云端硅基流动实机调用（无 Key）、Android 收件箱（A）、路线与行程写入（C）、正式排版渲染与导出（C）。`suggest`/`revisePlan` 的 route/budget 返回 unknown，`compose` 仅生成占位页且导出返回 `not_connected`。本地 RapidOCR/ffmpeg/Vosk 适配器与可选私有 JSON 持久化已实现并实测。

B 另提供 `memory/ocr.py`（文本规范化、长图分块坐标还原与重叠行合并，以及可选本机 `RapidOcr`/`TesseractOcr`）、`memory/extract.py`（无模型时的本地候选草稿：来源回指、预约/取消/建议区分、无 GPS、重复照片、同名分支候选、意图）、`memory/media.py`（可选本机 ffmpeg 音频/代表帧提取）、`memory/speech.py`（可选本机 Vosk 离线转写）、`memory/creative.py`（创作小刊 snapshot/media/revision 桥接、Work 级 Feedback 与 private_zine 偏好）、`memory/acceptance.py`（22 项独立合成验收，`python -m memory.acceptance` 输出接口结果，当前结果见 [memory-acceptance-22.json](../test-fixtures/memory-acceptance-22.json)）、`memory/inference.py`（可选硅基流动文本/图文/语音适配器，需显式 `allow_cloud=True`）以及 `feedback` 增量命令。`reconstruct` 可直接接收 `ocrChunks`/`placeHints` 或在省略 `proposals` 时走离线草稿；`placeCandidates` 为同名地点的未定位候选；同一截图可支撑多个不同地点，同一 `(assetId, place)` 的重复照片折叠。`AgentService(storage_path=...)` 可选私有 JSON 持久化，落盘失败回滚并报 `PERSISTENCE_FAILED`。本地已实测 RapidOCR 中文 OCR、ffmpeg 提取与 Vosk 转写链路；云端适配器无 Key 未实调。官方 `docs/途拾记-v6-验收样例.json` 仍缺失，这 22 项不冒充该夹具。

纯文字经历的 assetId 允许显式为 null，保留在已确认经历中，分镜跳过无图项。非空 ID 必须引用 assets。对外 Zine 只展示获授权的地点和推荐语，不附原始证据图片。重复选择同一经历时保留首次位置。
