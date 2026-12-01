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

- **Sidebar**: *Needs you*, what needs Jari now (#3920): a question (asking, permission) always; a task that waits (Waiting); a reply or a finish not yet read (`seen.py`: the page opened after the turn, kept in the state folder; the next turn brings it back). A task moved later (Later, a due ahead) stays out until then unless it asks or waits. *Today*, then the projects (lists), then *Done*.
- **List**: a thick row per task, with no checkbox. The row shows:
  - a status mark: nothing, working (spinner), asking (red), finished (dot)
  - the number, the title and the due
  - a second line with Claude's last line when there is a session, else the note's first line
  - for a task that has tasks in it, a count of its tasks (3/7)
- **Task view** (click or ⏎; Esc goes back), a page of its own:
  - **Header**: the number chip (a click copies it), the title, the project and the due.
  - **Buttons**:
    - **Create plan** (the Ask menu's first row, #3980): Claude discusses first. It runs in plan mode in the project's folder and asks you questions. Once you agree, the plan goes into the note, and big work becomes tasks inside this one.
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
  (`lib/permit.py`, the turn's `--permission-prompt-tool`). A question with choices (AskUserQuestion) comes there too and
  shows its options; the answers go back in its input, as the Agent SDK's hosts answer it (#3868). Its state shows in
  the task's row and view.
- **Sessions bar**: shows the runs run in Tasks (`tasks runs --sessions`, which claude-sessions adds to the
  terminals' sessions), and a click opens the task, not a terminal.

## Sessions talking to each other

A session knows its task (`NIGHTDRIVE_TASK=N` in its environment, and the prompt says it). Tools for Claude
(`mcp.json`, `lib/handoff.py`, #3868):

- `tasks_get N`: the task whole, with its tasks and its session's last reply (#3878).
- `tasks_run N`: starts work on task N as a run inside Tasks, or goes on with its ended session. It takes the first
  message (the task's number and title go before it; without one, Do task's prompt), plan mode, effort and model
  (Opus at medium unless given, as `nightdrive ask`), a folder other than the project's (a worktree), and `terminal`:
  the same session in a terminal, without the keyboard. A session keeps its folder, model and effort
  (`runs/SID.settings.json`): Claude Code finds a conversation only from the folder it began in, so Continue and a
  message resume it there. The run's opener (the caller's session name) groups it beside the caller in the sessions bar.
- `tasks_message N TEXT`: to task N's session, a line before it saying who wrote and how to answer (the caller's task,
  else its Claude Code session's name, found up the process tree), so it isn't taken for the user's. Kept for the next
  turn while one runs, typed into its terminal when one shows it (schedule_claude's way, not while it waits for an
  answer), else a turn with it.
- Both are `act` with `asks_if first LIST`: Access asks the first time per project, then not again (Jari 29.11.).
  `nightdrive ask` and the Terminal button stay for working in a terminal.
- `tasks_add --parent N`, and `tasks_edit` for the note.

## Worktrees

#3905 (Jari 30.11.): every run edited the project's one checkout, so a commit question showed other sessions' changes
and unfinished code reached the live desktop at once. A project in a git repo (on unless switched off, per computer:
`worktrees.json`) runs task N in `~/.local/share/nightdrive/worktrees/<repo>-N` on `task/N`, made from the checkout's
branch (`lib/worktree.py`). The run commits there unasked; landing is the user's: Land on its Needs you row or page
(#4066, `tasks land --ready`; the run asks nothing), or a card for another task's branch (`tasks_land`, `act`):
rebased with merges kept, then the checkout fast-forwarded, never pushed. A conflict stops the rebase where it is, for
the run to resolve or ask; the checkout's own uncommitted changes in the way stop it before anything changes. A done
task's worktree goes once its branch has landed (on done, at the next run's start, `tasks worktrees --tidy`), not while
a turn or a terminal works in it; resumed later, it is made again at the same place, on its branch, so Claude Code
finds the conversation. Claude Code shares the repo's auto memory with its worktrees (checked 30.11.).
**Try** (#3913, `lib/trial.py`): what to try comes from the paths the branch changes, committed or not. A plugin with
an app (any of its files: the window runs the worktree's lib/ too) gives its window from the worktree, `qs -p`, on the
real data (Jari 30.11.), NIGHTDRIVE_TRY=N in its environment; anything else a terminal there with the worktree's bin/
first in PATH; the shell (config/quickshell, topbar, hypr) the worktree's own sandbox (#3914, `lib/try-sandbox`: up,
VNC, TigerVNC's viewer, as the sandbox's VNC is RSA-AES, which Remmina can't open), taken down when the worktree goes.
The window has the app's own title: each app sets it in its shell.qml, so "(#N)" there would be a line in every app.
Next: the instructions (#3915) once Jari approves.

## Project manager

A project (a list: Nightdrive, Deck, Ferry) has a project manager of its own (#3886, Jari 30.11.): a Claude session
named `NAME PM` (claude-sessions takes it for a PM's), shown on the right of the project's task list as a task's
conversation is on its page; narrow, in the list's place when asked for (`⇧M`). It is this computer's
(`pm.json` beside `folders.json`) and works in the project's folder, whose `CLAUDE.md` adds the project's own rules
(ndpm's and cspm's stay as commands beside it). A task with tasks in it is a piece of work the PM split up, not a
project of its own. The runs it opens group beside it in the sessions bar; a task's session reports to it with
`tasks_pm_message` (Do task's prompt asks so once the project has a PM). The rules, from the Dashboard's project
skill but shorter (lib/pm.py's PROMPT, added to its system prompt on every turn):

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
2. Tools for Claude (`tasks_get`, `tasks_message`, `tasks_run`, `--parent`; done in #3868, #3878), the PM's prompt,
   and the reply field typing into a running session. A project's own PM beside its tasks (above, #3886).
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
