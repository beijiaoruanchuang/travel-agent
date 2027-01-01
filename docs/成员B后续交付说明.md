# 成员 B 后续交付说明（合并 main 后）

分支：`rxr`。合并了最新 `main`（`ec327d2` 合入 A 的 Android 收件箱/行程界面与 C 的路线/地点体验/SQLite 行程存储；`8cb9b61` 再合入 C 的私人小刊与创作记忆实现），随后完成 B 剩余可独立推进的任务，并补充与 C 私人小刊的 B 侧反馈/偏好桥接。

## 1. 本轮范围

按 [协作开发说明](三人Agent协作开发说明.md)、[产品与开发方案 v6.0](产品与开发方案-v6.0.md) 与 [交互规格 v5.1](开发Agent交互规格-v5.1.md)，本轮聚焦 B 尚未完成的、**不依赖真实外部模型即可验证**的部分：

- OCR 后处理：文本规范化、长图分块坐标还原、重叠行合并、阅读顺序与行组、原始片段/页码/框保留。
- 本地离线经历草稿：从已保存分享文字与 OCR 块生成候选 Episode/Claim/Evidence/Intent。
- 预约与实际到访区分：预约/计划词→`planned`，取消→`cancelled`，建议/攻略→`candidate` 且不产生 booking；永不自动写 `visited`。
- 无 GPS、无文字：不猜店名，保留待处理素材并列入未确定项；截图/票据保存时间不作为出行时间，照片拍摄时间可作候选时间并以 metadata 回指。
- 重复照片、同名地点：同一 `(assetId, place)` 折叠；同一截图多个不同地点不误折叠；同名分店保留 `placeCandidates` 未定位候选。
- 纯文字经历：`assetId` 可为 `null`，仍可确认到访、进入公开投影（仅 place/tip）和快照。
- 22 项独立验收：`memory/acceptance.py` 输出接口结果，覆盖上述要求与纠正/撤销/遗忘/异步版本/隐私投影；当前结果保存在 `test-fixtures/memory-acceptance-22.json`。
- `feedback` 独立命令：只记录用户实际看到/选择的动作；拒绝/替换必须带 `presentedIds`；默认只影响当前作品，跨作品规则需要 `explicit=true`，不自动启用长期 Hypothesis。
- 可选服务端持久化：`AgentService(storage_path=...)` 写成功前原子落盘，失败回滚并报 `PERSISTENCE_FAILED`；损坏文件 fail-closed；重启后纠正、Job、Feedback 与幂等回执仍在。
- 可选硅基流动推理适配器：`memory/inference.py` 提供文本、图文 `image_url` 与语音转写 multipart 适配；必须显式 `allow_cloud=True`，拒绝本地图片路径，不静默切换供应商；模型输出仍只作为候选交给 `reconstruct` 校验。当前环境无 `SILICONFLOW_API_KEY`，云端只用离线 mock 验证请求结构、授权与失败行为。
- 可选本地引擎（无需云端 Key）：已在本机下载并实测 `RapidOcr` 中文 OCR（合成截图 → 真实 OCR → `reconstruct` 全链路）、`FFmpegMedia` 音视频音频/代表帧提取、`VoskSpeech` 本地转写链路（公开样例音频，非中文准确率评测）。工具/模型放在本地 `.tools/`（已 exclude，不提交）；`TesseractOcr` 与 `VoskSpeech` 缺引擎/模型时明确报错。
- 与 C 私人小刊衔接：`memory/creative.py` 提供 `creative_snapshot()`（含 `revision`/`media`/`blocked/needsReview`）、`record_zine_feedback()`（Work 级 Feedback，外部 IndexedDB Work 用 `externalTarget`）、`enable_zine_preference()`（用户明确“以后私册也推荐类似光色”后建 `private_zine` 全局 Hypothesis）、`forget_zine_preference()`、`zine_preferences()`。B 侧接口已完成；C 页面仍用本地 IndexedDB/localStorage，需宿主经桥接调用。

## 2. 交付物

