# 途拾记主应用中的行后创作

从仓库根运行 gradle -p android :app:assembleDebug。主应用使用原有 com.no1.tushiji.dev 调试包名，Gradle 的 bundleCreative 任务把创作室网页打包到 assets/zine，地图仍使用原有路径。无需另建客户端。请使用英文目录构建 Windows 工程。

进入「作品」，点「私人回忆」或「私人小册」编辑，长按封面查看到访手记。「九宫格」直接打开选片和调色。「朋友攻略」使用当前旅程允许公开的已到访地点和提示。原有「核对公开范围与分享清单」可单独检查。编辑器左上角返回主应用。

ZineActivity 通过 InboxStore 获取已到访经历的关联图片，最多 30 张。网页仅能读取当前快照、列入快照的图片和打包的网页资源。朋友攻略通过 PrivacyFilter 投影公开数据。草稿由 WebView 本机存储，切换旅程或关联素材可能建立新草稿。独立预览包的数据不会自动迁移。调试读图服务需要在开发电脑运行 python creative/serve.py 并执行 adb reverse tcp:8798 tcp:8798。

构建后运行 python creative/client/check_apk.py 校验主应用、活动注册和两套资源。安装 Chrome 与 Playwright 后运行 node creative/client/preview.test.cjs 检查模拟接口。真机验收应从收件箱关联照片，打开作品页的三个入口，保存文件后返回，再次打开确认草稿和分享范围。
