# PR Patrol · PR 巡检

[English](README.md)

把自己在 GitHub.com 各仓库提交的所有开放 PR 放进一份本地 HTML 看板。手动、首次、定时巡检都生成同一份完整清单。无需启动服务器，直接用浏览器打开。

## 安装与使用

准备 Python 3.10 以上版本和已登录的 GitHub CLI，用 `gh auth status` 核对账号。无需第三方 Python 包。选择一个或两个客户端，跳过已安装的目录。

```sh
git clone https://github.com/cumin777/pr-patrol.git ~/.codex/skills/pr-patrol
git clone https://github.com/cumin777/pr-patrol.git ~/.claude/skills/pr-patrol
```

在新会话里输入 Codex 的 `$pr-patrol` 或 Claude Code 的 `/pr-patrol`。也可以在安装目录手动运行以下命令，替换 YOUR_LOGIN。

```sh
python -X utf8 scripts/scan.py --account YOUR_LOGIN --dashboard --record
```

打开返回的 `dashboard` 路径，默认是 `~/.pr-patrol/<login>.html`。收藏这个文件，每次巡检后重新加载即可。浏览器刷新本身不会查询 GitHub。

- 默认展开所有分组。点击状态卡片筛选，也可按仓库、变化、关联与依赖、30 天未更新筛选，或按组内更新时间排序。展开每行查看审查、检查、反馈原文和本地备注。
- 仅优先建议最多三条。命令行提供规则建议，智能助手可结合本次反馈细化建议。分组属于推断，需结合原始讨论判断。长期未更新且存在冲突的 PR 优先归入待我跟进。
- 可以让助手记录备注、延期到指定日期、暂停或恢复某条 PR。暂停和延期项始终可见，暂停期间不参与优先推荐。到期后在下一次巡检恢复。

## 自动巡检

选择 Codex 自动化或 Claude Desktop 定时任务中的一个。工作目录用安装目录，建议本地时间每周一至周五上午 10 点运行。安装技能不会自动创建计划，设备和调度程序需要可用。

> 读取 SKILL.md，运行 python -X utf8 scripts/scan.py --account YOUR_LOGIN --dashboard --record。按技能说明完善优先建议，每次都返回本地看板链接和总数。失败时报告。只读巡检，禁止代我处理 PR。

每次成功巡检更新同一账号的基线，变化相对于上次记录。没有单独的周报或每七天重复提醒。未更新满 30 天仍可筛选。

## 记录、隐私与范围

两个客户端共用 `~/.pr-patrol/<login>.json` 和同名 HTML。可用 `PR_PATROL_HOME` 指向仓库之外的其他目录。看板及扫描结果可能包含私有仓库名称、反馈和个人备注。请在可信会话中使用，不要公开这些文件。

扫描器分页读取全部开放 PR，每条采样最近 12 条普通评论、12 次审查和 50 个审查讨论，超出时标明局限。只自动识别明确的同仓库前置关系，正文引用的其他本人开放 PR 单独标注。离开开放列表未必代表已合并。完整命令和测试见英文说明。
