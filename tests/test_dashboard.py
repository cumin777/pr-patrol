from datetime import datetime
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from test_patrol import DAY, URL, message, pr, scan

NOW = datetime(2026, 1, 10, 12, 30)


class TestBoard(unittest.TestCase):
    def setUp(self):
        self.state = {"version": 1, "prefs": {}, "seen": {}}

    def board(self, items):
        self.report = scan.patrol(items, "me", self.state, DAY)
        return scan.dashboard.render(self.report, NOW)

    def test_all_rows_reappear_even_if_unchanged_or_paused(self):
        prs = [pr(URL[:-1] + str(i)) for i in range(1, 42)]
        for item in prs:
            item["reviewDecision"] = "CHANGES_REQUESTED"
        self.state["prefs"][URL] = {"ignore": True}
        self.state["prefs"][prs[1]["url"]] = {"until": "2026-02-10", "note": "Recheck"}
        self.board(prs)
        html = self.board(prs)
        self.assertEqual(self.report["muted"], 2)
        self.assertEqual(html.count("<article "), 41)
        self.assertEqual(self.report["open"], len(self.report["items"]))
        self.assertIn("Recheck", html)
        self.assertIn("2026-02-10", html)
        self.assertEqual(len(self.report["priorities"]), 3)
        self.assertTrue(set(self.report["priorities"]).isdisjoint([URL, prs[1]["url"]]))
        self.assertFalse(any(r["delta"] for r in self.report["items"]))

    def test_safety_and_snapshot(self):
        item = pr()
        item.update(title='<script>bad()</script> {{rows}}', reviewDecision="CHANGES_REQUESTED")
        item["comments"]["nodes"] = [dict(message("dev"), url="javascript:bad()", bodyText="<img>")]
        self.state["prefs"][URL] = {"note": "</div><img>"}
        html = self.board([item])
        self.assertNotIn("bad()", html.replace("&lt;script&gt;bad()&lt;/script&gt;", ""))
        self.assertNotIn("<img>", html)
        self.assertIn("{{rows}}", html)
        snapshot = self.report["snapshot"]
        improved = scan.dashboard.refine(html, snapshot, [(URL, "Check <example>")])
        self.assertIn("Check &lt;example&gt;", improved)
        for key, url in [("0", URL), (snapshot, URL + "2")]:
            with self.assertRaises(ValueError):
                scan.dashboard.refine(html, key, [(url, "review")])

    def test_explicit_mentions_are_not_dependencies(self):
        other = "https://github.com/org/upstream/pull/98"
        base = pr()
        base["bodyText"] = "Depends on #2. Related org/upstream#98"
        self.board([base, pr(URL[:-1] + "2"), pr(other)])
        row = next(i for i in self.report["items"] if i["url"] == URL)
        self.assertEqual(row["related"], [other])
        self.assertEqual(row["open_dependencies"], [URL[:-1] + "2"])

    def test_classification(self):
        item = pr()
        for fields, expected in [
            ({"comments": {"totalCount": 1, "nodes": [dict(message("dev"), bodyText="Thanks!")] }}, "waiting"),
            ({"reviewDecision": "APPROVED"}, "ready"),
            ({"mergeStateStatus": "BLOCKED"}, "waiting"),
            ({"updatedAt": "2025-11-01T00:00:00Z"}, "stale"),
            ({"mergeable": "CONFLICTING"}, "action"),
        ]:
            item.update(fields)
            self.board([item])
            self.assertEqual(scan.dashboard.classify(self.report["items"][0])[0], expected)

    def test_empty_account(self):
        html = self.board([])
        self.assertEqual(self.report["priorities"], [])
        self.assertNotIn("<article ", html)

    def test_failed_write_does_not_advance_checkpoint(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "me.json"
            scan.save(path, self.state)
            with patch.object(scan, "state_path", return_value=path), \
                    patch.object(scan.github, "collect", return_value=("me", [pr()])), \
                    patch.object(sys, "argv", ["scan.py", "--dashboard", "--record"]), \
                    patch.object(scan, "write_text", side_effect=OSError):
                with self.assertRaises(OSError):
                    scan.main()
            self.assertEqual(scan.read(path), self.state)
