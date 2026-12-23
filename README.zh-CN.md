# PR Patrol · PR 巡检

[English](README.md)

把自己在 GitHub.com 不同仓库提交的开放 PR 汇总到一起。Codex 和 Claude Code 共用同一份 Skill，帮你找出需要回复的评论、要求修改的审查、合并冲突和刚解除的依赖。是否处理、如何处理由你决定。

## 安装和调用

准备 Python 3.10 以上版本及已登录的 GitHub CLI，用 `gh auth status` 核对账号。无需安装第三方 Python 包。选装任意一端或同时安装两端，已安装的跳过。

```sh
git clone https://github.com/cumin777/pr-patrol.git ~/.codex/skills/pr-patrol
git clone https://github.com/cumin777/pr-patrol.git ~/.claude/skills/pr-patrol
```

打开新会话，在 Codex 输入 `$pr-patrol 看看今天哪些 PR 在等我`，或在 Claude Code 输入 `/pr-patrol`。

- “把这个 PR 延后到下周五提醒我。” 到期后再回到队列。
- “记一下，这条已经跑通编译，下次从 B 版硬件实测开始。” 备注只保存到本机。
- “暂停这条，直到我说恢复。” 暂停和恢复都不会改变 GitHub 状态。

## 自动巡检

在 Codex 自动化或 Claude Desktop 定时任务中任选一端。将工作目录设为安装目录，选择本地时间周一至周五上午 10 点。把下面的 YOUR_LOGIN 改成自己的 GitHub 用户名。

> 读取 SKILL.md，运行 python -X utf8 scripts/scan.py --account YOUR_LOGIN --changes --record。按功能归组，最多列三件需要我评估的事。附原始链接、证据和下一步建议。没有实质变化就安静结束，失败时报告。只读巡检，禁止代我处理 PR。

单独安装 Skill 不会自动启用定时任务。本地执行需要设备与调度程序可用。周一到周五按自然星期计算，不随法定节假日或调休变化。

## 记录和范围

第一次记录会建立基线，后续比较提交、审查、检查结果、人工反馈及前置关系。持续未处理的信号每七天复查一次，30 天未更新视为长期搁置。手动运行 `python -X utf8 scripts/scan.py` 查看完整 JSON，不会覆盖定时巡检的进度。

默认记录在 `~/.pr-patrol/<login>.json`，可用 `PR_PATROL_HOME` 改到仓库外的其他位置。两个客户端共享同一份记录，只需启用一个定时任务。记录包含 PR 链接、提交编号、状态、反馈链接和个人备注。扫描结果会向当前 AI 会话提供评论片段，也可能包含私有仓库内容。请勿公开这些数据。

脚本分页读取全部开放 PR。每条抽取最近 12 条普通评论、12 次审查及 50 个审查讨论，超出时会显示 `limited`。只自动识别明确写出的同仓库前置关系，且前置 PR 需在本人开放列表中。某条消失时，需先核实是否确实合并。完整命令及测试方法见 [英文说明](README.md)。
