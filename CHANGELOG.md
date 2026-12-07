# Changelog

## 1.0.2 (2026-12-07)

- CI: tests run on Python 3.10 and 3.13 (Ubuntu and macOS); 3.9 is no longer on GitHub's runners.
- macOS: git worktrees under a symlinked folder (like /var -> /private/var) now share the main checkout's list.

## 1.0.1 (2026-12-04)

- Shorter `/bugme` description in the slash menu.

## 1.0.0 (not released separately)

First public release, shipped as 1.0.1.

- First release: `/bugme` to add, list, finish and snooze per-project items.
- Reminders on idle returns and session starts, about every 45 active minutes otherwise.
- Relevance ranking against the current prompt; no open item goes unmentioned for more than 24 hours.
- Per-user adaptive interval (`more`, `less`, dismissals, stale items), snooze with ease-back-in.
- Windows: a launcher finds a working Python (`python3`, then `py -3`, then `python`, or `BUGME_PYTHON`),
  skips the Microsoft Store stub, and keeps hooks silent if none is found.
- Windows: project paths are matched case-insensitively, so one project never gets two lists.
- Reminders are always a statement at the end of the reply, never a question, and only appear in chat.
- Customizable reminder prefix (`/bugme prefix 🔔`, `plain`, `none`, `auto`); falls back to `[bugme]`
  on the legacy Windows console. Prefixes are limited to 16 characters on one line.
- Hardening: unreadable list files are moved aside instead of overwritten; hand-edited files are
  repaired on load; a lock keeps parallel sessions from losing items; clock jumps can't stall or
  flood reminders; text is capped at 4000 characters and cleaned of control characters; `list`
  shows 50 items unless `--full`; UTF-8 output on any console; friendly errors instead of tracebacks.
- Non-git folders reuse a parent folder's existing list; git worktrees share the main checkout's list.
- Priority tags: `/bugme !text`, `/bugme ! text`, `/bugme ! 4`. Urgent items are listed first, come up
  about twice as often and skip the relevance filter.
- Extras, each toggled with `enable`/`disable`: session-start count (on by default), weekly recap,
  30-day stale check, wrap-up line, fixed-it detection from git commits.
- Auto-pause (off by default) plus manual `pause`/`resume`: reminders stop when you step away from
  project work and come back with the open count.
- Claude saves findings onto items and offers to mark them done.
