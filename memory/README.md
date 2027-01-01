# 成员 B · 多模态记忆与 Agent（交接）

交付记录：

- [第 1 周交付说明](../docs/成员B第1周交付说明.md)（数据模型与 9 个内存假接口）
- [后续交付说明](../docs/成员B后续交付说明.md)（合并 main 后的 OCR 后处理、离线经历草稿、同名/无 GPS/重复照片处理与 22 项独立验收）

当前分支 `rxr` 已合并 `main`（含 A 的 Android 收件箱/行程界面与 C 的路线、地点体验、SQLite 行程存储）。B 的核心服务仍可纯内存运行；本轮补充了可选的本地 JSON 持久化（`storage_path`）和可选硅基流动推理适配器（需显式授权与密钥），不会在未授权时自动联网或写长期记忆。

## 已完成

- `memory/models.py`：Source、Asset、Intent、Evidence、Claim、Episode、Hypothesis、Feedback、Work、Job 的数据定义（TypedDict + 常量 + 纯辅助函数），对齐 v6.0 第 7 节、v5.1 第 4/6.1 节和 `contracts/README.md`。纯文字经历允许 `assetId=null`；`placeCandidates` 保存同名地点/分店的未定位候选。
- `memory/service.py`：`AgentService` 接口，提供 `capture / reconstruct / suggest / revisePlan / correct / undo / learn / forget / feedback / compose`，以及异步结果版本校验 `apply_async_result`。所有写入带 `operationId` 与 `baseRevision`；重复操作幂等；失败事务回滚；旧异步结果丢弃；用户纠正优先于旧模型结果；`undo` 产生新版本且不丢之后新收素材。新增可选 `storage_path`：写成功前原子落盘，落盘失败回滚并报 `PERSISTENCE_FAILED`；损坏文件 fail-closed；只读提案不落盘、重启后需重新生成。
- `memory/ocr.py`：OCR 后处理与可选本地 OCR 引擎。文本 NFKC/空白规范化、保留原始 `rawText`、长图分块 `offsetX/offsetY` 坐标还原、重叠分块行列合并、阅读顺序排序与行组；`RapidOcr`（RapidOCR/ONNXRuntime，中文，本机已下载到 `.tools/pylibs` 并用合成截图验证真实识别）与 `TesseractOcr`（需本机 Tesseract 与语言包，未下载成功，缺引擎明确报错）。
- `memory/media.py`：可选本地 ffmpeg 适配器 `FFmpegMedia`。从选定媒体字节提取 16 kHz 单声道 WAV 与代表帧（带近似时间码），已用本地下载的 ffmpeg 与合成音视频验证；缺失 ffmpeg 明确报 `FFMPEG_MISSING`，不联网、不静默替换。
- `memory/speech.py`：可选本地语音转写 `VoskSpeech`。使用本机 Vosk + 中文小模型（`.tools/vosk-model-small-cn-0.22`）处理已授权的 WAV 或经 ffmpeg 提取的音频；无模型/引擎明确报错，不把未处理音轨生成引语。Windows 非 ASCII 模型路径会自动缓存到 ASCII 临时目录以绕过 Vosk C API 限制；已用公开样例音频验证本地转写链路（样例非中文评测集，仅证明引擎/流程可运行）。
- `memory/extract.py`：无模型时的本地草稿提取。从已保存文字和 OCR 块生成 `reconstruct` 可直接消费的 proposals/intents：来源回指、预约/取消/建议区分、愿望落为 Intent、无 GPS/无文字不猜店名、重复照片处理、同名分店候选、照片时间与截图时间区分。
- `memory/acceptance.py`：22 项 B 独立合成验收；`python -m memory.acceptance` 输出接口结果 JSON，`test-fixtures/memory-acceptance-22.json` 保存当前结果，`python -m unittest` 校验两者一致。
- `memory/inference.py`：可选硅基流动适配器（chat、图文 `image_url`、语音转写 multipart）。默认读取 `SILICONFLOW_API_KEY`，没有任何密钥或真实调用记录；每次调用必须显式 `allow_cloud=True`；只接受 `data:image/...;base64` 或 `https://` 图片引用，拒绝本地路径；不静默切换供应商；模型输出只作为候选，仍需 `reconstruct` 校验。
- `memory/creative.py`：与 C 的私人小刊衔接。`creative_snapshot()` 提供含 `revision`、`media`、`blocked/needsReview` 的 v1 形状；`record_zine_feedback()` 把浏览器/IndexedDB 作品的实际换图、重要页标记记成 Work 级 Feedback（外部 Work id 通过 `externalTarget` 接受，不写长期偏好）；`enable_zine_preference()` 仅在用户明确“以后私册也推荐类似光色”时以该 Feedback 为依据启用 `private_zine` 全局 Hypothesis；`forget_zine_preference()` 停用/清除。C 当前页面仍使用本地 IndexedDB/localStorage，宿主需要调用这些适配器才能把选择回传 B。
- `memory/__init__.py`：保留既有 `visits()`（含纯文字 null 资产）不变，导出模型常量、`AgentError`、`AgentService`。
- `contracts/agent-api-v1.md`、`contracts/README.md`：字段、命令、OCR 分块结构、响应信封、失败行为与未接入边界。
- `test-fixtures/agent-week1.json`：合成命令样例（仅测试数据）；`test-fixtures/memory-acceptance-22.json`：独立 22 项验收接口结果。
- `tests/test_memory_models.py`、`test_memory_service.py`、`test_memory_ocr.py`、`test_memory_extract.py`、`test_memory_draft.py`、`test_memory_acceptance.py`、`test_memory_feedback.py`、`test_memory_persistence.py`、`test_memory_inference.py`、`test_memory_engines.py`、`test_memory_speech.py`、`test_memory_creative.py`：模型、幂等/版本、去重、OCR 合并、预约/到访/取消、无 GPS、重复照片、同名分支、证据类型、纠正/撤销/学习/遗忘、反馈、创作小刊反馈与偏好桥接、持久化、模型适配器、本地 OCR/ffmpeg/语音引擎、路线 unknown、隐私投影、异步版本与 22 项验收回归。本地引擎缺失时相关真实引擎测试自动跳过，边界错误仍会断言。

