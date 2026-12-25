"""Build a self-contained, offline HTML snapshot. Never embed PR data in script."""
from datetime import datetime
from html import escape
from pathlib import Path
import re

ASSETS = Path(__file__).resolve().parents[1] / "assets"
GROUPS = {"all": "全部开放", "action": "待我跟进", "waiting": "等待他人",
          "ready": "等待合并", "stale": "长期搁置", "paused": "已暂停"}
CHANGES = {"new": "新加入", "resumed": "恢复跟进", "head": "有新提交", "flags": "状态变化",
           "review": "审查变化", "dependencies": "依赖变化", "feedback": "反馈变化",
           "threads": "讨论变化", "ci": "检查变化"}
CHECKS = {"SUCCESS": "通过", "FAILURE": "失败", "ERROR": "异常", "PENDING": "进行中",
          "EXPECTED": "等待中", None: "无记录"}
REVIEWS = {"CHANGES_REQUESTED": "要求修改", "APPROVED": "已批准",
           "REVIEW_REQUIRED": "需要审查", None: "无决定"}
MERGE = {"BLOCKED": "合并受阻", "DIRTY": "有冲突", "UNSTABLE": "检查未全部通过",
         "CLEAN": "无已知阻碍", "BEHIND": "分支落后", "DRAFT": "草稿",
         "HAS_HOOKS": "有合并钩子", "UNKNOWN": "待确认"}
URL = re.compile(r"https://github\.com/[\w.-]+/[\w.-]+/pull/[1-9]\d*(?:/files)?(?:#[\w.-]+)?")


def link(url, label):
    if not URL.fullmatch(url):
        return escape(label)
    return f'<a href="{escape(url)}" target="_blank" rel="noopener noreferrer">{escape(label)}</a>'


def repo(url):
    return "/".join(url.split("/")[3:5])


def ref(url):
    return f'{repo(url)} #{url.split("/")[-1]}'


def classify(row):
    """Group once, while retaining all independent signals in badges."""
    flags = row["flags"]
    if row["paused"]:
        return "paused", "延期至 " + row["until"] if row["until"] else "已暂停，等待手动恢复"
    if "changes_requested" in flags:
        count = row["active_threads"]
        return "action", f"核对 {count} 条未解决讨论与最新提交" if count else "核对修改要求是否已处理"
    if "conflict" in flags:
        return "action", "比较目标分支，确认冲突范围"
    if row["merge"] == "UNKNOWN" and "conflict" in row["previous"].get("flags", []):
        return "action", "上次存在冲突，需复核合并状态"
    if any(re.search(r"[?？]|\b(?:please|could you|can you|would you)\b|请确认|请修改",
                     item["text"], re.I) for item in row["evidence"]):
        return "action", "核对评论中的问题是否已回应"
    if "check_failure" in flags:
        return "action", "查看失败的检查，确认原因"
    if "stale" in flags:
        return "stale", "确认这项工作是否仍需推进"
    if row["open_dependencies"]:
        return "waiting", "等待前置 " + "、".join("#" + u.split("/")[-1] for u in row["open_dependencies"])
    if "draft" in flags:
        return "action", "确认草稿是否可以送审"
    if row["review"] == "APPROVED" and row["merge_status"] == "CLEAN" and (
            row["merge"] == "MERGEABLE" and row["ci"] in (None, "SUCCESS")):
        return "ready", "已获批准，等待维护者合并"
    if "blocked" in flags and row["review"] != "REVIEW_REQUIRED":
        return "waiting", "核对仓库的合并条件"
    if row["evidence"]:
        return "waiting", "有人工反馈，可展开核对"
    return "waiting", "等待审查或维护者反馈"


def badge(label, color="neutral"):
    return f'<span class="badge {color}">{escape(label)}</span>'


