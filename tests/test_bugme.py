"""End-to-end tests for scripts/bugme.py. Run: python3 -m unittest discover -s tests"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = str(Path(__file__).resolve().parent.parent / "scripts" / "bugme.py")
T0 = 1_800_000_000.0  # a fixed "now"
MIN = 60.0
HOUR = 3600.0


class BugmeCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = os.path.join(self.tmp.name, "home")
        self.project = os.path.join(self.tmp.name, "proj")
        os.makedirs(os.path.join(self.project, ".git"))
        self.t = T0

    def tearDown(self):
        self.tmp.cleanup()

    def env(self):
        e = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE_", "BUGME_"))}
        e.update(BUGME_HOME=self.home, BUGME_NOW=str(self.t))
        return e

    def cli(self, *args, stdin=None, ok=True):
        r = subprocess.run([sys.executable, SCRIPT, *args], input=stdin or "", capture_output=True,
                           text=True, cwd=self.project, env=self.env())
        if ok:
            self.assertEqual(r.returncode, 0, r.stderr)
        return r

    def hook(self, event, **payload):
        payload.setdefault("cwd", self.project)
        r = subprocess.run([sys.executable, SCRIPT, "hook", event], input=json.dumps(payload),
                           capture_output=True, text=True, cwd="/", env=self.env())
        self.assertEqual(r.returncode, 0, r.stderr)
        if not r.stdout.strip():
            return None
        return json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"]

    def prompt(self, text="keep going", after_min=2.0):
        self.t += after_min * MIN
        return self.hook("prompt", prompt=text)

    def work(self, minutes, step=3.0):
        """Simulate steady prompting; return the list of nudges that fired."""
        fired = []
        for _ in range(int(minutes / step)):
            ctx = self.prompt(after_min=step)
            if ctx:
                fired.append((self.t, ctx))
        return fired

    def say(self, message):
        self.hook("stop", last_assistant_message=message)


class TestCli(BugmeCase):
    def test_add_list_done(self):
        self.assertIn("#1", self.cli("add", "login", "button", "flickers").stdout)
        self.cli("add", "-", stdin="it's \"quoted\" & $HOME stays literal\n")
        out = self.cli("list").stdout
        self.assertIn("login button flickers", out)
        self.assertIn('it\'s "quoted" & $HOME stays literal', out)
        self.cli("done", "#1")
        self.assertNotIn("login button", self.cli("list").stdout)
        self.assertIn("[x] #1", self.cli("list", "--all").stdout)

    def test_projects_are_separate_and_subdirs_share_root(self):
        self.cli("add", "only in proj")
        sub = os.path.join(self.project, "src", "deep")
        os.makedirs(sub)
        r = subprocess.run([sys.executable, SCRIPT, "list"], capture_output=True, text=True, cwd=sub, env=self.env())
        self.assertIn("only in proj", r.stdout)
        other = os.path.join(self.tmp.name, "other")
        os.makedirs(other)
        r = subprocess.run([sys.executable, SCRIPT, "list"], capture_output=True, text=True, cwd=other, env=self.env())
        self.assertIn("No open bugme items", r.stdout)

    def test_nothing_written_into_repo(self):
        self.cli("add", "x")
        self.assertEqual(sorted(os.listdir(self.project)), [".git"])

    def test_notes_and_errors(self):
        self.cli("add", "slow query on dashboard")
        self.cli("note", "1", "-", stdin="root cause: missing index on events.user_id")
        self.assertIn("missing index", self.cli("show", "1").stdout)
        self.assertNotEqual(self.cli("done", "9", ok=False).returncode, 0)

    def test_more_less_bounds(self):
        for _ in range(10):
            self.cli("less")
        self.assertIn("240 min", self.cli("status").stdout.replace("4 h", "240 min"))
        for _ in range(20):
            self.cli("more")
        self.assertIn("15 min", self.cli("status").stdout)


class TestReminders(BugmeCase):
    def test_no_items_no_nudges(self):
        self.assertEqual(self.work(300), [])

    def test_interval_nudge_during_steady_work(self):
        self.cli("add", "fix the flaky upload test")
        self.prompt(after_min=0)
        fired = self.work(180)
        # ~45 active minutes per nudge -> about 4 nudges in 3 hours, not one per prompt
        self.assertTrue(3 <= len(fired) <= 5, len(fired))
        self.assertIn("bugme #1", fired[0][1])

    def test_return_from_break_is_a_good_moment(self):
        self.cli("add", "update README screenshots")
        self.prompt(after_min=0)
        self.work(20)  # some active time, below the interval
        ctx = self.prompt("ok I'm back, where were we", after_min=50)  # lunch break
        self.assertIsNotNone(ctx)
        self.assertIn("back after a break", ctx)

    def test_relevance_ranking(self):
        self.cli("add", "database migration for orders table is slow")
        self.cli("add", "settings page button misaligned on mobile UI")
        self.cli("add", "rename env vars in deploy script")
        self.prompt(after_min=0)
        self.work(44)
        ctx = self.prompt("let's tweak the settings page layout css", after_min=3)
        self.assertIsNotNone(ctx)
        first = [l for l in ctx.splitlines() if l.startswith("- ")][0]
        self.assertIn("#2", first)
        self.assertIn("matches what the user is asking about", first)

    def test_nothing_goes_silent(self):
        self.cli("add", "unrelated: renew the TLS cert")
        self.say("noted as bugme #1")
        self.prompt(after_min=0)
        # Work for days on unrelated things; the assistant never mentions #1.
        must = []
        for day in range(3):
            for _, ctx in self.work(240, step=5):
                if "MUST MENTION bugme #1" in ctx:
                    must.append(self.t)
            self.t += 20 * HOUR  # overnight
        self.assertTrue(must, "item #1 was never forced into a reminder")

    def test_mentions_reset_starvation(self):
        self.cli("add", "a")
        self.t += 25 * HOUR
        self.say("Also, bugme #1 is still open.")
        ctx = self.prompt(after_min=1)
        self.assertTrue(ctx is None or "- MUST MENTION" not in ctx)

    def test_snooze_silences_then_eases_back(self):
        self.cli("add", "the thing")
        self.prompt(after_min=0)
        self.cli("snooze", "3h")
        fired = self.work(170)
        self.assertEqual(fired, [], "nudged during snooze")
        self.t += 15 * MIN  # snooze over
        fired = self.work(300)
        gaps = [(b[0] - a[0]) / MIN for a, b in zip(fired, fired[1:])]
        self.assertTrue(len(gaps) >= 3, fired)
        # first interval after snooze is longer than the steady-state one
        self.assertGreater(gaps[0], gaps[-1])
        self.assertIn("about every 45 min", self.cli("status").stdout)

    def test_snooze_parsing(self):
        for d in ("90m", "1h30m", "2 hours", "until 23:59", "3"):
            self.cli("snooze", d)
        self.assertNotEqual(self.cli("snooze", "whenever", ok=False).returncode, 0)

    def test_session_start_context_and_return_nudge(self):
        self.assertIsNone(self.hook("session-start", source="startup"))
        self.cli("add", "check error handling in api client")
        ctx = self.hook("session-start", source="startup")
        self.assertIn("bugme #1", ctx)
        self.assertIn("<bugme>", ctx)
        self.t += 3 * HOUR
        ctx = self.hook("session-start", source="startup")
        self.assertIn("<bugme-nudge>", ctx)

    def test_nudge_is_a_statement_in_chat_only(self):
        self.cli("add", "x")
        self.t += 30 * HOUR
        ctx = self.prompt("refactor the parser")
        self.assertIn("must be a statement, never a question", ctx)
        self.assertIn("never use notifications, toasts", ctx)
        self.assertIn("very last thing in your reply", ctx)

    def test_bugme_command_prompt_is_not_nudged(self):
        self.cli("add", "x")
        self.t += 30 * HOUR
        self.assertIsNone(self.prompt("/bugme list"))

    def test_dismiss_backs_off(self):
        self.cli("feedback", "dismissed")
        self.assertIn("50 min", self.cli("status").stdout)

    def test_hook_survives_garbage_input(self):
        r = subprocess.run([sys.executable, SCRIPT, "hook", "prompt"], input="not json",
                           capture_output=True, text=True, cwd=self.project, env=self.env())
        self.assertEqual(r.returncode, 0)


LAUNCHER = str(Path(SCRIPT).with_name("bugme"))


class TestLauncher(BugmeCase):
    """scripts/bugme must find a working Python even when python3 is a broken stub (Windows)."""

    def fake_path(self, with_python):
        d = os.path.join(self.tmp.name, "bin")
        os.makedirs(d)
        stub = os.path.join(d, "python3")
        with open(stub, "w") as f:  # like the Microsoft Store alias: prints a hint, fails
            f.write("#!/bin/sh\necho 'Python was not found; run without arguments to install' >&2\nexit 49\n")
        os.chmod(stub, 0o755)
        os.symlink(shutil.which("dirname"), os.path.join(d, "dirname"))
        if with_python:
            os.symlink(sys.executable, os.path.join(d, "python"))
        return d

    def run_launcher(self, args, path, stdin=""):
        env = self.env()
        env["PATH"] = path
        return subprocess.run(["/bin/sh", LAUNCHER, *args], input=stdin, capture_output=True,
                              text=True, cwd=self.project, env=env)

    def test_falls_back_past_broken_python3(self):
        path = self.fake_path(with_python=True)
        r = self.run_launcher(["add", "-"], path, stdin="via fallback python\n")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Added bugme #1", r.stdout)
        # hook input still reaches the script through the launcher
        self.t += 30 * HOUR
        r = self.run_launcher(["hook", "prompt"], path, stdin=json.dumps({"prompt": "hi", "cwd": self.project}))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("bugme-nudge", r.stdout)

    def test_no_python_hooks_stay_quiet(self):
        path = self.fake_path(with_python=False)
        r = self.run_launcher(["hook", "prompt"], path, stdin="{}")
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "", ""))
        r = self.run_launcher(["list"], path)
        self.assertEqual(r.returncode, 1)
        self.assertIn("no working Python 3", r.stderr)

    def test_context_points_at_launcher(self):
        self.cli("add", "x")
        ctx = self.hook("session-start", source="startup")
        self.assertIn('sh "' + Path(LAUNCHER).as_posix() + '"', ctx)


class TestProjectKeys(unittest.TestCase):
    def setUp(self):
        sys.path.insert(0, str(Path(SCRIPT).parent))
        import bugme
        self.bugme = bugme

    def test_windows_paths_ignore_case_and_slashes(self):
        slug = self.bugme.project_slug
        a = slug(Path("C:\\Code\\App"), windows=True)
        self.assertEqual(a, slug(Path("c:\\code\\app"), windows=True))
        self.assertEqual(a, slug(Path("C:/Code/App"), windows=True))
        self.assertNotEqual(a, slug(Path("C:\\Code\\Other"), windows=True))

    def test_posix_paths_unchanged_and_case_sensitive(self):
        import hashlib
        slug = self.bugme.project_slug
        p = Path("/home/me/App")
        self.assertEqual(slug(p, windows=False), "App-" + hashlib.sha1(b"/home/me/App").hexdigest()[:10])
        self.assertNotEqual(slug(p, windows=False), slug(Path("/home/me/app"), windows=False))


if __name__ == "__main__":
    unittest.main()
