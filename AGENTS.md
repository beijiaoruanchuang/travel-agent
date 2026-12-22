# 途拾记协作入口

先读 README、contracts/README.md 和 docs/产品与开发方案-v6.0.md。旧原型只供参考。产品目标与已实现能力分开记录。
在本人 feature 分支开发，PR 到 develop。共享协议变更同步更新样例、消费方和测试，邀请受影响成员复核。不要提交真实用户素材、签名和密钥。
提交前从仓库根运行 python -m unittest discover -s tests -v。Android 变更另跑 gradle -p android :app:assembleDebug。说明未运行的检查与原因。
D 使用 feature/video，在 competition/ 维护比赛产品片。video/ 是独立的应用内分镜实验，不属于 D 的任务。