| 文件 | 内容 |
|---|---|
| [memory/ocr.py](../memory/ocr.py) | OCR 后处理（规范化、分块坐标还原、重叠行合并、行组）与可选本地引擎 `RapidOcr`/`TesseractOcr` |
| [memory/media.py](../memory/media.py) | 可选本机 ffmpeg 音频提取与代表帧提取 |
| [memory/speech.py](../memory/speech.py) | 可选本机 Vosk 离线语音转写（含 Windows 非 ASCII 模型路径缓存） |
| [memory/extract.py](../memory/extract.py) | 无模型本地草稿提取与来源回指 |
| [memory/service.py](../memory/service.py) | `reconstruct` 支持 `ocrChunks`/`placeHints`/省略 proposals 的离线草稿；允许 `assetId=null`；重复键改为 `(assetId, place)`；`placeCandidates` 校验与用户纠正；异步入口同样支持 OCR 草稿 |
| [memory/models.py](../memory/models.py) | Episode 增加可选 `placeCandidates`；其余对象定义保持兼容 |
| [memory/acceptance.py](../memory/acceptance.py) | 22 项 B 独立验收与 CLI 输出 |
| [memory/inference.py](../memory/inference.py) | 可选硅基流动文本/图文/语音适配器（显式授权、可注入离线 transport） |
| [test-fixtures/memory-acceptance-22.json](../test-fixtures/memory-acceptance-22.json) | 当前 22 项独立验收接口结果（非官方 v6 夹具） |
| [contracts/agent-api-v1.md](../contracts/agent-api-v1.md)、[contracts/README.md](../contracts/README.md) | 增量协议、OCR 分块结构、feedback/持久化/推理边界 |
| [memory/README.md](../memory/README.md) | 当前实现、与 A/C 的边界、仍未完成项 |
| [tests/test_memory_ocr.py](../tests/test_memory_ocr.py)、[test_memory_extract.py](../tests/test_memory_extract.py)、[test_memory_draft.py](../tests/test_memory_draft.py)、[test_memory_acceptance.py](../tests/test_memory_acceptance.py)、[test_memory_feedback.py](../tests/test_memory_feedback.py)、[test_memory_persistence.py](../tests/test_memory_persistence.py)、[test_memory_inference.py](../tests/test_memory_inference.py)、[test_memory_engines.py](../tests/test_memory_engines.py)、[test_memory_speech.py](../tests/test_memory_speech.py) | OCR/提取/接口集成/22 项验收/反馈/持久化/推理适配器/本地 OCR、ffmpeg 与 Vosk 引擎回归 |

## 3. 接口增量

- `reconstruct` 输入新增可选 `ocrChunks`、`placeHints`；`proposals` 可省略，此时从本次 `sourceIds` 的文字/OCR 自动生成本地草稿。输出新增本地草稿元信息 `ocr`、`excluded`、`cityHints`、`bookmarkOnly`。
- `ocrChunks` 每项包含 `sourceId`、可选 `assetId`、`page`、`offsetX/offsetY` 与 `blocks`；每个 block 提供 `rawText`/`text`、`box`、可选 `confidence`。
- `Episode` 新增可选 `placeCandidates`（同名地点/分店未定位候选），`correct` 可修改；多于一个候选时进入 `unknowns`。
- 纯文字 `Episode.assetId` 可为 `null`；既有 `visits`、`creative.guide`、`video.storyboard` 已支持（`video.storyboard` 跳过无图项）。
- 重复照片折叠键从 `assetId` 改为 `(assetId, place)`：同一截图可支撑多个不同地点，同一照片同一地点仍折叠。
- `apply_async_result` 同样接受 `ocrChunks`/`placeHints`，版本过期仍丢弃。
- 新增可选 `feedback` 命令（增量，不改九个既有命令）：输入 `targetType/targetId/action/presentedIds/before/after/reason/scope/explicit`，输出 Feedback 记录与新版本；`reject/replace` 缺 `presentedIds` 返回 `MISSING_PRESENTED_IDS`，未展示候选返回 `NOT_PRESENTED`，`scope=global` 需 `explicit=true`；可被 `undo` 撤销。
- `AgentService(..., storage_path=PATH)` 为可选构造参数：写命令成功前原子写入私有 JSON，落盘失败回滚并抛 `PERSISTENCE_FAILED`；只读 `suggest/revisePlan` 提案不持久化。
- `memory/inference.py` 为独立适配器，不自动被 `AgentService` 调用；宿主显式授权后调用 `analyze_images`/`transcribe`/`chat`，再将模型 JSON 作为 `proposals` 交给 `reconstruct` 校验。
- `feedback` 扩展支持 `highlight/unhighlight`、`externalTarget`（仅宿主侧 work/recommendation id）与 `context`（保留 layer/pageId 等）；`AgentService.snapshot()` 增加 `revision`；新增 `list_objects()`/`get_operation()` 供宿主桥接与幂等适配。

