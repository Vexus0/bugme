---
name: bugme
description: Add, list, finish, prioritize or snooze items on this project's bugme list (quick bug reports and notes the user wants to be reminded about), and turn bugme's extras on or off. Use when the user types /bugme, asks to note a bug or idea "for later", asks what is on their list, says an item is fixed or urgent, asks not to be bugged/reminded for a while, or steps away from project work while auto-pause is on.
argument-hint: "[text] | !<urgent text> | list | done <n> | snooze <3h> | pause | resume | features | status"
allowed-tools: Bash(sh "${CLAUDE_PLUGIN_ROOT}/scripts/bugme":*) Bash(sh ${CLAUDE_PLUGIN_ROOT}/scripts/bugme:*)
---

# bugme

bugme keeps a per-project list of bugs and notes on the user's machine (outside the repo) and
reminds the user about them until they are done. All reads and writes go through one CLI:

```
sh "${CLAUDE_PLUGIN_ROOT}/scripts/bugme" <command> [args]
```

Run it from the project directory. Never edit the data files by hand.

## Handling `/bugme $ARGUMENTS`

Decide what the user wants from the arguments, then run exactly one command:

| The user typed | Run |
| --- | --- |
| nothing | `list` |
| `list`, `ls`, `all` | `list` (`list --all` for "all") |
| `done 3`, `fixed #3`, `close 3 4` | `done 3` / `done 3 4` |
| `reopen 3` | `reopen 3` |
| `show 3` | `show 3` |
| `rm 3`, `delete 3` | `rm 3` (confirm first if the item has notes) |
| `snooze 3h`, `quiet until 2pm`, `pause 90m` | `snooze 3h` / `snooze until 14:00` / `snooze 90m` |
| `pause` (no duration), "pause bugme" | `pause` |
| `resume`, `unpause`, `unsnooze` | `resume` (then show the line it prints) |
| `!fix big bug`, `! fix big bug`, `!!fix it` | `add` with the text verbatim, `!` included (it marks the item urgent) |
| `! 4`, `urgent 4` | `urgent 4` |
| `normal 4`, `not urgent 4` | `normal 4` |
| `features`, `extras` | `features` |
| `enable recap`, `turn on wrap-up`, `disable count` | `enable recap` / `enable wrapup` / `disable count` |
| `more`, `less` | `more` / `less` |
| `status`, `settings` | `status` |
| `prefix 🔔`, `prefix plain`, `prefix none`, `prefix auto` | `prefix '<value>'`, value in single quotes |
| `note: ...` (a general note, not a bug) | `note-add` with the text |
| anything else | `add` with the text, verbatim |

Pass free text through stdin with a quoted heredoc so quotes and `$` survive untouched:

```
sh "${CLAUDE_PLUGIN_ROOT}/scripts/bugme" add - <<'BUGME'
the login button flickers on Safari
BUGME
```

After adding, reply in one line with the item number, e.g. "Added bugme #4. I'll bring it up when
you're near the login code." (a statement, no follow-up question) Don't start working on the item unless the user asks; adding a bugme
means "later".

After `list`, show the output as-is (it is already compact). If there are several items, you may
add one line suggesting which one fits what the user is doing right now.

## Outside `/bugme`

- "Don't bug me for a few hours", "no reminders till after lunch", "stop nagging me": run
  `snooze` with the duration they gave (default `2h` if none) and confirm in one line. When the
  snooze ends, reminders come back gently on their own.
- "Remind me more/less often": run `more` or `less`.
- "Turn on the weekly recap", "stop the session count": run `enable <name>` / `disable <name>`. The
  names are `count`, `recap`, `stale`, `wrapup`, `fixed` and `autopause`.
- "That one is urgent", "make #4 high priority": run `urgent 4`.
- When you finish work that resolves an item, say so as a statement, e.g. "This should resolve
  bugme #N; say the word and I'll mark it done." Run `done N` once they confirm (or straight away
  if they already told you to).
- When you learn something about an item while working (root cause, file and line, a workaround,
  a decision), save it with `note N -` and a heredoc, so it is there next session.
- Always refer to items as `bugme #N`. That exact form is how bugme tracks which items have been
  mentioned, so nothing goes quiet for too long.

## Reminders

Reminders arrive as `<bugme-nudge>` context on the user's prompts. Follow its instructions: answer
the user first, then end with one short statement about one item, preferring one related to the
current work. An item marked MUST MENTION or URGENT gets a light one-liner even if it is unrelated.
The same block can also ask for a session count, a weekly recap, a stale-item line, a wrap-up line
or a "possibly fixed by commit abc123" line; add exactly the lines it asks for, at the end.

When bugme is paused you get a `<bugme-paused>` note instead: don't mention items. Once the user is
back on project work, run `resume` and end the reply with the line it prints.

Anything bugme adds to a reply is a statement, never a question. Don't ask "want me to take it
now?" or "should I...?": the main answer may already end with a question, and a second one is
confusing. Reminders only ever appear as text in the reply, never as notifications or toasts. If
the user brushes a reminder off ("not now", "I know"), run `feedback dismissed` and drop it.
