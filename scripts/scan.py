"""Read-only PR triage with a local, account-specific checkpoint."""
import argparse
from datetime import date, datetime
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

import github
import dashboard

PR_URL = r"https://github\.com/[\w.-]+/[\w.-]+/pull/[1-9]\d*"
FAILED = {"FAILURE", "ERROR"}


def dependencies(pr, open_urls):
    """Infer only explicit same-repository prerequisites authored by this user."""
    base = pr["url"].rsplit("/", 1)[0]
    references = set()
    for line in pr["bodyText"].splitlines():
        for match in re.finditer(
                r"(?:depends on|stacked on|after|on top of(?: the board definition)?|依赖)"
                r"\s*((?:#\d+)(?:\s*(?:,|and|&)\s*#\d+)*)|(#\d+)\s*[—:-]+\s*merge it first",
                line, re.I):
            if re.search(r"#\d+", line[:match.start()].rsplit(".", 1)[-1]):
                continue  # The subject may be a different PR.
            for number in re.findall(r"#(\d+)", match[0]):
                url = f"{base}/{number}"
                if url != pr["url"] and url in open_urls:
                    references.add(url)
    return sorted(references)


def state_path(login):
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", login):
        raise ValueError("Invalid account name")
    home = Path(os.environ.get("PR_PATROL_HOME") or Path.home() / ".pr-patrol")
    return home / (login.lower() + ".json")


def read(path):
    if not path.exists():
        return {"version": 1, "seen": {}, "prefs": {}}
    state = json.loads(path.read_text(encoding="utf-8"))
    if state.get("version") != 1:
        raise ValueError("Unsupported checkpoint version")
    return state


def save(path, state):
    write_text(path, json.dumps(state, indent=2, ensure_ascii=False))


def write_text(path, content):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    temp = tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False)
    try:
        with temp:
            temp.write(content)
        os.replace(temp.name, path)
    finally:
        Path(temp.name).unlink(missing_ok=True)


def human(comment):
    author = comment.get("author") or {}
    return author.get("__typename") == "User" and author["login"]


def excerpt(comment):
    return {"by": human(comment), "url": comment["url"],
            "updated": comment.get("updatedAt"),
            "at": comment.get("createdAt") or comment.get("submittedAt"),
            "text": " ".join(comment["bodyText"].split())[:480]}


def inspect(pr, login, today):
    commit = pr["commits"]["nodes"][-1]["commit"]
    checks = (commit["statusCheckRollup"] or {}).get("state")
    threads = [t for t in pr["reviewThreads"]["nodes"]
               if not t["isResolved"] and not t["isOutdated"]]
    evidence = []
    messages = [m for m in pr["comments"]["nodes"] if human(m)]
    for message in reversed(messages):
        if human(message) == login:
            break
        evidence.append(excerpt(message))
    for thread in threads:
        notes = thread["comments"]["nodes"]
        if notes and human(notes[-1]) and human(notes[-1]) != login:
            evidence.append(excerpt(notes[-1]))
    for review in pr["reviews"]["nodes"]:
        if (human(review) and human(review) != login and review["submittedAt"]
                and review["state"] in {"CHANGES_REQUESTED", "COMMENTED"}
                and review["submittedAt"] >= commit["committedDate"]
                and review["bodyText"].strip()):
            evidence.append(excerpt(review))
    evidence.sort(key=lambda e: e["updated"] or e["at"], reverse=True)
    age = (today - datetime.fromisoformat(pr["updatedAt"].replace("Z", "+00:00"))
           .astimezone().date()).days
    flags = []
    if pr["reviewDecision"] == "CHANGES_REQUESTED":
        flags.append("changes_requested")
    if evidence:
        flags.append("check_human_feedback")
    if pr["mergeable"] == "CONFLICTING":
        flags.append("conflict")
    if checks in FAILED:
        flags.append("check_failure")
    if age >= 30:
        flags.append("stale")
    if pr["isDraft"]:
        flags.append("draft")
    if pr["mergeStateStatus"] == "BLOCKED":
        flags.append("blocked")
    hints = [line.strip()[:280] for line in pr["bodyText"].splitlines()
             if re.search(r"depend[s ]|stacked on|prerequisite|merge it first|"
                          r"after #|paused|draft until|依赖|暂停|等待", line, re.I)]
    return dict(url=pr["url"], title=pr["title"], updated=pr["updatedAt"], flags=flags, ci=checks,
                review=pr["reviewDecision"], merge=pr["mergeable"],
                merge_status=pr["mergeStateStatus"], age_days=age,
                active_threads=len(threads), evidence=evidence[:5], context=hints[:5],
                limited=[k for k in ("comments", "reviews", "reviewThreads")
                         if pr[k]["totalCount"] > len(pr[k]["nodes"])])