## 4. 验证结果

```powershell
python -m unittest discover -s tests -p "test_memory*.py" -v
python -m memory.acceptance
```

- B 相关：**101 项通过**（OCR 后处理、离线提取、草稿集成、22 项验收、反馈、创作小刊桥接、持久化、推理适配器、本地 RapidOCR/ffmpeg/Vosk 引擎及既有模型/接口回归；无引擎环境对应真实引擎测试自动 skip）。
- `python -m memory.acceptance`：**22/22 通过**，输出 B-01 至 B-22 的接口结果 JSON；与提交的 `test-fixtures/memory-acceptance-22.json` 一致。
- 原有 [tests/test_flow.py](../tests/test_flow.py) 9 项通过。
- C 的 `routes.check_memory_link.check()` 用当前 B 服务回放合成场景通过，证明 `AgentMemory` 读取的 `revision`/`get("hypotheses", ...)` 及取消/撤销语义仍兼容。
- 完整测试套件合并后共 387 项；当前 Windows 沙箱中 C 的 75 个 SQLite/`tempfile` 用例因临时目录权限失败（错误发生在 `tempfile.TemporaryDirectory` 目录写入/清理，与 B 修改无关）；A/B 的纯内存用例不受影响。未修改 `android/`，未运行 Android 构建或真机。

## 5. 仍未完成与依赖

1. **真实 OCR/图像理解/语音转写/模型实机验证**：本机已下载并验证 RapidOCR 中文 OCR（合成截图→`reconstruct`）、ffmpeg 音视频提取与 Vosk 本地转写链路；云端硅基流动适配器因没有 `SILICONFLOW_API_KEY` 未做真实云端调用，中文转写准确率未用中文语音集评估；链接正文抓取按产品首版约定仍不做，只收书签与用户分享的文字/截图。
2. **官方 22 项夹具** `docs/途拾记-v6-验收样例.json` 仍不在任何分支；本轮 22 项是 B 自建独立合成验收，结果保存在 `test-fixtures/memory-acceptance-22.json`，不冒充官方结果。
3. **Android ↔ B 传输**：B 已提供 `storage_path` 持久化与重启恢复回归；main 的 A 尚无 B 桥接。`develop` 的 `routes/app_api.py` 仍构造无持久化 `AgentService()`，合并后需 A 传入私有 `storage_path` 并完成真机联调；Android SQLite 与 Python 服务单一事实写入边界仍需 A/B 共同确认。C 的私人小刊页面仍用 IndexedDB/localStorage，B 侧 `memory/creative.py` 适配器已准备，需宿主（A 的桥接或 C 的页面）调用后才能把换图/重要页/“以后私册也推荐类似光色”回传 B。
4. **分店定位**：`placeCandidates` 只是未定位候选；具体分店地址/坐标/选择依赖 C 的地点数据与地图授权。
5. **路线约束**：继续由 C 的 `RouteAgent`/`TripCommands` 适配；B 裸调 `suggest`/`revisePlan` 仍返回 route/budget `unknown`、不写 Trip，避免重复实现 C 的路线算法。
