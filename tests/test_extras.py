"""Priority tags, optional extras and auto-pause. Run: python3 -m unittest discover -s tests"""

import json
import os
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(__file__))
from test_bugme import HOUR, MIN, SCRIPT, BugmeCase  # noqa: E402

DAY = 24 * HOUR


class Extras(BugmeCase):
    def items(self):
        d = os.path.join(self.home, "projects")
        f = [x for x in os.listdir(d) if x.endswith(".json")][0]
        with open(os.path.join(d, f), encoding="utf-8") as fh:
            return {i["id"]: i for i in json.load(fh)["items"]}

    def start(self, source="startup"):
        return self.hook("session-start", source=source)

    def git(self, *args):
        subprocess.run(["git", *args], cwd=self.project, check=True, capture_output=True,
                       env={**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
                            "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t",
                            "GIT_AUTHOR_DATE": f"@{int(self.t)} +0000", "GIT_COMMITTER_DATE": f"@{int(self.t)} +0000"})

    # ---- priority tags -------------------------------------------------------------------
    def test_priority_forms(self):
        self.assertIn("URGENT", self.cli("add", "!fix big bug").stdout)
        self.assertIn("URGENT", self.cli("add", "!", "checkout", "crashes").stdout)
        self.assertIn("URGENT", self.cli("add", "-", stdin="!!! db is on fire\n").stdout)
        self.cli("add", "plain one")
        self.assertIn("Marked URGENT: bugme #4", self.cli("!", "4").stdout)
        self.assertIn("Marked URGENT", self.cli("add", "! #4").stdout)  # "! 4" via add marks, doesn't add
        self.assertIn("No longer urgent: bugme #4", self.cli("normal", "4").stdout)
        self.assertIn("URGENT", self.cli("!quick", "one").stdout)  # "bugme !quick one"
        it = self.items()
        self.assertEqual(it[1]["text"], "fix big bug")
        self.assertEqual(it[2]["text"], "checkout crashes")
        self.assertEqual(it[3]["text"], "db is on fire")
        self.assertFalse(it[4]["urgent"])
        self.assertEqual(len(it), 5)
        self.assertEqual(self.cli("add", "!", ok=False).returncode, 1)
        self.assertEqual(self.cli("add", "!!!", ok=False).returncode, 1)
        out = self.cli("list").stdout.splitlines()
        self.assertIn("#1 ! fix big bug", out[1])  # urgent first, marked with !

    def test_urgent_items_come_up_twice_as_often_and_skip_relevance(self):
        self.cli("add", "normal thing about databases")
        self.cli("add", "!urgent thing about billing")
        self.prompt(after_min=0)
        self.say("bugme #1 bugme #2")
        forced = {1: [], 2: []}
        for _ in range(3):
            for _, ctx in self.work(8 * 60, step=5):
                for n in (1, 2):
                    if f"MUST MENTION bugme #{n}" in ctx:
                        forced[n].append(self.t)
            self.t += 16 * HOUR
        self.assertGreaterEqual(len(forced[2]), 2 * max(1, len(forced[1])) - 1, forced)
        # the urgent item is offered even when the prompt is about something else
        self.t += 2 * HOUR
        ctx = self.prompt("let's tune the databases query planner", after_min=30)
        self.assertIn("bugme #2 (URGENT)", ctx)

    # ---- toggles -------------------------------------------------------------------------
    def test_feature_toggles(self):
        out = self.cli("features").stdout
        self.assertIn("[on ] count", out)
        for k in ("recap", "stale", "wrapup", "fixed", "autopause"):
            self.assertIn(f"[off] {k}", out)
        self.assertIn("[on ] recap", self.cli("enable", "weekly-recap").stdout)
        self.assertIn("[off] count", self.cli("disable", "count").stdout)
        self.assertIn("[on ] autopause", self.cli("enable", "auto-pause").stdout)
        self.assertEqual(self.cli("enable", "bogus", ok=False).returncode, 1)
        out = self.cli("enable", "all").stdout
        self.assertNotIn("[off]", out)
        out = self.cli("disable", "all").stdout
        self.assertNotIn("[on ]", out)
        self.assertIn("extras:    none", self.cli("status").stdout)

    # ---- 1. session-start count ----------------------------------------------------------
    def test_session_count_on_by_default(self):
        self.cli("add", "a")
        self.cli("add", "!b")
        self.t += 8 * DAY
        self.cli("add", "c")
        ctx = self.start()
        self.assertIn("Add this line exactly: 3 open, 1 urgent, 2 untouched for a week.", ctx)
        self.cli("disable", "count")
        self.t += 1 * HOUR
        self.assertNotIn("SESSION COUNT", self.start() or "")

    def test_no_count_with_zero_items_or_while_snoozed(self):
        self.assertIsNone(self.start())
        self.cli("add", "a")
        self.cli("snooze", "3h")
        self.assertNotIn("SESSION COUNT", self.start() or "")

    # ---- 2. weekly recap -----------------------------------------------------------------
    def test_weekly_recap(self):
        self.cli("enable", "recap")
        self.cli("add", "a")
        self.cli("add", "b")
        self.start()  # first run only sets the baseline
        self.t += 2 * DAY
        self.cli("done", "1")
        self.cli("add", "c")
        self.t += 5 * DAY + HOUR
        ctx = self.start()
        self.assertIn("This week: closed 1, added 1, 2 still open.", ctx)
        self.t += 1 * HOUR
        self.assertNotIn("WEEKLY RECAP", self.start() or "")  # once a week

    def test_recap_off_by_default(self):
        self.cli("add", "a")
        for _ in range(3):
            self.t += 8 * DAY
            self.assertNotIn("WEEKLY RECAP", self.start() or "")

    # ---- 3. stale check ------------------------------------------------------------------
    def test_stale_check(self):
        self.cli("enable", "stale")
        self.cli("add", "ancient thing")
        self.t += 31 * DAY
        self.cli("add", "fresh thing")
        ctx = self.start()
        self.assertIn("STALE ITEM: bugme #1", ctx)
        self.assertIn("Fix it or drop it", ctx)
        self.assertNotIn("?", ctx.split("STALE ITEM")[1].split("\n")[0])
        self.t += 2 * HOUR
        self.assertNotIn("STALE ITEM", self.start() or "")  # at most once a day, then weekly per item

    def test_stale_off_by_default(self):
        self.cli("add", "ancient")
        self.t += 60 * DAY
        self.assertNotIn("STALE", self.start())

    # ---- 4. wrap-up ----------------------------------------------------------------------
    def test_wrapup_on_leaving_phrase(self):
        self.cli("enable", "wrapup")
        self.cli("add", "typo in footer")
        self.cli("add", "rewrite auth layer")
        self.prompt(after_min=0)
        ctx = self.prompt("ok I'm done for today, thanks", after_min=2)
        self.assertIn("WRAP-UP", ctx)
        self.assertIn("quickest", ctx)

    def test_wrapup_after_long_session_once(self):
        self.cli("enable", "wrapup")
        self.cli("add", "a")
        self.start()
        fired = [c for _, c in self.work(200, step=5) if "WRAP-UP" in c]
        self.assertEqual(len(fired), 1)

    def test_wrapup_off_by_default(self):
        self.cli("add", "a")
        self.prompt(after_min=0)
        self.assertNotIn("WRAP-UP", self.prompt("done for today", after_min=30) or "")

    # ---- 5. fixed-it detection -----------------------------------------------------------
    def test_fixed_detection_from_commits(self):
        self.tmp_git()
        self.cli("enable", "fixed")
        self.cli("add", "login button flickers on safari")
        self.cli("add", "unrelated docs typo")
        self.start()
        self.git("commit", "--allow-empty", "-m", "Fix login button flicker on Safari")
        self.t += 5 * MIN
        ctx = self.prompt("next", after_min=1)
        self.assertIn("POSSIBLY FIXED", ctx)
        self.assertIn("bugme #1", ctx.split("POSSIBLY FIXED")[1])
        self.assertNotIn("bugme #2", ctx.split("POSSIBLY FIXED")[1].split("For each")[0])
        self.git("commit", "--allow-empty", "-m", "chore: closes bugme #2")
        self.t += 5 * MIN
        ctx = self.prompt("next", after_min=1)
        self.assertIn("bugme #2", ctx)
        self.t += 5 * MIN
        self.assertNotIn("POSSIBLY FIXED", self.prompt("next", after_min=1) or "")  # each commit once

    def test_fixed_without_git_is_harmless(self):
        import shutil
        shutil.rmtree(os.path.join(self.project, ".git"))
        self.cli("enable", "fixed")
        self.cli("add", "a")
        self.t += 30 * HOUR
        self.assertIsNotNone(self.prompt("x"))

    def tmp_git(self):
        import shutil
        shutil.rmtree(os.path.join(self.project, ".git"))
        self.git("init", "-q")

    # ---- auto-pause ----------------------------------------------------------------------
    def test_autopause_and_resume(self):
        self.cli("enable", "autopause")
        self.cli("add", "a")
        self.cli("add", "b")
        self.prompt(after_min=0)
        ctx = self.prompt("done coding for now, tell me about a good movie", after_min=2)
        self.assertIn("Paused bugme.", ctx)
        self.assertNotIn("REMINDER", ctx)
        # while paused: no reminders, only a short paused note, even after days
        self.t += 30 * HOUR
        ctx = self.prompt("what about sci-fi?", after_min=1)
        self.assertIn("<bugme-paused>", ctx)
        self.assertNotIn("MUST MENTION", ctx)
        self.assertIn("Resumed bugme. 2 open.", self.cli("resume").stdout)
        self.assertIn("MUST MENTION", self.prompt("back to the code", after_min=1))

    def test_manual_pause_resume_and_snooze_alias(self):
        self.cli("add", "a")
        self.assertIn("Paused bugme", self.cli("pause").stdout)
        self.t += 30 * HOUR
        self.assertIn("<bugme-paused>", self.prompt("x"))
        self.cli("resume")
        self.assertIn("Snoozed", self.cli("pause", "90m").stdout)  # with a duration it's a snooze
        self.assertIn("Resumed bugme", self.cli("resume").stdout)
        self.assertIn("wasn't paused", self.cli("resume").stdout)

    def test_new_session_clears_pause(self):
        self.cli("add", "a")
        self.cli("pause")
        self.t += 1 * HOUR
        ctx = self.start("startup")
        self.assertNotIn("<bugme-paused>", ctx)
        self.cli("pause")
        ctx = self.start("resume")  # resuming the same conversation keeps a recent pause
        self.assertIn("<bugme-paused>", ctx)

    def test_autopause_off_by_default(self):
        self.cli("add", "a")
        self.prompt(after_min=0)
        self.t += 30 * HOUR
        ctx = self.prompt("done coding for now, tell me about a movie")
        self.assertNotIn("Paused bugme", ctx)

    def test_every_extra_is_a_statement(self):
        self.tmp_git()
        self.cli("enable", "all")
        self.cli("add", "!login button flickers")
        self.cli("add", "old thing")
        self.start()
        self.t += 40 * DAY
        self.git("commit", "--allow-empty", "-m", "fix login button flickers")
        ctxs = [self.start(), self.prompt("hi", after_min=30), self.prompt("done for today", after_min=30)]
        for ctx in ctxs:
            self.assertIn("never a", ctx)
            for line in ctx.splitlines():
                if "Add this line exactly:" in line:
                    self.assertNotIn("?", line.split("exactly:")[1])


if __name__ == "__main__":
    unittest.main()
