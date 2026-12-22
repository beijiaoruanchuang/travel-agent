# v1 联调协议

[test-fixtures/trip.json](../test-fixtures/trip.json) 是合成数据，仅打入 debug。UTF-8，version 为整数 1，tripId 和 city 为字符串。assets 是不含路径的素材 ID 列表。episodes 按经历顺序排列。

每项 episodeId 在旅程内唯一，place 为展示名，assetId 引用一条主证据。status 可取 planned、candidate、visited、unknown、cancelled、skipped。仅 visited 可进入回忆。share 为布尔值，明确为 true 才允许公开 place、tip。privateNote 永不对外。视频草稿仅供本人，durationMs 单位毫秒。

路线接口输入按顺序的各站停留分钟、相邻段分钟和可用分钟。负结果表示超时，缺段拒算。后续多证据、反馈和模型接口先补样例、兼容说明和测试再合并。
