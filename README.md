# bugme

**A per-project bug and note list for Claude Code that keeps bugging you until things get done.**

You know the feeling: you spot a bug, think "yeah, I'll get to that", and three weeks later it's
still there because you forgot it existed. bugme fixes the forgetting. Type `/bugme` and a short
note, and Claude will bring it back up at sensible moments, such as when you return from a break
or when you're working on related code, until you mark it done.

```
> /bugme settings page button is misaligned on mobile
Added bugme #4. I'll bring it up when you're near the settings UI.

... 40 minutes later, while you're editing settings.css ...

Done, the new spacing tokens are applied. By the way, since you're in the settings styles:
bugme #4 (button misaligned on mobile) would be a quick fix right now.
```

## Install

In Claude Code:

```
/plugin marketplace add Vexus0/bugme
/plugin install bugme@bugme
```

Requires Python 3.8 or newer. bugme tries `python3`, then `py -3`, then `python`, so the usual
Windows installs work too (set `BUGME_PYTHON` to pick one yourself). On Windows the hooks run in
Git Bash, which comes with Git for Windows. No packages, no services.

## Use

| Command | What it does |
| --- | --- |
| `/bugme <text>` | Add a bug or note to this project's list |
| `/bugme` | Show the open items |
| `/bugme done 3` | Mark #3 done (`done 3 4` for several) |
| `/bugme show 3` | Show #3 with everything noted on it |
| `/bugme snooze 3h` | No reminders for 3 hours (also `90m`, `until 14:30`) |
| `/bugme more` / `/bugme less` | Get reminded more or less often |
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
- **It builds on your notes.** While working, Claude saves what it learns about an item (root
  cause, the file and line involved, a workaround) onto the item, and tells you when a fix
  should resolve an item, so you can check it off.

## Reminder prefix

Reminder lines start with 🐛 by default. Change it with `/bugme prefix <emoji or text>` (up to 16
characters, one line), `/bugme prefix plain` for `[bugme]`, or `/bugme prefix none`. On the legacy
Windows console, where emoji show up as boxes, the default switches to `[bugme]` automatically.
`/bugme prefix auto` goes back to the default.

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
renaming a project folder starts a new list; move the matching file in `projects/` to keep it. Set `BUGME_HOME` to keep
the data somewhere else. Uninstalling the plugin doesn't delete your lists.

## Tuning

`profile.json` holds the knobs, and you can edit it directly:

| Key | Default | Meaning |
| --- | --- | --- |
| `interval_min` | 45 | Active minutes between reminders (changed by `more`/`less`) |
| `idle_min` | 20 | A gap this long counts as a break |
| `starve_hours` | 24 | The longest any open item goes without a mention |
| `min_gap_min` | 8 | Never remind twice within this many minutes |
| `prefix` | `auto` | What reminder lines start with (set it with `/bugme prefix`) |
| `min_interval_min` / `max_interval_min` | 15 / 240 | Bounds for the adaptive interval |

## How it's built

- `skills/bugme/SKILL.md` gives you the `/bugme` command and teaches Claude the plain-language forms.
- `hooks/hooks.json` runs `scripts/bugme.py` on three events:
  - **SessionStart** gives Claude the open items, and may add a reminder when you've been away.
  - **UserPromptSubmit** tracks active time and breaks. When a reminder is due, it ranks the items
    by relevance to your prompt and by how long they've been quiet, then hands Claude the
    candidates.
  - **Stop** reads Claude's reply for `bugme #N` mentions and records them, which is how bugme
    knows nothing has gone quiet.
- `scripts/bugme` is a small launcher that finds a working Python 3.
- `scripts/bugme.py` is a single dependency-free Python file that does all of the above and is
  also the CLI.

Run the tests with `python3 -m unittest discover -s tests`.

## License

MIT