def patrol(prs, login, state, today, changes=False):
    seen, prefs = state["seen"], state["prefs"]
    queue, next_seen, muted = [], {}, 0
    open_urls = {pr["url"] for pr in prs}
    for pr in prs:
        row = inspect(pr, login, today)
        row["open_dependencies"] = dependencies(pr, open_urls)
        row["related"] = references(pr, open_urls, row["open_dependencies"])
        url, flags = row["url"], row["flags"]
        pref, prev = prefs.get(url, {}), seen.get(url, {})
        until = pref.get("until")
        hidden = pref.get("ignore") or (until and until > today.isoformat())
        summary = dict(head=pr["headRefOid"], flags=flags, review=row["review"],
                       dependencies=row["open_dependencies"],
                       feedback={e["url"]: e["updated"] for e in row["evidence"]},
                       threads=row["active_threads"], ci=row["ci"])
        before = prev.get("summary", {})
        # A transient UNKNOWN must neither clear a conflict nor repeatedly announce it.
        if row["merge"] == "UNKNOWN" and "conflict" in before.get("flags", []):
            summary["flags"] = sorted(set(flags + ["conflict"]))
        else:
            summary["flags"] = sorted(flags)
        delta = [k for k, value in summary.items() if value != before.get(k)]
        if not prev:
            delta = ["new"]
        if pref.get("wake") or (until and until <= today.isoformat()):
            delta.append("resumed")
            pref.pop("until", None)
            pref.pop("wake", None)
        if hidden:
            muted += 1
        if not changes or (delta and not hidden):
            row.update(note=pref.get("note", ""), delta=delta, previous=before,
                       paused=bool(hidden), until=pref.get("until"))
            queue.append(row)
        next_seen[url] = {"summary": summary}
    gone = [u for u in seen if u not in next_seen and not prefs.get(u, {}).get("ignore")
            and prefs.get(u, {}).get("until", "") <= today.isoformat()]
    state["seen"] = next_seen
    first = "as_of" not in state
    state["as_of"] = today.isoformat()
    priority = ["changes_requested", "check_human_feedback", "conflict",
                "check_failure", "stale"]
    queue.sort(key=lambda r: (next((i for i, flag in enumerate(priority)
                                   if flag in r["flags"]), len(priority)), -r["age_days"]))
    return dict(account=login, date=state["as_of"], baseline=first, open=len(prs),
                repos=len({p["url"].split("/pull/")[0] for p in prs}),
                muted=muted, no_longer_listed=gone, items=queue)


def references(pr, urls, dependencies):
    """Explicit links are related work, not necessarily prerequisites."""
    body = pr["bodyText"]
    refs = {link.lower() for link in re.findall(PR_URL, body)}
    base = pr["url"].rsplit("/", 1)[0].lower()
    for repo, number in re.findall(r"(?<![\w/])(?:([\w.-]+/[\w.-]+))?#(\d+)\b", body):
        prefix = f"https://github.com/{repo.lower()}/pull" if repo else base
        refs.add(f"{prefix}/{number}")
    return sorted(url for url in urls - {pr["url"]} - set(dependencies) if url.lower() in refs)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--account", help="Require this GitHub login")
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--changes", action="store_true", help="Only changes and reminders (JSON)")
    mode.add_argument("--dashboard", action="store_true", help="Write the full local HTML board")
    cli.add_argument("--record", action="store_true", help="Advance the local checkpoint")
    commands = cli.add_subparsers(dest="action")
    refine = commands.add_parser("refine", help="Add specific advice to the current board")
    refine.add_argument("snapshot")
    refine.add_argument("--tip", nargs=2, action="append", required=True, metavar=("URL", "TEXT"))
    for name in ("note", "snooze", "ignore", "resume"):
        sub = commands.add_parser(name)
        sub.add_argument("url")
        if name in ("note", "snooze"):
            sub.add_argument("value")
    args = cli.parse_args()
    today = date.today()
    if args.action == "refine":
        if not args.account:
            cli.error("Supply --account before refine")
        board = state_path(args.account).with_suffix(".html")
        html = dashboard.refine(board.read_text(encoding="utf-8"), args.snapshot, args.tip)
        write_text(board, html)
        print(board.resolve())
        return
    if args.action:
        if not args.account or not re.fullmatch(PR_URL, args.url):
            cli.error("Supply --account before the action and a canonical GitHub PR URL")
        path = state_path(args.account)
        state = read(path)
        pref = state["prefs"].setdefault(args.url, {})
        if args.action == "note":
            pref["note"] = args.value
        else:
            pref.pop("ignore", None)
            pref.pop("until", None)
            pref.pop("wake", None)
            if args.action == "snooze":
                until = date.fromisoformat(args.value)
                if until <= today:
                    cli.error("Snooze until a future local date")
                pref["until"] = until.isoformat()
            elif args.action == "ignore":
                pref["ignore"] = True
            else:
                pref["wake"] = True
        save(path, state)
        print("Saved locally")
        return
    login, prs = github.collect(args.account)
    path = state_path(login)
    state = read(path)
    output = patrol(prs, login, state, today, args.changes)
    if args.dashboard:
        board = path.with_suffix(".html").resolve()
        if len(output["items"]) != output["open"]:
            raise RuntimeError("Incomplete dashboard")
        write_text(board, dashboard.render(output, datetime.now().astimezone()))
        output["dashboard"] = str(board)
    if args.record:
        save(path, state)
    print(json.dumps(output, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        main()
    except (RuntimeError, OSError, ValueError, KeyError, IndexError, TypeError,
            subprocess.TimeoutExpired) as error:
        sys.exit(f"Scan failed. Checkpoint not advanced. {error}")
