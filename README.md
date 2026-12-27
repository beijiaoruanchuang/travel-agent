# 途拾记 · Travel Agent

从日常灵感和历史素材重建可核对的经历，用于下次出行和创作。

## 开始协作

克隆后执行 `git switch feature/client`，替换为本人分支。日常从 develop 合入更新，提交 PR 到 develop，联调通过后统一向 main 提交 PR。

|成员|分支|目录与首个任务|
|---|---|---|
|A|feature/client|android/ · 在样例时间线接入选图与时间读取|
|B|feature/memory-agent|memory/ · OCR 证据与纠错，维护 contracts/|
|C|feature/route-creative|routes/、creative/ · 路段耗时、朋友攻略和 Zine|
|D|feature/video|[competition/](competition/README.md) · 比赛产品发布与演示片，5–7 分钟|

## 运行

- Python 3.12，无第三方依赖。根目录运行 `python -m unittest discover -s tests -v`。
- Android Studio 打开 android/，使用 JDK 17、SDK 35、Gradle 8.7。已安装 Gradle 时执行 `gradle -p android :app:assembleDebug`。调试包在 android/app/build/outputs/apk/debug/。
- Android 与 B、C 模块联调：运行 `python -m routes.desktop_bridge --port 8787`，真机执行 `adb reverse tcp:8787 tcp:8787`，见 [联调接口](contracts/app-bridge.md)。界面风格见 [taste/tushiji](taste/tushiji/index.html)。
- Windows 上项目路径含中文时，Android 单元测试会报 ClassNotFoundException，请复制到纯英文路径后运行。
- 未连接电脑时 Android 显示本地合成样例。Python 提供独立的证据引用检查、时间预算、分享过滤及私有分镜函数；`memory/` 另提供 B 第 1 周的数据模型与 9 个内存假接口（`operationId` 幂等、`baseRevision` 校验、纠正/撤销、异步版本校验、隐私过滤）。尚未接通客户端持久化、真实 OCR/模型、地图路线或正式排版渲染，`compose` 仅占位页、导出未连接；详见 [memory/README.md](memory/README.md) 与 [Agent API](contracts/agent-api-v1.md)。

## 阅读顺序

[联调协议](contracts/README.md) · [Agent API](contracts/agent-api-v1.md) · [四人分工](docs/三人Agent协作开发说明.md#四人协作扩展方案) · [产品目标](docs/产品与开发方案-v6.0.md) · [调研原文](research/travel_memory_research.html)

分支和目录以本页为准。prototype/ 和旧交互规格仅供设计参考。

