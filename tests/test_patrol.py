from datetime import date, timedelta
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import scan

DAY = date(2026, 1, 10)
URL = "https://github.com/example/demo/pull/1"


def pr(url=URL):
    p = dict(url=url, title="Example", bodyText="", headRefOid="abc", isDraft=False,
             reviewDecision=None, mergeable="MERGEABLE", mergeStateStatus="CLEAN",
             updatedAt="2026-01-09T12:00:00Z")
    p["commits"] = {"nodes": [{"commit": {"committedDate": p["updatedAt"],
                                           "statusCheckRollup": None}}]}
    for k in ("comments", "reviews", "reviewThreads"):
        p[k] = {"totalCount": 0, "nodes": []}
    return p


def message(login, kind="User"):
    return {"author": {"login": login, "__typename": kind}, "url": URL + "#comment",
            "bodyText": "Could you test?", "createdAt": "2026-01-10T08:00:00Z"}


class TestPatrol(unittest.TestCase):
    def setUp(self):
        self.state = {"version": 1, "seen": {}, "prefs": {}}
        self.p = pr()

    def run_scan(self, offset=0, items=None):
        return scan.patrol([self.p] if items is None else items, "me", self.state,
                           DAY + timedelta(days=offset), True)

    def test_new_then_quiet_then_failure(self):
        self.assertTrue(self.run_scan()["baseline"])
        self.assertFalse(self.run_scan(1)["items"])
        self.p["commits"]["nodes"][0]["commit"]["statusCheckRollup"] = {"state": "FAILURE"}
        self.assertIn("check_failure", self.run_scan(1)["items"][0]["flags"])
        self.assertFalse(self.run_scan(2)["items"])
        self.assertEqual(self.run_scan(8)["items"][0]["delta"], ["weekly_recheck"])

    def test_human_feedback_and_author_reply(self):
        self.p["comments"]["nodes"] = [message("dev"), message("ci", "Bot")]
        self.p["isDraft"] = True
        self.assertEqual(self.run_scan()["items"][0]["evidence"][0]["by"], "dev")
        self.p["comments"]["nodes"].append(message("me"))
        self.assertFalse(self.run_scan()["items"][0]["evidence"])

    def test_snooze_ignore_and_resume(self):
        pref = self.state["prefs"][URL] = {"until": "2026-01-12", "note": "Board B"}
        self.assertFalse(self.run_scan()["items"])
        self.assertEqual(self.run_scan(2)["items"][0]["note"], "Board B")
        self.assertFalse(self.run_scan(3)["items"])
        pref["ignore"] = True
        self.p["headRefOid"] = "def"
        self.assertEqual(self.run_scan(4)["muted"], 1)
        pref.pop("ignore")
        pref["wake"] = True
        self.assertIn("resumed", self.run_scan(5)["items"][0]["delta"])

    def test_dependency_left_open_set(self):
        self.p["bodyText"] = "After #2 and #3 merge, test again"
        other = pr(URL[:-1] + "2")
        self.run_scan(items=[self.p, other])
        result = self.run_scan(1)
        self.assertEqual(result["no_longer_listed"], [other["url"]])
        self.assertIn("dependencies", result["items"][0]["delta"])

    def test_dependency_of_a_different_pr(self):
        self.p["bodyText"] = "First consumer: #8, stacked on #2."
        self.assertEqual(scan.dependencies(self.p, {URL[:-1] + "2"}), [])

    def test_edited_feedback(self):
        note = message("dev")
        self.p["comments"]["nodes"] = [note]
        self.run_scan()
        note.update(bodyText="New question", updatedAt="2026-01-11T08:00:00Z")
        self.assertIn("feedback", self.run_scan(1)["items"][0]["delta"])

    def test_unknown_does_not_resolve_conflict(self):
        self.p["mergeable"] = "CONFLICTING"
        self.run_scan()
        self.p["mergeable"] = "UNKNOWN"
        self.assertFalse(self.run_scan(1)["items"])

    def test_account_guard_and_truncation(self):
        with patch.object(scan.github, "query", return_value={"viewer": {"login": "me"}}):
            with self.assertRaises(RuntimeError):
                scan.github.collect("someone-else")
        self.p["comments"]["totalCount"] = 30
        self.assertIn("comments", self.run_scan()["items"][0]["limited"])

    def test_pagination_and_mismatch(self):
        def page(number, more, total=2):
            return {"viewer": {"login": "me", "pullRequests": {
                "nodes": [pr(URL[:-1] + str(number))], "totalCount": total,
                "pageInfo": {"hasNextPage": more, "endCursor": "next"}}}}
        with patch.object(scan.github, "query", side_effect=[page(1, True), page(2, False)]):
            self.assertEqual(len(scan.github.collect("me")[1]), 2)
        with patch.object(scan.github, "query", return_value=page(1, False)):
            with self.assertRaises(RuntimeError):
                scan.github.collect("me")

    def test_state_roundtrip_and_mutation_guard(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "state.json"
            self.run_scan()
            scan.save(path, self.state)
            self.assertEqual(scan.read(path), self.state)
        with self.assertRaises(ValueError):
            scan.github.query("mutation Write { example }")
