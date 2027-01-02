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
- Android 作品页已接入私人小刊、九宫格与朋友攻略。Android 与 B、C 模块联调可运行 `python -m routes.desktop_bridge --port 8787`，真机执行 `adb reverse tcp:8787 tcp:8787`，见 [联调接口](contracts/app-bridge.md)。照片理解调试另见 [创作说明](creative/README.md)。
- Python 侧提供 B 的证据检查、Agent 接口、OCR 与离线草稿、可选持久化和硅基流动适配器，以及创作偏好桥接与验收。云端模型与 Android 真机联调仍需实测。详见 [memory/README.md](memory/README.md)、[Agent API](contracts/agent-api-v1.md) 与 [B 后续交付说明](docs/成员B后续交付说明.md)。

## 阅读顺序

[联调协议](contracts/README.md) · [Agent API](contracts/agent-api-v1.md) · [四人分工](docs/三人Agent协作开发说明.md#四人协作扩展方案) · [产品目标](docs/产品与开发方案-v6.0.md) · [调研原文](research/travel_memory_research.html)

分支和目录以本页为准。prototype/ 和旧交互规格仅供设计参考。

