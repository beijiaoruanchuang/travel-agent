# 成员 B · 多模态记忆与 Agent（交接）

交付记录：

- [第 1 周交付说明](../docs/成员B第1周交付说明.md)（数据模型与 9 个内存假接口）
- [后续交付说明](../docs/成员B后续交付说明.md)（合并 main 后的 OCR 后处理、离线经历草稿、同名/无 GPS/重复照片处理与 22 项独立验收）

当前分支 `rxr` 已合并 `main`（含 A 的 Android 收件箱/行程界面与 C 的路线、地点体验、SQLite 行程存储），B 的模块仍保持**内存服务 + 离线规则**，不调用真实 OCR 引擎或语言模型。

## 已完成

- `memory/models.py`：Source、Asset、Intent、Evidence、Claim、Episode、Hypothesis、Feedback、Work、Job 的数据定义（TypedDict + 常量 + 纯辅助函数），对齐 v6.0 第 7 节、v5.1 第 4/6.1 节和 `contracts/README.md`。纯文字经历允许 `assetId=null`；`placeCandidates` 保存同名地点/分店的未定位候选。
- `memory/service.py`：`AgentService` 内存接口，提供 `capture / reconstruct / suggest / revisePlan / correct / undo / learn / forget / compose`，以及异步结果版本校验 `apply_async_result`。所有写入带 `operationId` 与 `baseRevision`；重复操作幂等；失败事务回滚；旧异步结果丢弃；用户纠正优先于旧模型结果；`undo` 产生新版本且不丢之后新收素材。
- `memory/ocr.py`：OCR 后处理。文本 NFKC/空白规范化、保留原始 `rawText`、长图分块 `offsetX/offsetY` 坐标还原、重叠分块行列合并、阅读顺序排序与行组。
- `memory/extract.py`：无模型时的本地草稿提取。从已保存文字和 OCR 块生成 `reconstruct` 可直接消费的 proposals/intents：来源回指、预约/取消/建议区分、愿望落为 Intent、无 GPS/无文字不猜店名、重复照片处理、同名分店候选、照片时间与截图时间区分。
- `memory/acceptance.py`：22 项 B 独立合成验收；`python -m memory.acceptance` 输出接口结果 JSON，`python -m unittest` 中亦有回归。
- `memory/__init__.py`：保留既有 `visits()`（含纯文字 null 资产）不变，导出模型常量、`AgentError`、`AgentService`。
- `contracts/agent-api-v1.md`、`contracts/README.md`：字段、命令、OCR 分块结构、响应信封、失败行为与未接入边界。
- `test-fixtures/agent-week1.json`：合成命令样例（仅测试数据）。
- `tests/test_memory_models.py`、`test_memory_service.py`、`test_memory_ocr.py`、`test_memory_extract.py`、`test_memory_draft.py`、`test_memory_acceptance.py`：模型、幂等/版本、去重、OCR 合并、预约/到访/取消、无 GPS、重复照片、同名分支、证据类型、纠正/撤销/学习/遗忘、路线 unknown、隐私投影、异步版本与 22 项验收回归。

## 与 A/C 现有模块的边界

- `AgentService.snapshot()` 仍输出既有 v1 `trip.json` 形状（默认不含 `privateNote`），供 `memory.visits`、`creative.guide`、`video.storyboard` 及 C 的 `RecallIndex` 使用。
- C 的 `routes/route_agent.py`、`routes/multiday_agent.py`、`routes/outing_memory.py` 通过 `service.revision`、`service.get("hypotheses", ...)`、`suggest`、`revisePlan` 使用 B；B 仍只返回提案，**不计算路线、不写 Trip/Stop**，`route`/`budget` 在裸调时为 `unknown`；采纳与 SQLite 写入仍由 C 的适配器完成。
- A 的 main Android 仍只读 `trip.json` + 本机收件箱/命令队列；与服务端 B 同一实例、重启恢复、真实 OCR 上传链路尚未接通。B 不修改客户端页面，也不自行假设手机可直连 Python 进程。
- `creative.guide` 继续是公开投影的权威函数；B 的 `compose` 仍是占位可编辑页，导出未连接。

## 仍未完成

1. **真实 OCR 引擎/图像理解/语音转写/链接正文抓取/模型推理**：当前只接收 OCR 结果或公开文本做后处理与规则提取；未调用硅基流动、ML Kit 或任何第三方服务。
2. **22 项官方验收夹具**：`docs/途拾记-v6-验收样例.json` 仍不在工作区；`memory/acceptance.py` 的 22 项是按已写明要求自建的独立合成样例，不能冒充官方夹具，官方结果待夹具提供后补齐。
3. **Android ↔ B 的传输与持久化**：main 的 A 尚无 B 桥接；`develop` 中的 `routes/app_api.py` 使用同一 B 实例的内存状态，重启会回到样例（见 A 的 app-bridge 说明）；B 尚无服务端持久化，Android SQLite 与 Python 内存的单一事实写入边界仍需 A/B 共同确认。
4. **同名分店定位**：当前只保留 `placeCandidates` 未定位候选并列入未确定项；分店地址、坐标与选择仍需 C 的地点数据/地图授权。
5. **`feedback` 命令**：Feedback 数据定义已在，但尚无独立写入命令；作品反馈回流仍待与 A/C 对齐后再补，避免未经展示的素材被当成拒绝。
6. **真实路线约束**：继续由 C 的 RouteAgent/TripCommands 承担；B 不重复实现路线/排队/预算算法。

## 运行与检查

```powershell
python -m unittest discover -s tests -v
python -m memory.acceptance
```

本次本机结果：B 相关 67 项测试通过（`test_memory*.py`）；`python -m memory.acceptance` 22/22 通过；合并后的 `test_flow.py` 9 项通过；C 的 `routes.check_memory_link.check()` 用当前 B 服务回放合成场景通过（`[(4,'memory',500),(4,'default',1100),(4,'memory',500),(4,'memory',500),(5,'default',1100),(5,'default',1100)]`）。完整测试套件共 353 项，其中 C 的 75 个 SQLite/`tempfile` 用例在当前 Windows 沙箱下因临时目录权限失败（与本目录 B 代码无关）。未修改 `android/`，未运行 Android 构建。