def signals(row, changed):
    flags = row["flags"]
    chips = []
    if "changes_requested" in flags:
        chips.append(badge("要求修改", "action"))
    if "conflict" in flags:
        chips.append(badge("合并冲突", "action"))
    if "check_failure" in flags:
        chips.append(badge("CI " + CHECKS[row["ci"]], "action"))
    if "draft" in flags:
        chips.append(badge("草稿", "purple"))
    if row["review"] == "APPROVED":
        chips.append(badge("已批准", "ready"))
    if row["open_dependencies"]:
        chips.append(badge("有依赖", "waiting"))
    if "blocked" in flags and "changes_requested" not in flags:
        chips.append(badge("合并受阻", "waiting"))
    if row["evidence"] and "changes_requested" not in flags:
        chips.append(badge("有反馈", "waiting"))
    if not chips:
        chips.append(badge("待审查" if row["review"] == "REVIEW_REQUIRED" else "开放中"))
    if "stale" in flags:
        chips.append(badge("≥ 30 天"))
    if row["ci"] and "check_failure" not in flags:
        chips.append(badge("CI " + CHECKS.get(row["ci"], row["ci"]),
                           "ready" if row["ci"] == "SUCCESS" else "waiting"))
    if changed:
        chips.append(badge(CHANGES[row["delta"][0]], "purple"))
    return "".join(chips)


def expand(row, index):
    lines = []
    if row["note"]:
        lines.append("<p><b>我的备注</b> " + escape(row["note"]) + "</p>")
    status = [f'审查 · {REVIEWS.get(row["review"], "未知")}',
              f'CI · {CHECKS.get(row["ci"], "未知")}',
              f'合并 · {MERGE.get(row["merge_status"], "待确认")}',
              f'未解决讨论 · {row["active_threads"]}']
    lines.append("<p>" + "　 /　 ".join(status) + "</p>")
    if row["delta"]:
        lines.append("<p><b>变化</b> " + "、".join(CHANGES[k] for k in row["delta"]) + "</p>")
    for key, title in (("open_dependencies", "等待前置"), ("related", "正文提及")):
        if row[key]:
            lines.append(f"<p><b>{title}</b> " + "　".join(link(u, ref(u)) for u in row[key]) + "</p>")
    for item in row["evidence"]:
        lines.append('<blockquote>' + link(item["url"], "@" + item["by"] + " ↗") +
                     "　" + escape((item["at"] or "")[:10]) + "<br>" + escape(item["text"]) + "</blockquote>")
    for hint in row["context"]:
        lines.append('<p class="hint">' + escape(hint) + "</p>")
    if row["limited"]:
        lines.append("<p>部分历史超出采样范围，请在 GitHub 查看完整讨论。</p>")
    return f'<div class="extra" id="extra-{index}" hidden>' + "".join(lines) + "</div>"


def entry(row, suggestion, index, priority, baseline):
    updated = datetime.fromisoformat(row["updated"].replace("Z", "+00:00")).astimezone()
    age = row["age_days"]
    relative = {0: "今天", 1: "昨天"}.get(age, f"{age} 天前")
    changed = int(bool(row["delta"]) and not baseline)
    related = int(bool(row["open_dependencies"] or row["related"] or row["mentioned_by"]))
    marker = f'<strong class="rank">优先 {priority}</strong>' if priority else ""
    advice = escape(suggestion)
    if priority:
        advice = f'<!--tip:{escape(row["url"])}-->{advice}<!--/tip-->'
    facts = []
    for title, key in (("前置", "open_dependencies"), ("提及", "related"), ("被引用", "mentioned_by")):
        if row[key]:
            facts.append(title + " " + " · ".join(link(u, ref(u)) for u in row[key]))
    relations = '<div class="relations">' + "　".join(facts) + "</div>" if facts else ""
    return f"""<article data-repo="{escape(repo(row['url']))}" data-changed="{changed}"
        data-related="{related}" data-stale="{int(age >= 30)}" data-time="{updated.timestamp()}" data-index="{index}">
      <div class="grid row">
        <div class="subject"><div class="ref">{marker}{link(row['url'], ref(row['url']) + ' ↗')}</div>
          <div class="title">{escape(row['title'])}</div>{relations}</div>
        <div class="chips">{signals(row, changed)}</div>
        <div class="next">{advice}</div>
        <time title="{updated:%Y-%m-%d %H:%M}">{relative}<small>{updated:%Y-%m-%d}</small></time>
        <button class="expand" aria-label="详情 {escape(ref(row['url']))}" aria-expanded="false"
          aria-controls="extra-{index}"><i></i></button>
      </div>{expand(row, index)}</article>"""


