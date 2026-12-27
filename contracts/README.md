# v1 联调协议

[test-fixtures/trip.json](../test-fixtures/trip.json) 是合成数据，仅打入 debug。UTF-8，version 为整数 1，tripId 和 city 为字符串。assets 是不含路径的素材 ID 列表。episodes 按经历顺序排列。

每项 episodeId 在旅程内唯一，place 为展示名，assetId 引用一条主证据。status 可取 planned、candidate、visited、unknown、cancelled、skipped。仅 visited 可进入回忆。share 为布尔值，明确为 true 才允许公开 place、tip。privateNote 永不对外。视频草稿仅供本人，durationMs 单位毫秒。

路线接口输入按顺序的各站停留分钟、相邻段分钟和可用分钟。负结果表示超时，缺段拒算。后续多证据、反馈和模型接口先补样例、兼容说明和测试再合并。

## Agent API（B · 第 1 周假接口）

成员 B 在 `memory/` 增加 Source、Asset、Intent、Evidence、Claim、Episode、Hypothesis、Feedback、Work、Job 的数据定义，以及 `capture / reconstruct / suggest / revisePlan / correct / undo / learn / forget / compose` 的内存假接口。全部写入带 `operationId` 与 `baseRevision`，重复操作幂等，异步旧结果按版本丢弃；模型只能提出候选，不能直接写入已到访或启用的长期理解；`privateNote` 不进入非 private 作品，非 visited 不可进入回忆或公开投影。

本次为增量协议：既有 v1 `trip.json` 字段与消费方（`memory.visits`、`routes.remaining_minutes`、`creative.guide`、`video.storyboard`）不变，`AgentService.snapshot()` 可还原 v1 形状。完整字段、命令与失败行为见 [Agent API v1](agent-api-v1.md)，合成样例见 [agent-week1.json](../test-fixtures/agent-week1.json)。

当前未接入真实 OCR/模型/网络/持久化、Android 收件箱（A）、路线与行程写入（C）、正式排版渲染与导出（C）。`suggest`/`revisePlan` 的 route/budget 返回 unknown，`compose` 仅生成占位页且导出返回 `not_connected`。

纯文字经历的 assetId 允许显式为 null，保留在已确认经历中，分镜跳过无图项。非空 ID 必须引用 assets。对外 Zine 只展示获授权的地点和推荐语，不附原始证据图片。重复选择同一经历时保留首次位置。
