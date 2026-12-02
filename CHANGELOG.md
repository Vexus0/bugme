# Changelog

## 0.1.0 (unreleased)

- First release: `/bugme` to add, list, finish and snooze per-project items.
- Reminders on idle returns and session starts, about every 45 active minutes otherwise.
- Relevance ranking against the current prompt; no open item goes unmentioned for more than 24 hours.
- Per-user adaptive interval (`more`, `less`, dismissals, stale items), snooze with ease-back-in.
- Windows: a launcher finds a working Python (`python3`, then `py -3`, then `python`, or `BUGME_PYTHON`),
  skips the Microsoft Store stub, and keeps hooks silent if none is found.
- Windows: project paths are matched case-insensitively, so one project never gets two lists.
- Reminders are always a statement at the end of the reply, never a question, and only appear in chat.
- Claude saves findings onto items and offers to mark them done.