def refine(html, snapshot, tips):
    """Only replace plain text in marked priority slots from this exact scan."""
    if not snapshot.isdigit() or f'<!--snapshot:{snapshot}-->' not in html:
        raise ValueError("Dashboard changed. Use the current snapshot.")
    for url, tip in tips:
        start = f'<!--tip:{url}-->'
        if not URL.fullmatch(url) or html.count(start) != 1 or not tip.strip():
            raise ValueError("Expected a priority PR from this dashboard and nonempty advice.")
        before, rest = html.split(start)
        _, after = rest.split("<!--/tip-->", 1)
        html = before + start + escape(tip.strip()) + "<!--/tip-->" + after
    return html


def render(report, now):
    rows = sorted(report["items"], key=lambda r: (
        next((i for i, f in enumerate(("changes_requested", "conflict", "check_human_feedback",
                                       "check_failure")) if f in r["flags"]), 4),
        -datetime.fromisoformat(r["updated"].replace("Z", "+00:00")).timestamp()))
    by_url = {r["url"]: dict(r, mentioned_by=[]) for r in rows}
    for r in rows:
        for url in r["open_dependencies"] + r["related"]:
            by_url[url]["mentioned_by"].append(r["url"])
    groups = {key: [] for key in GROUPS}
    report["priorities"] = []
    report["snapshot"] = now.strftime("%Y%m%d%H%M%S%f")
    for i, row in enumerate(by_url.values()):
        group, tip = classify(row)
        rank = len(groups[group]) + 1 if group == "action" and len(groups[group]) < 3 else None
        if rank:
            report["priorities"].append(row["url"])
        groups[group].append(entry(row, tip, i, rank, report["baseline"]))
    counters, sections = [], []
    for key, label in GROUPS.items():
        size = len(groups[key]) if key != "all" else len(rows)
        counters.append(f'<button class="stat {key}" data-group="{key}" aria-pressed="{str(key == "all").lower()}">'
                        f'<span><b></b>{label}</span><strong>{size}</strong></button>')
        if key != "all" and size:
            sections.append(f'<section class="{key}" data-group="{key}"><h2><button aria-expanded="true">'
                            f'<i></i><b></b>{label} <span>{size}</span></button></h2>'
                            f'<div class="entries">{"".join(groups[key])}</div></section>')
    repos = sorted({repo(row["url"]) for row in rows}, key=str.lower)
    gone = report["no_longer_listed"]
    notice = ""
    if gone:
        notice = "<details><summary>已离开开放列表 · " + str(len(gone)) + "（状态待核实）</summary><p>" + (
            "　".join(link(u, ref(u)) for u in gone)) + "</p></details>"
    fields = dict(account=escape(report["account"]), timestamp=now.strftime("%Y-%m-%d %H:%M %Z"),
                  snapshot=report["snapshot"],
                  count=str(len(rows)), repos=str(len(repos)), stats="".join(counters),
                  options="".join(f"<option>{escape(r)}</option>" for r in repos),
                  rows="".join(sections), notice=notice)
    template = (ASSETS / "board.html").read_text(encoding="utf-8")
    return re.sub(r"\{\{(\w+)\}\}", lambda m: fields[m[1]], template)
