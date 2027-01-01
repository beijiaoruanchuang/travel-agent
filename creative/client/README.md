# 安卓作品页联调

目标是包含 WorkPage、InboxStore、Importer 的杂志版 Android 客户端。C 分支的早期 MainActivity 不包含这些类。用下列命令在独立目录生成联调工程，目标目录必须尚不存在。示例从 travel-agent-C 根目录执行，替换成本地路径。需要 JDK 17、Android SDK 35、Gradle 8.7。

```powershell
python creative/client/stage.py ../travel-agent-editorial E:/Temp/tushiji-integration
gradle -p E:/Temp/tushiji-integration/android :app:assembleDebug :app:testDebugUnitTest
```

联调包的 applicationId 为 com.no1.tushiji.zinetest，和原 dev 包数据隔离。当前实现不修改上游工作树。正式接入时在客户端分支合入 ZineActivity、manifest 内非导出的 Activity、WorkPage 两处入口和打包脚本中的静态资源复制步骤，保留客户端原有包名。

- 在作品页点封面或私人小册，长按封面仍可查看原生经历列表。点九宫格进入拼贴。没有可读关联图片时提供选图和北京样册选项。
- 原生端按 visited 和本机图片关联筛选，最多取 30 个不同素材，在本地虚拟域名内提供图片流。网页只收地点、经历编号、素材键、城市和旅程编号。私密笔记、原始 URI 和文件路径不注入网页。不开放网页导航。关联图每次启动重新读取，关联集合或地点改变后新建草稿。手选相册作品独立保存在 WebView 的 IndexedDB。
- 回归时用两张不同图片分别关联到已到访和跳过的经历，确认只出现第一张。之后新增第二个已到访关联，检查开书、滑动、锁定、替换、退出再进入。手机长按书架封面后多选，点目标下方移入。保存通过 Android 系统创建文档，取消不写入，PNG/PDF 不超过约 40 MiB。
- 书架排序、样式、换图偏好只保存在本机，未将用户的私人选择回传给记忆服务。前端模拟接口测试不能替代 WebView 真机验证。
