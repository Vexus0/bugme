#!/usr/bin/env python3
"""bugme: a per-project bug and note list that keeps bugging you until it's done.

One file, standard library only. It is both:
  * the CLI Claude runs for /bugme (add, list, done, snooze, ...), and
  * the hook handler Claude Code runs on SessionStart, UserPromptSubmit and Stop.

Storage (never inside the repo):
  $BUGME_HOME (default ~/.claude/bugme)/
    profile.json            per-user reminder preferences and snooze
    projects/<slug>.json    one list per project, keyed by the project root
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

VERSION = "0.1.0"

# ---------------------------------------------------------------------------
# Tunables. Users change interval with `more`/`less`; the rest are defaults
# that can be overridden in profile.json.
# ---------------------------------------------------------------------------
DEFAULTS = {
    "interval_min": 45.0,       # active minutes between nudges
    "min_interval_min": 15.0,
    "max_interval_min": 240.0,
    "idle_min": 20.0,           # a gap this long counts as "you were away"
    "starve_hours": 24.0,       # no open item goes unmentioned longer than this
    "min_gap_min": 8.0,         # never nudge twice within this many minutes
    "max_candidates": 4,
}
EASE_STEPS = [2.0, 1.5, 1.25]   # interval multipliers for the nudges right after a snooze
ACTIVE_CAP_MIN = 10.0           # one prompt adds at most this much "active" time

STOPWORDS = set(
    """a an the and or but if then else when at by for with about against between into
    through during before after above below to from up down in out on off over under again
    further once here there all any both each few more most other some such no nor not only
    own same so than too very can will just don should now is are was were be been being have
    has had do does did this that these those i me my we our you your it its they them their
    what which who whom please make let lets get got need want like also still add fix bug
    note todo issue thing stuff work working code file files""".split()
)

MENTION_RE = re.compile(r"bugme\s*#(\d+)", re.IGNORECASE)


# ---------------------------------------------------------------------------
# Storage
# ---------------------------------------------------------------------------
def now() -> float:
    override = os.environ.get("BUGME_NOW")  # used by the tests
    return float(override) if override else time.time()


def home() -> Path:
    root = os.environ.get("BUGME_HOME") or os.path.join(os.path.expanduser("~"), ".claude", "bugme")
    p = Path(root)
    (p / "projects").mkdir(parents=True, exist_ok=True)
    return p


def find_project_root(start: str | None) -> Path:
    start_path = Path(start or os.getcwd()).resolve()
    for p in [start_path, *start_path.parents]:
        if (p / ".git").exists():
            return p
    return start_path


def launcher_path() -> str:
    """The sh launcher next to this file, with forward slashes so Git Bash on Windows accepts it."""
    return Path(os.path.abspath(__file__)).with_name("bugme").as_posix()


def project_key(root: Path, windows: bool | None = None) -> str:
    """The string a project's list is keyed on. Windows paths are case-insensitive, so
    C:\\Code\\App and c:\\code\\app must map to the same list; elsewhere the path is used as-is."""
    if windows is None:
        windows = os.name == "nt"
    if windows:
        import ntpath
        return ntpath.normcase(ntpath.normpath(str(root)))
    return str(root)


def project_slug(root: Path, windows: bool | None = None) -> str:
    key = project_key(root, windows)
    digest = hashlib.sha1(key.encode("utf-8")).hexdigest()[:10]
    base = key.rstrip("\\/").replace("\\", "/").rsplit("/", 1)[-1]
    name = re.sub(r"[^A-Za-z0-9_.-]+", "-", base or "root").strip("-") or "root"
    return f"{name}-{digest}"


def _read_json(path: Path, default):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def _write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".tmp-", suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")
    os.replace(tmp, path)


def load_profile() -> dict:
    prof = _read_json(home() / "profile.json", {})
    for k, v in DEFAULTS.items():
        prof.setdefault(k, v)
    prof.setdefault("snooze_until", 0)
    prof.setdefault("ease_left", 0)
    prof.setdefault("last_prompt_at", 0)
    prof.setdefault("stats", {"nudges": 0, "acted": 0, "dismissed": 0})
    return prof


def save_profile(prof: dict) -> None:
    _write_json(home() / "profile.json", prof)


class Project:
    def __init__(self, start: str | None = None):
        self.root = find_project_root(start)
        self.path = home() / "projects" / f"{project_slug(self.root)}.json"
        self.data = _read_json(self.path, None) or {
            "project_root": str(self.root),
            "next_id": 1,
            "items": [],
            "active_since_nudge_min": 0.0,
            "last_nudge_at": 0,
            "last_prompt_at": 0,
        }
        self.data.setdefault("active_since_nudge_min", 0.0)
        self.data.setdefault("last_nudge_at", 0)
        self.data.setdefault("last_prompt_at", 0)

    def save(self) -> None:
        _write_json(self.path, self.data)

    @property
    def items(self) -> list:
        return self.data["items"]

    def open_items(self) -> list:
        return [i for i in self.items if i["status"] == "open"]

    def get(self, item_id: int) -> dict:
        for i in self.items:
            if i["id"] == item_id:
                return i
        raise SystemExit(f"bugme: no item #{item_id} in this project")

    def add(self, text: str, kind: str = "bug") -> dict:
        t = now()
        item = {
            "id": self.data["next_id"],
            "kind": kind,
            "text": text.strip(),
            "status": "open",
            "created": t,
            "updated": t,
            "done_at": None,
            "notes": [],
            "last_mentioned": t,  # adding it counts as the first mention
            "mention_count": 0,
        }
        self.data["next_id"] += 1
        self.items.append(item)
        return item


# ---------------------------------------------------------------------------
# Formatting helpers
# ---------------------------------------------------------------------------
def ago(ts: float) -> str:
    if not ts:
        return "never"
    s = max(0, now() - ts)
    if s < 90:
        return "just now"
    m = s / 60
    if m < 90:
        return f"{int(m)}m ago"
    h = m / 60
    if h < 36:
        return f"{int(h)}h ago"
    return f"{int(h / 24)}d ago"


def fmt_dur(minutes: float) -> str:
    if minutes < 90:
        return f"{int(round(minutes))} min"
    return f"{minutes / 60:.1f} h".replace(".0 h", " h")


def fmt_item(i: dict, verbose: bool = False) -> str:
    mark = "x" if i["status"] == "done" else " "
    kind = "" if i["kind"] == "bug" else f"[{i['kind']}] "
    line = f"[{mark}] #{i['id']} {kind}{i['text']}  (added {ago(i['created'])}"
    if i["status"] == "done":
        line += f", done {ago(i['done_at'])})"
    else:
        line += f", last mentioned {ago(i['last_mentioned'])})"
    if verbose or i["notes"]:
        for n in i["notes"][-5 if not verbose else None:]:
            line += f"\n      - {n['text']}  ({ago(n['at'])})"
    return line


def parse_duration(s: str) -> float:
    """'3h', '90m', '1h30m', '2 hours', 'until 14:30' -> seconds."""
    s = s.strip().lower()
    m = re.match(r"^(?:until\s+)?(\d{1,2}):(\d{2})\s*(am|pm)?$", s)
    if m:
        hh, mm, ap = int(m.group(1)), int(m.group(2)), m.group(3)
        if ap == "pm" and hh < 12:
            hh += 12
        if ap == "am" and hh == 12:
            hh = 0
        cur = datetime.fromtimestamp(now())
        target = cur.replace(hour=hh, minute=mm, second=0, microsecond=0)
        delta = (target - cur).total_seconds()
        if delta <= 0:
            delta += 86400
        return delta
    total = 0.0
    units = {"d": 86400, "day": 86400, "days": 86400, "h": 3600, "hr": 3600, "hrs": 3600,
             "hour": 3600, "hours": 3600, "m": 60, "min": 60, "mins": 60, "minute": 60,
             "minutes": 60}
    found = False
    for num, unit in re.findall(r"(\d+(?:\.\d+)?)\s*([a-z]+)", s):
        if unit not in units:
            raise SystemExit(f"bugme: can't read duration '{s}' (try 3h, 90m, 1h30m or 'until 14:30')")
        total += float(num) * units[unit]
        found = True
    if not found:
        if re.fullmatch(r"\d+(\.\d+)?", s):
            return float(s) * 3600  # bare number = hours
        raise SystemExit(f"bugme: can't read duration '{s}' (try 3h, 90m, 1h30m or 'until 14:30')")
    return total


def keywords(text: str) -> set:
    words = re.findall(r"[a-z0-9][a-z0-9_\-]{2,}", text.lower())
    out = set()
    for w in words:
        if w in STOPWORDS:
            continue
        out.add(w)
        for part in re.split(r"[_\-]", w):  # login-button -> login, button
            if len(part) > 2 and part not in STOPWORDS:
                out.add(part)
        if w.endswith("s") and len(w) > 4:
            out.add(w[:-1])
    return out


def item_keywords(i: dict) -> set:
    return keywords(i["text"] + " " + " ".join(n["text"] for n in i["notes"]))


# ---------------------------------------------------------------------------
# Reminder engine
# ---------------------------------------------------------------------------
def effective_interval(prof: dict) -> float:
    mult = 1.0
    if prof["ease_left"] > 0:
        idx = len(EASE_STEPS) - prof["ease_left"]
        mult = EASE_STEPS[max(0, min(idx, len(EASE_STEPS) - 1))]
    return prof["interval_min"] * mult


def clamp_interval(prof: dict) -> None:
    prof["interval_min"] = max(prof["min_interval_min"], min(prof["max_interval_min"], prof["interval_min"]))


def check_snooze(prof: dict) -> bool:
    """Return True while snoozed. When a snooze has just run out, start easing back in."""
    if prof["snooze_until"] and now() < prof["snooze_until"]:
        return True
    if prof["snooze_until"]:
        prof["snooze_until"] = 0
        prof["ease_left"] = len(EASE_STEPS)
        prof["eased_from_snooze_at"] = now()
    return False


def plan_nudge(proj: Project, prof: dict, prompt: str, gap_min: float, session_start: bool = False):
    """Decide whether to nudge now. Returns (reason, forced_items, candidates) or None."""
    open_items = proj.open_items()
    if not open_items:
        return None
    t = now()
    since_nudge_min = (t - proj.data["last_nudge_at"]) / 60 if proj.data["last_nudge_at"] else 1e9
    if since_nudge_min < prof["min_gap_min"]:
        return None

    starve_s = prof["starve_hours"] * 3600
    starving = sorted(
        [i for i in open_items if t - (i["last_mentioned"] or i["created"]) >= starve_s],
        key=lambda i: i["last_mentioned"] or i["created"],
    )

    interval = effective_interval(prof)
    active = proj.data["active_since_nudge_min"]
    returning = session_start or gap_min >= prof["idle_min"]

    reason = None
    if starving:
        reason = "starving"
    elif active >= interval:
        reason = "interval"
    elif returning and active >= interval * 0.3:
        reason = "returning"
    elif returning and since_nudge_min >= interval * 2:
        # Long time since any nudge (e.g. first prompt of the day): treat the break as the moment.
        reason = "returning"
    if not reason:
        return None

    # Rank the rest by relevance to the prompt, then by how long they have been quiet.
    pk = keywords(prompt)
    scored = []
    for i in open_items:
        if i in starving[:1]:
            continue
        overlap = len(pk & item_keywords(i))
        quiet_h = (t - (i["last_mentioned"] or i["created"])) / 3600
        scored.append((overlap, quiet_h, i))
    scored.sort(key=lambda x: (-x[0], -x[1]))
    forced = starving[:1]
    candidates = [s[2] for s in scored[: prof["max_candidates"] - len(forced)]]
    relevant_ids = {s[2]["id"] for s in scored if s[0] > 0}
    return reason, forced, candidates, relevant_ids


def nudge_context(reason, forced, candidates, relevant_ids, script: str, prof: dict) -> str:
    lines = ["<bugme-nudge>"]
    why = {
        "starving": "an item has gone too long without being mentioned",
        "interval": "it has been a while since the user was last reminded",
        "returning": "the user is back after a break, which is a natural moment for a reminder",
    }[reason]
    lines.append(f"A bugme reminder is due ({why}). Open items from the user's bugme list for this project:")
    for i in forced:
        lines.append(f"- MUST MENTION bugme #{i['id']}: {i['text']} (last mentioned {ago(i['last_mentioned'])})")
    for i in candidates:
        rel = "  <- matches what the user is asking about" if i["id"] in relevant_ids else ""
        lines.append(f"- bugme #{i['id']}: {i['text']} (last mentioned {ago(i['last_mentioned'])}){rel}")
    lines.append("")
    lines.append(
        "How to handle this: first do what the user asked, completely. Then, as the very last thing in "
        "your reply, add ONE short statement about ONE item on its own line after the main answer. "
        "Prefer an item related to the user's current work and say why now is a good time for it. Skip "
        "unrelated items unless marked MUST MENTION; a MUST MENTION item always gets a light one-line "
        "statement even if unrelated. The reminder must be a statement, never a question: do not ask "
        "the user anything about it (no 'want me to take it now?', no 'should I...?', no question mark). "
        "Your main answer may already end with a question, and a second one is confusing. State it and "
        "stop. Always write the reference as 'bugme #N' so it is tracked. Do not list the whole backlog. "
        "If the user is in the middle of something urgent (an outage, a failing deploy), keep it to a "
        "few words. Reminders only ever appear as text in your reply: never use notifications, toasts "
        "or other tools to deliver them."
    )
    lines.append(
        f"If the user brushes the reminder off, run `sh \"{script}\" feedback dismissed`; "
        f"if they say to stop for a while, run `sh \"{script}\" snooze <duration>`."
    )
    lines.append("</bugme-nudge>")
    return "\n".join(lines)


def session_context(proj: Project, script: str) -> str:
    open_items = proj.open_items()
    lines = ["<bugme>"]
    lines.append(
        "The bugme plugin is active. The user keeps a per-project list of bugs and notes they intend to get "
        f"to, stored outside the repo. CLI: `sh \"{script}\" <command>` (run `help` for commands)."
    )
    if open_items:
        lines.append(f"Open items for this project ({len(open_items)}):")
        for i in open_items[:15]:
            lines.append(f"- bugme #{i['id']}: {i['text']}")
        if len(open_items) > 15:
            lines.append(f"- ... and {len(open_items) - 15} more (run `list`)")
    else:
        lines.append("There are no open bugme items for this project.")
    lines.append(
        "While working: when you fix or finish something that matches an item, say so as a statement "
        "(e.g. 'This should resolve bugme #3; say the word and I'll mark it done.'), never as a question, "
        "and run `done N` once the user confirms or tells you to. When you learn something useful about an item (root cause, "
        "file location, a workaround), save it with `note N <text>` so it survives the session. Refer to "
        "items as 'bugme #N'. Reminders arrive as <bugme-nudge> context; do not bring items up on your own "
        "otherwise unless they are directly relevant to the task at hand."
    )
    lines.append("</bugme>")
    return "\n".join(lines)


def hook_output(event: str, context: str | None) -> None:
    if not context:
        return
    print(json.dumps({"hookSpecificOutput": {"hookEventName": event, "additionalContext": context}}))


def record_activity(proj: Project, prof: dict) -> float:
    """Update active-time counters for a prompt. Returns the gap since the last prompt in minutes."""
    t = now()
    last = max(prof.get("last_prompt_at") or 0, proj.data.get("last_prompt_at") or 0)
    gap_min = (t - last) / 60 if last else 1e9
    if last:
        proj.data["active_since_nudge_min"] += min(gap_min, ACTIVE_CAP_MIN) if gap_min < prof["idle_min"] else 0
    prof["last_prompt_at"] = t
    proj.data["last_prompt_at"] = t
    return gap_min


def mark_nudged(proj: Project, prof: dict) -> None:
    proj.data["last_nudge_at"] = now()
    proj.data["active_since_nudge_min"] = 0.0
    prof["stats"]["nudges"] += 1
    if prof["ease_left"] > 0:
        prof["ease_left"] -= 1


def run_hook(event: str) -> None:
    raw = sys.stdin.read()
    try:
        payload = json.loads(raw) if raw.strip() else {}
    except json.JSONDecodeError:
        payload = {}
    cwd = os.environ.get("CLAUDE_PROJECT_DIR") or payload.get("cwd")
    proj = Project(cwd)
    prof = load_profile()
    script = launcher_path()

    if event == "session-start":
        ctx = session_context(proj, script) if proj.open_items() else None
        source = payload.get("source", "startup")
        if source in ("startup", "resume", "clear") and not check_snooze(prof):
            gap = record_activity(proj, prof)
            plan = plan_nudge(proj, prof, "", gap, session_start=True)
            if plan:
                ctx = (ctx or "") + "\n" + nudge_context(*plan, script=script, prof=prof).replace(
                    "first do what the user asked. Then, at the end of your reply,",
                    "in your first reply of this session, after handling the user's request,",
                )
                mark_nudged(proj, prof)
        save_profile(prof)
        if proj.data["items"]:
            proj.save()
        hook_output("SessionStart", ctx)
        return

    if event == "prompt":
        prompt = payload.get("prompt", "") or ""
        snoozed = check_snooze(prof)
        gap = record_activity(proj, prof)
        maybe_tighten(proj, prof)
        ctx = None
        if not snoozed and not prompt.lstrip().startswith("/bugme"):
            plan = plan_nudge(proj, prof, prompt, gap)
            if plan:
                ctx = nudge_context(*plan, script=script, prof=prof)
                mark_nudged(proj, prof)
        save_profile(prof)
        if proj.data["items"]:
            proj.save()
        hook_output("UserPromptSubmit", ctx)
        return

    if event == "stop":
        msg = payload.get("last_assistant_message") or ""
        if isinstance(msg, dict):
            msg = json.dumps(msg)
        ids = {int(x) for x in MENTION_RE.findall(str(msg))}
        if ids and proj.data["items"]:
            t = now()
            for i in proj.items:
                if i["id"] in ids:
                    i["last_mentioned"] = t
                    i["mention_count"] += 1
            proj.save()
        return

    raise SystemExit(f"bugme: unknown hook event {event}")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
HELP = """bugme - per-project bug and note list with reminders

  add <text>            add a bug (use 'add -' to read the text from stdin)
  note-add <text>       add a general note instead of a bug
  list [--all]          show open items (--all includes done ones)
  show <id>             show one item with all its notes
  done <id> [...]       mark items done
  reopen <id>           reopen a done item
  note <id> <text>      append a note to an item (use '-' to read stdin)
  edit <id> <text>      replace an item's text
  rm <id>               delete an item
  snooze <duration>     no reminders for a while: 3h, 90m, 1h30m, 'until 14:30'
  unsnooze              end a snooze now
  more | less           remind more or less often
  feedback dismissed|acted   tell bugme how the last reminder landed
  status                show reminder settings and project info
  hook <session-start|prompt|stop>   (used by Claude Code hooks)
