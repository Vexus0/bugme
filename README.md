<p align="center">
  <img src=".claude-plugin/icon.png" alt="bugme icon" width="128">
</p>

<h1 align="center">bugme</h1>

<p align="center">
  <strong>The to-do list that nags you.</strong><br>
  A per-project bug and note list for Claude Code that keeps bugging you until things actually get done.
</p>

<!-- Badge row: add more badges inside this paragraph (e.g. stars:
     https://img.shields.io/github/stars/Vexus0/bugme?style=flat ) once the repo is public. -->
<p align="center">
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-blue?style=flat"></a>
  <a href="CHANGELOG.md"><img alt="Version 1.0.2" src="https://img.shields.io/badge/version-1.0.2-orange?style=flat"></a>
  <a href="https://code.claude.com/docs/en/plugins"><img alt="Claude Code plugin" src="https://img.shields.io/badge/Claude%20Code-plugin-D97757?style=flat"></a>
</p>

<p align="center">
  <a href="#install">Install</a> &nbsp;&middot;&nbsp;
  <a href="#use">Use</a> &nbsp;&middot;&nbsp;
  <a href="#extras">Extras</a> &nbsp;&middot;&nbsp;
  <a href="#privacy-what-bugme-runs-reads-and-stores">Privacy</a> &nbsp;&middot;&nbsp;
  <a href="CHANGELOG.md">Changelog</a>
</p>

You know the feeling: you spot a bug, think "yeah, I'll get to that", and three weeks later it's
still there because you forgot it existed. Most to-do tools wait for you to check them. bugme
doesn't wait. Type `/bugme` and a short note, and Claude brings it back up on its own at sensible
moments, like when you return from a break or start touching related code, and keeps doing it
until you mark the item done. No item is ever allowed to go quiet.

```
> /bugme settings page button is misaligned on mobile
Added bugme #4. I'll bring it up when you're near the settings UI.

... 40 minutes later, while you're editing settings.css ...

Done, the new spacing tokens are applied. Want me to apply them to the profile page too?

🐛 Since you're in the settings styles, bugme #4 (button misaligned on mobile) is a quick fix right now.
```

## Install

In Claude Code:

```
/plugin marketplace add Vexus0/bugme
/plugin install bugme@bugme
```

Or in one step: `/plugin install bugme --marketplace Vexus0/bugme`. To get new versions, run
`/plugin update bugme@bugme`, or turn on auto-update for the `bugme` marketplace in `/plugin`.

Requires Python 3.8 or newer. bugme tries `python3`, then `py -3`, then `python`, so the usual
Windows installs work too (set `BUGME_PYTHON` to pick one yourself). On Windows the hooks run in
Git Bash, which comes with Git for Windows. No packages, no services.

## Use

| Command | What it does |
| --- | --- |
| `/bugme <text>` | Add a bug or note to this project's list |
| `/bugme !<text>` | Add an **urgent** item (`! <text>` works too) |
| `/bugme ! 4` | Mark #4 urgent (`/bugme normal 4` undoes it) |
| `/bugme` | Show the open items |
| `/bugme done 3` | Mark #3 done (`done 3 4` for several) |
| `/bugme show 3` | Show #3 with everything noted on it |
| `/bugme snooze 3h` | No reminders for 3 hours (also `90m`, `until 14:30`) |
| `/bugme pause` / `/bugme resume` | Pause reminders for this project until you resume |
| `/bugme more` / `/bugme less` | Get reminded more or less often |
| `/bugme features` | See which extras are on |
| `/bugme enable recap` / `/bugme disable count` | Turn an extra on or off (see below) |
| `/bugme prefix 🔔` | Change what reminders start with (`plain` for `[bugme]`, `none`, or `auto`) |
| `/bugme status` | See your reminder settings and where the data lives |

You don't have to use the commands. Plain language works too: "don't bug me until after lunch",
"that fixes the Safari thing, mark it done", "what's on my bugme list?".

## How the bugging works

bugme is built to be frequent enough that you actually work through the list, without becoming
noise you learn to ignore.

- **It waits for good moments.** Coming back after a break (20+ minutes idle) or starting a new
  session counts as a natural pause. Otherwise it reminds you about once every 45 minutes of
  *active* work, and never twice within a few minutes.
- **It picks what's relevant.** Claude gets a short list of candidates and mentions the one that
  fits what you're doing. If you're in the UI code, it brings up the UI bug, not the database one.
  It mentions one item at a time and never dumps the whole list on you.
- **Nothing goes silent.** Every item tracks when it was last mentioned. If an item hasn't come up
  in 24 hours, it gets a light one-line mention even if it's unrelated, so you can't forget it
  exists.
- **It learns your pace.** `more` and `less` adjust the rhythm directly. Brushing reminders off
  ("not now", "I know") slowly backs it off. If items sit untouched for days while reminders keep
  coming, it slowly tightens up again. Reminder preferences are per user and shared across your
  projects.
- **Snooze means snooze.** "Don't bug me for a few hours" means total silence until then.
  Afterwards it eases back in: the next few reminders come further apart, then return to normal.
- **It never asks.** A reminder is always one statement at the very end of Claude's reply, after
  the real answer. It never ends in "want me to do it now?", because your reply may already have a
  question in it. Reminders only appear in the chat, never as desktop notifications.
- **Urgent means urgent.** Items added with `!` are listed first, come up about twice as often,
  and get mentioned even when they're unrelated to what you're doing.
- **It builds on your notes.** While working, Claude saves what it learns about an item (root
  cause, the file and line involved, a workaround) onto the item, and tells you when a fix
  should resolve an item, so you can check it off.

## Extras

Each extra can be turned on or off by itself with `/bugme enable <name>` and
`/bugme disable <name>` (or `all`). `/bugme features` shows what's on. Like reminders, every extra
is a single statement at the end of Claude's reply, never a question, and all of them stay quiet
while you're snoozed or paused.

| Name | Default | What it does |
| --- | --- | --- |
| `count` | **on** | At the start of a session: "🐛 5 open, 1 urgent, 2 untouched for a week." |
| `recap` | off | Once a week: "🐛 This week: closed 4, added 2, 6 still open." |
| `stale` | off | When an item has been open 30 days: "🐛 bugme #7 has been open a month. Fix it or drop it." At most one a day, and each item at most once a week. |
| `wrapup` | off | When you say you're done for the day (or after about three hours of active work), one line naming the open item that looks quickest to finish next time. |
| `fixed` | off | When a new git commit mentions an item (by `bugme #N` or by its words), Claude says it may be resolved and that `/bugme done N` will check it off. It never closes items on its own. |
| `autopause` | off | See below. |

**Priority tags** (`!`) aren't an extra. They're always available.

### Auto-pause

With `autopause` on, saying something like "done coding for now, tell me about a movie" pauses
bugme for this project. Claude adds a one-line "🐛 Paused bugme." and then leaves your list alone,
with no timer. When you get back to project work, Claude resumes it and greets you with the
count ("🐛 Resumed bugme. 5 open."). A new session also starts unpaused. You can always pause and
resume by hand with `/bugme pause` and `/bugme resume`, whether or not auto-pause is on.

## Reminder prefix

Reminder lines start with 🐛 by default. Change it with `/bugme prefix <emoji or text>` (up to 16
characters, one line), `/bugme prefix plain` for `[bugme]`, or `/bugme prefix none`. On the legacy
Windows console, where emoji show up as boxes, the default switches to `[bugme]` automatically.
`/bugme prefix auto` goes back to the default.

## Where it works

bugme is built for **Claude Code** (terminal, IDE extensions and the desktop app's Code tab),
where its hooks time the reminders. Cowork loads plugin hooks too, so it should work there, but
it's tested in Claude Code. In
claude.ai chat only the `/bugme` skill loads and there's nowhere to keep the list, so bugme
doesn't do anything useful there.

## Privacy: what bugme runs, reads and stores

- **No network.** bugme never connects to anything. It has no server, no telemetry and no
  analytics.
- **Stores** your lists and settings as JSON files in `~/.claude/bugme/` on your machine (see
  below). Nothing is written into your repository.
- **Runs** `scripts/bugme.py` with your local Python 3, through the `scripts/bugme` launcher, on
  three Claude Code hook events: session start, each prompt you send, and the end of each reply.
- **Reads** the prompt you send (to time reminders and match items to what you're working on) and
  Claude's last reply (to see which `bugme #N` items were mentioned). Neither is stored.
- **Adds** short instructions to Claude's context when a reminder is due. That's how the reminder
  lines get into the reply.
- **With the `fixed` extra on**, runs `git log` in your project to read recent commit messages.
- Uninstalling the plugin leaves `~/.claude/bugme/` in place. Delete that folder to remove all of
  bugme's data.

## Where your data lives

Lists are stored on your machine, never in the repo, so nothing gets committed by accident:

```
~/.claude/bugme/
  profile.json                 your reminder preferences (shared across projects)
  projects/<name>-<hash>.json  one list per project
```

A project is identified by its git root (or the folder you started Claude Code in, if it isn't a
git repo), so running Claude from a subfolder still finds the same list. On Windows the path is
matched case-insensitively, so `C:\Code\App` and `c:\code\app` share one list. Moving or
renaming a project folder starts a new list; move the matching file in `projects/` to keep it.
Set `BUGME_HOME` to keep the data somewhere else. Uninstalling the plugin doesn't delete your lists.

## Tuning

`profile.json` holds the knobs, and you can edit it directly:

| Key | Default | Meaning |
| --- | --- | --- |
| `interval_min` | 45 | Active minutes between reminders (changed by `more`/`less`) |
| `idle_min` | 20 | A gap this long counts as a break |
| `starve_hours` | 24 | The longest any open item goes without a mention |
| `min_gap_min` | 8 | Never remind twice within this many minutes |
| `prefix` | `auto` | What reminder lines start with (set it with `/bugme prefix`) |
| `features` | `count` on, the rest off | Which extras are on (set them with `/bugme enable`/`disable`) |
| `min_interval_min` / `max_interval_min` | 15 / 240 | Bounds for the adaptive interval |

## How it's built

- `skills/bugme/SKILL.md` gives you the `/bugme` command and teaches Claude the plain-language forms.
- `hooks/hooks.json` runs `scripts/bugme.py` on three events:
  - **SessionStart** gives Claude the open items and adds the session count, plus a reminder,
    recap, stale-item or possibly-fixed line when one is due.
  - **UserPromptSubmit** tracks active time and breaks. When a reminder is due, it ranks the items
    by relevance to your prompt and by how long they've been quiet, then hands Claude the
    candidates. It also handles the wrap-up line and auto-pause.
  - **Stop** reads Claude's reply for `bugme #N` mentions and records them, which is how bugme
    knows nothing has gone quiet.
- `scripts/bugme` is a small launcher that finds a working Python 3.
- `scripts/bugme.py` is a single dependency-free Python file that does all of the above and is
  also the CLI.

Run the tests with `python3 -m unittest discover -s tests`.

## License

MIT License, Copyright (c) 2026 Vexus0. See [LICENSE](LICENSE).
