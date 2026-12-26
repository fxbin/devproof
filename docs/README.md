<!--
[INPUT]: 独立包的六个交互页面。
[OUTPUT]: 从缺陷复现进入任务续接、审查和交付核验。
[POS]: 沿用公开页面地址。
[PROTOCOL]: Update this header on change, then check AGENTS.md
-->
# 使用指南

打开[首页](index.html)，从“搜索回归”开始。先勾选慢网络用例，再切到“任务续接”，看看上次的完成记录能否支持今天的结论。点选上方图注可以逐项拿掉证据，比较结论如何变化。

六个示例只在浏览器里模拟。复制当前场景的请求，替换项目名和任务名后即可交给编程助手。实际修改和发布遵循项目授权。

- [三项工程原则](index.html#principles)用具体问题说明如何选择方法。
- [使用场景](architecture.html)模拟旧请求迟到导致的搜索回归。
- [发布与迁移](engineering.html)比较三组本地与远端迁移历史。
- [性能优化](matrix.html)对照三轮 LCP 测量，找出受到缓存影响的样本。另可[切换两项优化](matrix.html#ablation)查看交互影响。
- [项目记忆](agents.html#memory)演示首次修复、改变决定、复测完成。查看 [Agent Notes](agents.html#notes) 和 [Agent State](agents.html#state) 的文件示例，再[组合交接摘要](agents.html#handoff)。
- [版本演进](history.html)按阶段解释取舍，支持搜索版本号、日期、变更与提交缩写。
- [升级说明](release-notes.md)列出旧接口的替换方式。

## 维护

保留原有五页地址和版本页。主仓通过子树导出独立仓，发布检查覆盖六个页面、样式、脚本和四项图形资源。站点无构建步骤，离线浏览需保留 assets 目录。

当前开发线从 v7.5 重新出发。版本页按时间列出主要变更。页面和资源的当前版本由 `VERSION` 同步。更新时保留历史记录中的版本号。