"""


def read_text(args: list) -> str:
    if args == ["-"] or not args:
        text = sys.stdin.read() if not sys.stdin.isatty() else ""
    else:
        text = " ".join(args)
    text = text.strip()
    if not text:
        raise SystemExit("bugme: nothing to add")
    return text


def ids_from(args: list) -> list:
    out = []
    for a in args:
        for part in re.split(r"[,\s]+", a.strip().lstrip("#")):
            if part:
                if not part.lstrip("#").isdigit():
                    raise SystemExit(f"bugme: '{part}' is not an item number")
                out.append(int(part.lstrip("#")))
    if not out:
        raise SystemExit("bugme: give an item number, e.g. done 3")
    return out


def cmd_status(proj: Project, prof: dict) -> None:
    t = now()
    print(f"bugme {VERSION}")
    print(f"project:   {proj.root}")
    print(f"data file: {proj.path}")
    o = proj.open_items()
    print(f"items:     {len(o)} open, {len(proj.items) - len(o)} done")
    if prof["snooze_until"] and t < prof["snooze_until"]:
        until = datetime.fromtimestamp(prof["snooze_until"]).strftime("%H:%M")
        print(f"snoozed:   until {until} ({fmt_dur((prof['snooze_until'] - t) / 60)} left)")
    print(f"reminders: about every {fmt_dur(prof['interval_min'])} of active work"
          + (f" (easing back in: next interval {fmt_dur(effective_interval(prof))})" if prof["ease_left"] else ""))
    print(f"           and after breaks of {fmt_dur(prof['idle_min'])}+; no item stays quiet over {fmt_dur(prof['starve_hours'] * 60)}")
    s = prof["stats"]
    print(f"history:   {s['nudges']} reminders, {s['acted']} acted on, {s['dismissed']} dismissed")


def adapt_on_done(proj: Project, prof: dict, item: dict) -> None:
    # Finished within a few hours of being reminded about it: reminders are working.
    if item["mention_count"] > 0 and now() - item["last_mentioned"] < 4 * 3600:
        prof["stats"]["acted"] += 1


def maybe_tighten(proj: Project, prof: dict) -> None:
    """If items keep getting reminded about without progress, remind a bit more often."""
    stale = [i for i in proj.open_items() if i["mention_count"] >= 5 and now() - i["created"] > 3 * 86400]
    if len(stale) >= 2 and prof.get("last_tighten_at", 0) < now() - 86400:
        prof["interval_min"] *= 0.9
        prof["last_tighten_at"] = now()
        clamp_interval(prof)


def main(argv: list) -> None:
    if not argv or argv[0] in ("-h", "--help", "help"):
        print(HELP)
        return
    cmd, args = argv[0], argv[1:]

    if cmd == "hook":
        if not args:
            raise SystemExit("bugme: hook needs an event")
        run_hook(args[0])
        return
    if cmd in ("--version", "version"):
        print(VERSION)
        return

    proj = Project(os.environ.get("BUGME_PROJECT_DIR") or os.environ.get("CLAUDE_PROJECT_DIR"))
    prof = load_profile()

    if cmd in ("add", "note-add"):
        item = proj.add(read_text(args), kind="note" if cmd == "note-add" else "bug")
        proj.save()
        print(f"Added bugme #{item['id']}: {item['text']}  ({len(proj.open_items())} open)")
    elif cmd in ("list", "ls"):
        show_all = "--all" in args
        items = proj.items if show_all else proj.open_items()
        if not items:
            print("No open bugme items for this project." if not show_all else "No bugme items for this project.")
        else:
            print(f"bugme list for {proj.root.name} ({len(proj.open_items())} open)")
            for i in items:
                print(fmt_item(i))
    elif cmd == "show":
        print(fmt_item(proj.get(ids_from(args)[0]), verbose=True))
    elif cmd in ("done", "close", "complete"):
        for n in ids_from(args):
            i = proj.get(n)
            i["status"], i["done_at"], i["updated"] = "done", now(), now()
            adapt_on_done(proj, prof, i)
            print(f"Done: bugme #{n} {i['text']}")
        proj.save()
        save_profile(prof)
        print(f"{len(proj.open_items())} open left.")
    elif cmd == "reopen":
        i = proj.get(ids_from(args[:1])[0])
        i["status"], i["done_at"], i["updated"], i["last_mentioned"] = "open", None, now(), now()
        proj.save()
        print(f"Reopened bugme #{i['id']}: {i['text']}")
    elif cmd == "note":
        if not args:
            raise SystemExit("bugme: usage: note <id> <text>")
        i = proj.get(ids_from(args[:1])[0])
        i["notes"].append({"at": now(), "text": read_text(args[1:])})
        i["updated"] = now()
        proj.save()
        print(f"Noted on bugme #{i['id']}.")
    elif cmd == "edit":
        i = proj.get(ids_from(args[:1])[0])
        i["text"], i["updated"] = read_text(args[1:]), now()
        proj.save()
        print(f"Updated bugme #{i['id']}: {i['text']}")
    elif cmd in ("rm", "delete", "remove"):
        ids = set(ids_from(args))
        for n in ids:
            proj.get(n)
        proj.data["items"] = [i for i in proj.items if i["id"] not in ids]
        proj.save()
        print(f"Deleted {', '.join('#' + str(n) for n in sorted(ids))}.")
    elif cmd == "snooze":
        secs = parse_duration(" ".join(args) or "2h")
        prof["snooze_until"] = now() + secs
        prof["ease_left"] = 0
        save_profile(prof)
        until = datetime.fromtimestamp(prof["snooze_until"]).strftime("%H:%M")
        print(f"Snoozed: no bugme reminders until {until} ({fmt_dur(secs / 60)}). They'll ease back in after that.")
    elif cmd == "unsnooze":
        prof["snooze_until"] = 0
        prof["ease_left"] = len(EASE_STEPS)
        save_profile(prof)
        print("Snooze ended. Reminders will ease back in.")
    elif cmd in ("more", "less"):
        prof["interval_min"] *= (1 / 1.5) if cmd == "more" else 1.5
        clamp_interval(prof)
        save_profile(prof)
        print(f"OK, reminders about every {fmt_dur(prof['interval_min'])} of active work.")
    elif cmd == "feedback":
        kind = (args or [""])[0]
        if kind == "dismissed":
            prof["stats"]["dismissed"] += 1
            prof["interval_min"] *= 1.1
        elif kind == "acted":
            prof["stats"]["acted"] += 1
        else:
            raise SystemExit("bugme: feedback dismissed|acted")
        clamp_interval(prof)
        save_profile(prof)
        print(f"Thanks. Reminders about every {fmt_dur(prof['interval_min'])} of active work.")
    elif cmd == "status":
        cmd_status(proj, prof)
    else:
        raise SystemExit(f"bugme: unknown command '{cmd}'. Run 'help'.")


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except BrokenPipeError:
        pass
    except SystemExit as e:
        if isinstance(e.code, str):
            print(e.code, file=sys.stderr)
            sys.exit(1)
        raise
    except Exception as e:  # never break the user's session because of a reminder tool
        if len(sys.argv) > 1 and sys.argv[1] == "hook":
            print(f"bugme hook error: {e}", file=sys.stderr)
            sys.exit(0)
        raise
