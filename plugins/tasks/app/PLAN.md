# Tasks: tasks that Claude works on

The plan of the Tasks window (built beside the old one, which it replaced in #3872). It reads and writes
the files the old one did (`~/.local/share/nightdrive/tasks`, lib/), so nothing moved when it took over.
Later, the Nightdrive and Cold Start '74 projects move here from the Dashboard, so it has to carry their kind of work:
tasks that Claude plans and does, in sessions you can see.

Not a copy of the Dashboard. Leave out what plain things already cover: a project is a task with tasks in it, a
task's steps are tasks in it or checkboxes in its note, and the log is the git history plus the task's conversation.

## The task

| | |
| --- | --- |
| **Number** | `#N`, shown on the task, and a click copies it. It is how you and Claude refer to a task, in commits too. `X-NIGHTDRIVE-NUMBER`; the next is the highest known + 1. A task imported from the Dashboard keeps its number, so `Dashboard #3743` in old commits finds the same task. |
| **Title, note** | The note is Markdown: Claude's plans are long. Checkboxes in it (`- [ ]`) tick in the view. |
| **Tasks in it** | `RELATED-TO;RELTYPE=PARENT` (the standard: other apps read it). One level is enough to begin with. |
| **List** | A project. Its folder is where Claude works. It is set per computer (`~/.config/nightdrive/tasks/folders.json`), since paths differ between computers. |
| **Waiting** | `X-NIGHTDRIVE-WAITING`: why the task waits for you, set by a session (in a terminal too) and cleared when it goes on or the task is done. It puts the task in Needs you (#3878). |
| **Session** | `X-NIGHTDRIVE-SESSION`: the Claude Code session that works on it. Tasks gives the id (`claude --session-id`), so it is known before the session starts. |
| Due, done | As before. A due is optional. |

## The window

Kit-based, but a look of its own: the desktop's font (Inter suits it), light weight, lots of room, few lines.

- **Sidebar**: *Needs you* (asking, or finished and not yet read), *Today*, then the projects (lists), then *Done*.
- **List**: a thick row per task, with no checkbox. The row shows:
  - a status mark: nothing, working (spinner), asking (red), finished (dot)
  - the number, the title and the due
  - a second line with Claude's last line when there is a session, else the note's first line
  - for a task that has tasks in it, a count of its tasks (3/7)
- **Task view** (click or ⏎; Esc goes back), a page of its own:
  - **Header**: the number chip (a click copies it), the title, the project and the due.
  - **Buttons**:
    - **Create plan**: Claude discusses first. It runs in plan mode in the project's folder and asks you questions. Once you agree, the plan goes into the note, and big work becomes tasks inside this one.
    - **Do task**: starts the work. With a session it becomes **Continue** (it goes on with the session), **Stop** while a turn runs, or **Go to session** while a terminal shows the session.
    - **Terminal**: the session in a terminal of its own, for what the window doesn't do (not while a turn runs here).
    - **Done**.
  - **Left**: the note (Markdown) and the tasks inside it.
  - **Right**: the conversation (your prompts, Claude's replies, its tool calls as one dim line each), with a field
    below it: what you write goes into the session (the next turn; written while one runs, it waits for that one).
- **Runs** (Jari 29.11.: no terminal, everything in Tasks): a session runs inside Tasks, turn by turn as Ask Claude
  does (`lib/runs.py`, `lib/turn.py`): each turn is `claude -p --output-format stream-json`, the first with
  `--session-id`, the rest with `--resume`, in a transient systemd user unit, so it goes on when the window closes.
  Auto permission mode, as the terminal sessions; what it would still ask becomes Allow and Deny on the task's page
  (`lib/permit.py`, the turn's `--permission-prompt-tool`). Its state shows in the task's row and view.
- **Sessions bar**: shows the runs run in Tasks (`tasks runs --sessions`, which claude-sessions adds to the
  terminals' sessions), and a click opens the task, not a terminal.

## Sessions talking to each other

A session knows its task (`NIGHTDRIVE_TASK=N` in its environment, and the prompt says it). Tools for Claude
(`mcp.json`):

- `tasks_get N`: the task whole, with its tasks and its session's last reply.
- `tasks_message N TEXT`: to the session of task N, as a message from the session of the caller's task. It is typed
  in if the session is running (not while it waits for an answer), and the session is resumed with it if closed:
  `schedule_claude.deliver`, which `nightdrive schedule --to` uses.
- `tasks_run N [--plan]`: opens a session for task N (in the background: the project manager's space puts it as a tab
  beside it).
- `tasks_add --parent N`, and `tasks_edit` for the note. Both exist already except `--parent`.

## Project manager

A task with tasks in it is a project. Its session is the project manager, named `#N title PM`, so it gets the PM
space, and the sessions it opens become tabs beside it. The rules, from the Dashboard's project skill but shorter
(they go in the PM's prompt):

1. **Plan first.** Create plan on the project: Claude asks you one question at a time. The plan goes in the note, and
   each piece becomes a task inside it, with what "done" looks like (an outcome you can see, not "tests pass").
2. **The PM steers, the tasks do.** Even a fix is a new task.
3. **Order.** Tasks that touch the same files run one after another. The rest can run side by side.
4. **Reports.** A task's session, once done, marks it done and reports to its project's session (`tasks_message`)
   with its commits. The PM checks the report against "done" and starts the next.
5. **Decisions** you make in the PM's conversation go into the project's note, so the next session finds them.

## What the Dashboard did that this leaves out, for now

Phases (order is the PM's), items (tasks in a task, or checkboxes; a release's lines are checkboxes in its note, added
with `--note-append`), the log (Jari 29.11., #3878: none; the why and the decisions go in the task's note and the
commit message, and the PM reads Tasks' done tasks and the git log), a stage other than waiting (a session that works
shows itself), dues on every task (the Dashboard wanted one),
attachments, people and sharing (the Lab projects are yours only), runs on another computer, `startAt` (use
`nightdrive schedule`), push to the phone (Companion and the sessions bar cover it).

## Steps

1. **Prototype** (this branch): the data (number, parent, session, folder), a test import from the Dashboard, the
   new window (`tasks`), and Create plan and Do task opening sessions, with the conversation in the view.
2. Tools for Claude (`tasks_get`, `tasks_message`, `tasks_run`, `--parent`), the PM's prompt, and the reply field
   typing into a running session.
3. Hub: numbers kept unique across computers (a number taken on two computers before they synced: the newer task
   gets the next free one, and its note says it was renumbered). Also a short copy of the conversation for other computers and Companion.
4. Moving over: Nightdrive and Cold Start '74 from the Dashboard, then the new window becomes Tasks.

## The test import

`tasks import-dashboard FILE --list NAME` reads the JSON the Dashboard's `todo_list` gives. It keeps:

- the numbers
- titles and descriptions
- items, as checkboxes in the note
- parents
- deadlines as dues
- done

It goes into a list of its own, so it can be deleted whole. Nothing in the Dashboard changes.
