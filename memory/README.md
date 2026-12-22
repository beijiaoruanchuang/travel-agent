# 成员 B · 多模态记忆与 Agent（第 1 周交接）

完整交付说明见 [docs/成员B第1周交付说明.md](../docs/成员B第1周交付说明.md)。

## 本周完成

按 [协作开发说明](../docs/三人Agent协作开发说明.md) 第 7 节“第 1 周完成仓库、数据模型、收件箱和假接口”，B 负责其中的**数据模型**与**假接口**部分（仓库已有；收件箱界面/本地持久化属 A）。

- `memory/models.py`：Source、Asset、Intent、Evidence、Claim、Episode、Hypothesis、Feedback、Work 的数据定义（TypedDict + 常量 + 纯辅助函数），另定义 Job 支撑异步版本校验。字段与约束对齐 [产品与开发方案 v6.0](../docs/产品与开发方案-v6.0.md) 第 7 节、[交互规格 v5.1](../docs/开发Agent交互规格-v5.1.md) 第 4/6.1 节和 `contracts/README.md`。
- `memory/service.py`：`AgentService` 内存假接口，提供 `capture / reconstruct / suggest / revisePlan / correct / undo / learn / forget / compose`，以及异步结果版本校验 `apply_async_result`。所有写入带 `operationId` 与 `baseRevision`；重复操作幂等；失败事务回滚；旧异步结果丢弃；用户纠正优先于旧模型结果；`undo` 产生新版本且不丢之后新收素材。
- `memory/__init__.py`：保留既有 `visits()` 不变，导出模型常量、`AgentError`、`AgentService`。
- `contracts/agent-api-v1.md`、`contracts/README.md`：字段、命令、响应信封、失败行为与明确未接入项；原 v1 `trip.json` 协议与消费方不变。
- `test-fixtures/agent-week1.json`：合成命令样例（仅测试数据），重放结果为 capture(1) → reconstruct(2) → correct(3) → learn(4) → compose(5)。
- `tests/test_memory_models.py`、`tests/test_memory_service.py`：模型定义、存储原子性、去重、预约/到访/取消区分、重复照片、证据类型限制、纠正与依赖失效、撤销冲突、学习/遗忘级联、路线 unknown、隐私投影与异步版本校验等回归。

## 关键实现边界

- **只提出候选**：`reconstruct` 永不产生 `visited`；`share` 初始一律 false；模型的 `statusHint=visited` 只会降级为 `candidate`（有本人图片/画面证据）或 `unknown`；预约订单证据落为 `planned`，取消消息落为 `cancelled`。只有用户 `correct` 才能确认 `visited`。
- **长期理解不自动启用**：`learn` 默认只建 `candidate`；只有 `explicit=true 且 confirmed=true` 才 `enabled`；被 `forget` 否认的同一陈述不会被隐式重扫写回。
- **纠错优先**：`correct`/`forget` 递增版本；依赖被否认 claim 的 Hypothesis 自动停用；相关 Work 标记 `needsReview`，对外作品撤权/离开 visited 后标记 `blocked`；旧异步结果因版本过期被丢弃。
- **隐私**：非 private Work 仅取 `visited` 且 `share=true` 的 Episode，只含 place/tip，绝不包含 `privateNote`；`snapshot()` 默认也不输出 `privateNote`。
- **失败不假报**：空间不足 `STORAGE_FULL` 不保存；失效素材逐项列出且 `saved=false`；无确认到访不生成作品；导出未接入返回 `not_connected`。

## 明确未完成/受 A、C 阻塞

本次检查 `origin/feature/client`、`origin/feature/route-creative` 与 `main` 同一提交：A 的 Android 仍只有读取 `trip.json` 的最小页面，没有收件箱/选择器/持久化；C 只有 `remaining_minutes`，没有地点体验数据、真实路程或行程模型。因此 B 第 1 周可独立完成的数据模型与假接口已交付，以下部分无法继续推进，如实停在这里：

1. **收件箱联调（A）**：`capture` 只产出内存 Source/Asset/Job；未接 Android 系统分享、相册多选、私有存储与重启恢复。B 不修改客户端页面。
2. **行程建议/采纳（C）**：`suggest`/`revisePlan` 返回提案，但 `route`、`budget` 明确为 `unknown`；`adopt=true` 也明确 `adopted=false`，因为 Trip/Stop 与路线由 C/A 维护，B 不直接写路线。需要 C 提供候选地点/玩法与路程后才能计算时间可行性与差异。
3. **作品排版/导出（C）**：`compose` 只生成占位可编辑页；Zine/朋友攻略的正式版式、裁切、渲染与 JPEG/PDF 导出由 C 的创作模块负责。导出请求返回 `not_connected`。
4. **真实 OCR/图像理解/语音转写/链接正文解析（B 第 2 周）**：本周未实现；`reconstruct` 目前接收已结构化的提案与证据定位（含 OCR 框、画面、音轨时间段），OCR 后处理、同名分店候选分支与模型适配留待第 2 周按计划接入（同名分店还需 C 的地点/分店数据）。
5. **22 项验收样例的接口结果**：产品基线引用的 `docs/途拾记-v6-验收样例.json` 不在工作区，22 项定义缺失；未自行编造，待样例提供后补齐接口结果。当前只有 `test-fixtures/agent-week1.json` 的合成命令样例与单元测试。
6. **持久化/HTTP/鉴权**：本周是内存假接口；A 的 SQLite/收件箱与后续服务端认证未接。`AgentService` 的版本是单个内存图的保守全局版本，多用户并发存储需后续适配。

## 运行与检查

```powershell
python -m unittest discover -s tests -v
```

本次运行结果：46 项通过（既有 `tests/test_flow.py` 6 项 + 新增 `test_memory_models.py` 5 项 + `test_memory_service.py` 35 项）。未运行 Android 构建：本次未修改 `android/`。
