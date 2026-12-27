# Android 与电脑桥接服务（开发联调）

`python -m routes.desktop_bridge --port 8787`，只监听 127.0.0.1（无鉴权，不要改成局域网地址）。
真机先执行 `adb reverse tcp:8787 tcp:8787`；模拟器直接访问 10.0.2.2。在线地图规划还需在服务进程里设置环境变量 `AMAP_WEB_KEY`。

全部为 `POST`，JSON 请求和响应；成功 `{"ok":true,"data":…}`，失败 `{"ok":false,"error":"代码"}`。
路线预览与编辑沿用 `/api/route/*`（见 [route-v1.md](route-v1.md)）。新增接口在 `routes/app_api.py`：

| 路径 | 请求字段 | 说明 |
|---|---|---|
| /api/app/memory/state | 无 | `revision`、v1 形状的 `trip`（本人视图，含 privateNote）、`hypotheses` |
| /api/app/memory/capture | operationId、baseRevision、rawText，可选 url、tripId | 只传文字，照片不离开手机 |
| /api/app/memory/verdict | operationId、baseRevision、episodeId、verdict=confirm\|dispute | 对应 B 的 `correct`，改 status |
| /api/app/memory/note | operationId、baseRevision、episodeId、text | `correct` 改 privateNote |
| /api/app/memory/learn | operationId、baseRevision、statement | 先收下原话作依据，再 `learn`（explicit、confirmed） |
| /api/app/memory/forget | operationId、baseRevision、id | 撤回一条理解 |
| /api/app/memory/compose | operationId、baseRevision、audience=private\|friends | B 的占位草稿 |
| /api/app/days/state | 无 | `tripRevision` 与已采纳的两日行程 |
| /api/app/days/suggest、edit、adopt、undo | operationId、tripRevision；edit 带 proposalId、arrange；adopt 带 proposalId、confirmationId | C 的 `MultiDayAgent` |

记忆接口除 `state` 外返回写入后的 `state` 加 `result`。版本不符返回 409 `REVISION_CONFLICT`。

数据限制：记忆服务启动时用 `test-fixtures/trip.json` 灌入内存，两日行程用 `test-fixtures/route-multiday.json`。
B 尚无持久化，服务重启后手机上看到的经历回到样例状态。样例见 `tests/test_app_api.py`。

## 局域网更新（仅调试包）

服务启动时加 `--lan-update`：监听局域网，但非本机地址只能访问 `GET /api/update/latest` 和 `GET /api/update/apk`，
其余一律 403；UDP 8788 回应手机的寻找广播。Windows 防火墙首次会询问，需允许专用网络。

发布新版本：

1. 在 `android/app/build.gradle` 把 `versionCode` 加 1，更新 `versionName`。
2. 构建 `:app:assembleDebug`。
3. `python -m routes.app_update <输出目录>/app-debug.apk --notes "改了什么"`，写入 `outputs/update/`。

手机在「我的 → 版本更新」检查并安装。必须用同一台电脑的调试签名构建，否则系统拒绝覆盖安装。