## 与 A/C 现有模块的边界

- `AgentService.snapshot()` 仍输出既有 v1 `trip.json` 形状（默认不含 `privateNote`），供 `memory.visits`、`creative.guide`、`video.storyboard` 及 C 的 `RecallIndex` 使用。
- C 的 `routes/route_agent.py`、`routes/multiday_agent.py`、`routes/outing_memory.py` 通过 `service.revision`、`service.get("hypotheses", ...)`、`suggest`、`revisePlan` 使用 B；B 仍只返回提案，**不计算路线、不写 Trip/Stop**，`route`/`budget` 在裸调时为 `unknown`；采纳与 SQLite 写入仍由 C 的适配器完成。
- A 的 main Android 仍只读 `trip.json` + 本机收件箱/命令队列；`develop` 的 `routes/app_api.py` 已能把 B 服务暴露给 Android 调试桥，但尚未合并到 main，也未把 `AgentService(storage_path=...)` 传入。B 已提供服务端持久化开关；Android 侧传输、同一实例与重启恢复仍由 A 接入。B 不修改客户端页面，也不自行假设手机可直连 Python 进程。
- `creative.guide` 继续是公开投影的权威函数；B 的 `compose` 仍是占位可编辑页，导出未连接。

## 仍未完成

1. **真实 OCR/图像理解/语音转写/语言模型实机验证**：本机已下载并验证 RapidOCR 真实中文 OCR（合成截图并走通 `reconstruct`）、ffmpeg 音视频提取与 Vosk 本地转写链路；云端硅基流动适配器已提供但因没有 `SILICONFLOW_API_KEY` 未做真实云端调用，中文转写准确率尚未用中文语音集评估；链接正文抓取按产品首版约定仍不做，只收书签与用户分享的文字/截图。
2. **22 项官方验收夹具**：`docs/途拾记-v6-验收样例.json` 仍不在工作区任一分支；`memory/acceptance.py` 的 22 项是按已写明要求自建的独立合成样例，当前结果保存在 `test-fixtures/memory-acceptance-22.json`，不冒充官方夹具。
3. **Android ↔ B 的传输**：B 已提供 `storage_path` 持久化与重启恢复回归；main 的 A 尚无 B 桥接。`develop` 的 `routes/app_api.py` 目前仍构造无持久化的 `AgentService()`，合并后需 A 传入私有 `storage_path` 并完成真机联调；C 的 `creative/studio.js` 仍把反馈/偏好存浏览器 IndexedDB/localStorage，B 侧 `memory/creative.py` 适配器已准备，需宿主经桥接调用才能回传 B。
4. **同名分店定位**：当前只保留 `placeCandidates` 未定位候选并列入未确定项；分店地址、坐标与选择仍需 C 的地点数据/地图授权。
5. **真实路线约束**：继续由 C 的 RouteAgent/TripCommands 承担；B 不重复实现路线/排队/预算算法。

## 可选本地引擎安装

仓库本身不提交二进制或模型；开发机放在 `.tools/`（已被本地 exclude）。各适配器按以下顺序查找：

- RapidOCR：`pip install rapidocr_onnxruntime`（需要 numpy、Pillow、onnxruntime；本机已解包到 `.tools/pylibs`），`memory.ocr.RapidOcr` 自动尝试导入。
- ffmpeg：安装后设置 `FFMPEG_CMD` 或加入 PATH；`memory.media.FFmpegMedia` 也查找仓库 `.tools/` 下的 `ffmpeg.exe`。
- Tesseract：安装本机 Tesseract 与 `chi_sim` 语言包，设置 `TESSERACT_CMD`；`memory.ocr.TesseractOcr` 查找 PATH/常见安装目录/`.tools/Tesseract-OCR`。
- Vosk：`pip install vosk` 并下载 `vosk-model-small-cn-0.22`，设置 `VOSK_MODEL_PATH`；`memory.speech.VoskSpeech` 也查找 `.tools/vosk-model*`。Windows 非 ASCII 模型路径会自动复制到 ASCII 临时目录后加载。
- 任何引擎缺失都抛明确错误（`OCR_ENGINE_MISSING`、`OCR_LANG_MISSING`、`FFMPEG_MISSING`、`SPEECH_ENGINE_MISSING`、`SPEECH_MODEL_MISSING`），不会静默联网或改用其他供应商。

## 运行与检查

```powershell
python -m unittest discover -s tests -v
python -m memory.acceptance
```

本次本机结果：B 相关 100 项测试通过（`test_memory*.py`，含本机 RapidOCR、ffmpeg、Vosk 真实引擎测试；无引擎环境会自动 skip 对应真实引擎项）；`python -m memory.acceptance` 22/22 通过；合并后的 `test_flow.py` 9 项通过；C 的 `routes.check_memory_link.check()` 用当前 B 服务回放合成场景通过（`[(4,'memory',500),(4,'default',1100),(4,'memory',500),(4,'memory',500),(5,'default',1100),(5,'default',1100)]`）。完整测试套件共 386 项，其中 C 的 75 个 SQLite/`tempfile` 用例在当前 Windows 沙箱下因临时目录权限失败（与本目录 B 代码无关）。未修改 `android/`，未运行 Android 构建。
