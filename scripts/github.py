"""GitHub.com queries for the authenticated user's open pull requests."""
import json
import os
import subprocess
import time

QUERY = """
query Patrol($after:String) {
  viewer { login pullRequests(first:25,after:$after,states:[OPEN],
                              orderBy:{field:CREATED_AT,direction:ASC}) {
    totalCount pageInfo { hasNextPage endCursor }
    nodes {
      url title updatedAt isDraft mergeable mergeStateStatus reviewDecision
      headRefOid bodyText
      commits(last:1) { nodes { commit { committedDate statusCheckRollup { state } } } }
      comments(last:12) { totalCount nodes { author { login __typename } createdAt updatedAt bodyText url } }
      reviews(last:12) { totalCount nodes {
        author { login __typename } submittedAt updatedAt state bodyText url
      } }
      reviewThreads(last:50) { totalCount nodes {
        isOutdated isResolved comments(last:2) { nodes { author { login __typename } createdAt updatedAt bodyText url } }
      } }
    }
  } }
}
"""


def query(document, **variables):
    if not document.lstrip().startswith("query "):
        raise ValueError("Only named read queries are allowed")
    result = subprocess.run(
        ["gh", "api", "graphql", "--hostname", "github.com", "--input", "-"],
        input=json.dumps({"query": document, "variables": variables}),
        encoding="utf-8", capture_output=True, timeout=90,
        env={**os.environ, "GH_PROMPT_DISABLED": "1"},
    )
    if result.returncode:
        raise RuntimeError(result.stderr.strip()[:500] or "gh api failed")
    response = json.loads(result.stdout)
    if response.get("errors") or not response.get("data"):
        raise RuntimeError("Incomplete response from GitHub. Retry before saving.")
    return response["data"]


def collect(expected=None):
    cursor, items, account = None, {}, expected
    while True:
        viewer = query(QUERY, after=cursor)["viewer"]
        if account and viewer["login"].lower() != account.lower():
            raise RuntimeError("Active GitHub account differs from the requested account.")
        account = viewer["login"]
        page = viewer["pullRequests"]
        items.update((pr["url"], pr) for pr in page["nodes"])
        if not page["pageInfo"]["hasNextPage"]:
            break
        cursor = page["pageInfo"]["endCursor"]
        if not cursor:
            raise RuntimeError("Missing pagination cursor")
    if len(items) != page["totalCount"]:
        raise RuntimeError("The PR list changed while scanning. Please retry.")
    # GitHub computes mergeability lazily. Recheck only the uncertain items.
    unknown = [p for p in items.values() if p["mergeable"] == "UNKNOWN"]
    if unknown:
        time.sleep(2)
        for start in range(0, len(unknown), 20):
            group = unknown[start:start + 20]
            fields = []
            for i, pr in enumerate(group):
                owner, repo, _, number = pr["url"].split("/")[-4:]
                fields.append(
                    f'p{i}:repository(owner:{json.dumps(owner)},name:{json.dumps(repo)})'
                    f'{{pullRequest(number:{int(number)}){{mergeable mergeStateStatus}}}}'
                )
            result = query("query Refresh {" + " ".join(fields) + "}")
            for i, pr in enumerate(group):
                pr.update(result[f"p{i}"]["pullRequest"])
    return account, list(items.values())
