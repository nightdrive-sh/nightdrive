# Tasks

Your tasks, on your own computer, and Claude doing them. Press **Do task** and Claude works on the task in a session of
its own while you get on with something else; what needs you, a question or a finished run to check, comes to one
place, *Needs you*. Each project can have a Project Manager that plans the work and keeps the runs going, and a
project's runs can work on another computer altogether.

![Tasks: Today's tasks, with the projects in the sidebar](tasks.jpg)

## Claude does the task

**Do task** hands a task to Claude. It works on it in a session of its own, turn by turn in the task's window, with no
terminal to watch, and goes on when you close the window. In a git project each run gets a worktree and a branch of its
own, so several run side by side and nothing half done reaches your checkout. Done, the task comes to Needs you, *Ready
to review*: **Try** opens the change beside your own, on your real data, and **Land** takes it in. Until then it is
only a branch. What Claude would ask about waits on the page with Allow and Deny, and **Create plan** has it look and
ask first, then write the plan into the task's note for you to accept.

![A task's page with Claude's conversation beside its note: Claude asked one question, did the work and says it is ready to review, with Try and Land above](tasks-page.jpg)

### Do task and Ask

- **Do task** starts the work, one run per task: a second start while it runs (Do task, a notification's, `tasks start`, Claude's `tasks_run`) shows that run instead of starting another.
- **Ask** (`a`) has the rest. Its first row, **Create plan** (`⇧P`), has Claude look and ask first (plan mode) and write the plan into the note. You approve it with Accept plan (a plan split into tasks) or Do task, which goes on without asking about each change.
- The other rows ask Claude a ready question about the task: *Still relevant?*, *Next step?*, *Already done?*, *Split it*, *What blocks it?*, *Related tasks*. A question only reads (the code, the git log, the other tasks), in the task's session or, without one, a new one in the project's folder (no worktree).
- The answer comes in the thread, and a change it proposes (done, split, a note) waits there with Allow and Deny. Do task later begins the work in its worktree, told the answer.
- **Edit…** at the menu's foot adds, edits, removes and orders its rows, each with a title, a prompt, an icon and a mode: a question, a plan (as Create plan) or work (as Do task), whose prompt follows Tasks' own, the task's number, title and note. Reset brings the defaults back.
- They are kept in `~/.config/nightdrive/tasks/ask.json`. `tasks start --question KEY ID` starts a plan or work row; Claude's `tasks_ask` asks the questions.

### The window

- Claude works inside the window, turn by turn, without a terminal, in the folder you give the project: asked the first time, in Files' Open window when Files is installed, else typed (`tasks folder LIST PATH`). It goes on when the window closes.
- Closing only hides the window: Tasks stays running (~300 MB, its polling resting), so a bottom bar chip opens its page at once. `tasks quit` ends it.
- A change to its files (a task landed in dev) reloads the window where it was: the same view, task and unsent text, the field you were typing in, a task's own windows, still hidden if it was.
- After a crash or a kill, the messages you hadn't sent, those that didn't go and a task being typed (⌘⌥Space's too) are back as well.
- The bottom bar lists the runs; a click opens the task, and while Tasks is in front its open task's run (or project's manager) shows as the active one. Its **+** lists today's tasks: a click starts one as Do task does.
- Two kinds of idle run stay out of the bottom bar: one whose task's due is ahead (a later day, or a time later today, even while it waits for you), until then or until you write to it; and one whose task has a run going on inside it, until that one stops (the running one says *in #N*). Companion's tiles do the same.

### Account, connectors and MCP servers

- With more than one Claude account, the project's ⋯ menu (or a right click on it in the sidebar) › **Claude in this project** › **Claude account** picks the one its new sessions run on (`tasks folder LIST --account NAME`; synced by the Hub, by name).
- Do task and Create plan can pick another for a task (`tasks start --account NAME ID`). A session stays on the account it began on.
- Runs and the project manager start without the account's claude.ai connectors (Gmail, Drive, Slack…), whose tools and instructions cost tokens on nearly every turn. Nightdrive's own tools and the project's `.mcp.json` stay. A project that needs them: `tasks folder LIST --connectors on`, for its sessions' next turns.
- **Claude in this project** › **MCP servers** in the ⋯ menu picks which servers its runs, Ask and project manager get at all (`tasks mcp LIST --on|--off NAME…`, `--reset`; the PM's `tasks_project_mcp_set`): the account's, the folder's and its `.mcp.json`'s (one Claude Code hasn't approved starts off), and the connectors.
- Once a project picks, its sessions run with only those (`--strict-mcp-config`) and Tasks' own; without `nightdrive` they have no `tasks_*` tools and use the `tasks` command instead. This computer's choice, not synced.
- Sessions start without skills and slash commands too (nor Workflow, ScheduleWakeup, ReportFindings), until a message names one (`/code-review`) or a workflow: a task's run keeps them from then on, a project manager for that turn.

### Allow and Deny

- What its auto mode would still ask waits on the page with Allow and Deny (a question with choices, with its options), and the task shows in Needs you until you answer.
- *Allow for this session* (**a**) lets the same kind through for the rest of the session without asking, and anything else still asks. The card says which kind: this command's program and subcommand, this file's folder, this site; a command with `&&` or one that runs others, such as `bash` or `python3`, only as written.
- The card goes once Claude stops waiting (after an hour, or the turn stopped).
- Claude's own memory and plan files (`~/.claude*/projects/*/memory/`, `~/.claude*/plans/`) are written without asking.

### The conversation

- While a turn runs, *Working* turns as the conversation's last line, a project manager's too (a terminal's session: under its card).
- The field under the conversation writes to the session. Written while a turn runs, it goes to Claude at once, as in a terminal: Claude reads it at its next step and answers in the same turn (it shows where it was read).
- While a question waits, the field answers it (several questions: Claude reads it as your answer to them all).
- What you send shows at once, faint until the session has taken it: *Sent* until Claude reads it in, *Queued* when it can only wait for the next turn (a turn just ending or stopped; a run on another computer takes it at once too). One that didn't go stays red with Retry.
- ↑ in the empty field brings your last queued message back into it (↑ again, the one before): ⏎ puts the changed words in its place in the queue, emptied it goes, Esc leaves it as it was. Esc, or ← in the empty field, takes the keys back to the page.
- Writing to a done task opens it again and gives the session your message as its next turn. What waited when a turn was stopped goes with your next message, or with Continue.
- While a terminal shows the session, what you write is typed there and Do task refuses.
- A command Claude leaves running in the background (a local server) doesn't hold the turn: the session takes your next line at once, and its state says what runs (*Waiting for a command*, or *1 command in the background* beside *Review* and the like). Stop (the project manager's ■, `tasks stop`) ends it, as your Done does; a turn on another account ends it too, and an Ask waits until it ends.

What shows in it:

- A reply whose last line is exactly `✅ Valmis: #N` (how a finished turn ends) shows that line as a card: *Ready to review · #N* (the task's status after Claude's done; Done stays yours), or *Plan ready · #N* for a plan. In another thread (the PM's) the card has the task's title, and a click opens it.
- A task's number (`#42`) is a link: a click opens the task, a right click copies `#42`, and the pointer resting on it shows the task's title (in the note, ⌘ and a click opens it). In a conversation, here and in Companion, it is a small pill, and that of a task you have marked done is dimmer, with a check in place of the `#`; copied, it is `#42` as ever.
- A right click on a link: Open Link or Copy URL (an email link: New Message or Copy Email Address).
- Pictures a question or a reply names by its path (a screenshot in `/tmp`, say) show as thumbnails under it. A click shows one big over the screen (← → through the others, Esc closes).

### Attachments and pasted files

- **Attachments** stay with a task. Drop files from Files on its note's side, paste them with ⌘V on its page (a screenshot, or several pictures or files copied in Files; in the note too, where text still pastes as text), add pictures to a new task in [Companion](../../docs/companion.md), or Claude adds them with `tasks_attach` (its before and after screenshots, a report).
- They are copied beside the task's file (`<list>/<task>.files/`), so a cleaned `/tmp` doesn't take them. Pictures show as thumbnails under the note, other files by name (a click opens them); the × under the pointer moves one to the trash.
- They follow the task to another list and to the trash, and the Hub syncs them. At most 50 MB a file (`tasks attach ID FILE…`, `tasks attachments ID`, `tasks detach ID NAME…`).
- **A picture or file in a message**: ⌘V with a screenshot or a copied picture on the clipboard (or files copied in Files) in a task's Claude pane, the project manager's or New task puts it under the field. So does a file dropped anywhere on a task's Claude pane (only that pane lights up) or on the project manager's field (not a folder). × takes it back, and more than one goes too.
- Claude gets its path and reads it. Your line in the thread shows a picture as a thumbnail, another file by name (a click opens it).
- A task's file becomes its attachment (dropped on the note's side it is only attached); a project manager's is kept in `~/.local/state/nightdrive/tasks/pasted/` (`tasks paste`, `tasks unpaste`).

### Worktrees and Land

- In a project whose folder is a git repo, each task's run gets a worktree of its own, so runs don't share one tree and nothing reaches your checkout half done: `~/.local/share/nightdrive/worktrees/<repo>-N` on branch `task/N`, made from the branch your checkout has out (`dev` in Nightdrive).
- Claude commits there without asking. Landing it is yours, and the run doesn't ask: it ends, and the task waits in Needs you (its state named for the button, *Land in main?*) with **Try** and **Land** on its row and page for as long as it takes.
- Land is named for the branch ("Land in main"); the ⋯ menu's **Claude in this project** › **Land button's word…** gives the project one of its own (`tasks folder LIST --land-word TEXT`). It lands the branch and leaves the task in Review for your Done (`tasks land --ready ID`).
- A run that also changed another repo has a worktree there too (`<that repo>-N`). Each repo whose branch waits gets its own Land, named with the repo ("Land in main · nightdrive-companion"), and a landed one's goes (`tasks land --repo NAME ID`; Ctrl L lands the first).
- Claude lands only when you ask it to (`tasks_land`, no card for a run's own task; another task's branch asks on Nightdrive's card).
- **Land without asking** under a project's ⋯ menu › **Claude in this project**, switched on, lets its runs land by themselves once their tests pass, saying so in the thread (`tasks folder LIST --land auto|ask`).
- On a conflict its session is told to resolve it and land: Claude resolves it, or asks.
- Switching off **A worktree for each task** in the same menu has runs work in the folder itself (`tasks folder LIST --worktree off`); sessions begun before keep their folder.

How landing works:

- The branch is rebased onto the one it was made from and that checkout fast-forwarded to it, never pushed. A branch that would come out different rebased (a fix made in a merge commit) lands as one merge commit instead.
- It is refused while the checkout is switched to another branch (until switched back), while the worktree's HEAD isn't its `task/N`, or while an ignored file in the checkout sits where the branch adds one.
- The rebase gives the commits new hashes: a task's note that names one (a release line added before it landed) gets its new hash.
- Landing shows no notification. `tasks unland ID`, or Claude's undo of the change, reverts it there (a commit per landing, on the card), and the task waits to land again: its next Land brings the work back with what came since.
- Either reloads Hyprland when it changed its config in the desktop's own checkout (a `.lua` in `config/hypr/` or a plugin), and has the signal bus read its catalogue again when that changed (`config/signals/*.json`, a plugin's `signals.json`).
- Once the task is done and its branch landed, the worktree goes once nothing works in it any more (a turn, Try's window or terminal, a shell there). `tasks worktrees` lists them; `--tidy` removes those and says why it kept the rest.
- A worktree has only what git tracks (submodules checked out): an ignored file the run makes there (a build, a local setting) goes with it unsaid.

### Try

**Try** on the task's page tries the change before it lands, on your real data:

- An app it changes opens a second window from the worktree beside yours (the open one comes forward the next time).
- Other changes open a terminal in the worktree, whose `nightdrive` and plugin commands are the branch's.
- A change to the shell itself (top bar, launcher, Hyprland) opens the worktree's own [sandbox](../../docs/sandbox.md), watched and clicked in TigerVNC (`sudo dnf install tigervnc`; Remmina can't open it), signed in and with no question about its key. Its desktop fills the viewer's window at your screen's scale, with the menu or launcher level the change is in open. It goes down as the branch lands or the task's next turn ends.
- `tasks try ID [app:NAME|terminal|sandbox]`, `--list`; `sandbox:menu:NAME`, `sandbox:level:NAME`, `sandbox:launcher`, `sandbox:desktop` pick what opens.
- A branch that changes only documentation (`*.md`, `docs/`) has no Try, only Land.

## A Project Manager for each project

Beside a project's list sits its Project Manager, a Claude session of its own. Tell it what you are after: it plans the
work with you one question at a time, splits it into tasks, starts their runs, keeps them in order and tells you where
things stand. Each run reports back to it when it is done, so you talk to one session while the work goes on in many.

![The Website project's tasks with its Project Manager beside them: it planned the launch, started #120's run and says it is ready to review](tasks-pm.jpg)

### Starting it

- Each project can have a **Project Manager**: a Claude session beside the project's tasks (on the right, as wide as a task page's Claude pane; in a narrow window, in the list's place). A window that narrows while you write to it stays on it, and otherwise on the list.
- Its button at the head's right end (the robot, lit while it shows) or `⇧M` shows or hides it; `⌘J` too, opening it with the keys in its field.
- **Start** in its empty pane (`⇧S`) starts it with a short review of where the project stands (what runs, what waits for you, what is due, where the last session left off) and what it would do next; it starts nothing until you answer. Or write to it there: the first line starts it, in the project's folder.
- It starts on the project's Claude account, or one picked by its heading before the first line (`tasks pm --account NAME say|start`), and stays on it. It is this computer's, as the folder is.

### How it works

- It plans the work with you, one question at a time, splits it into tasks, starts their sessions and follows them.
- A task's session reports back to it once done (`tasks_pm_message`), and with Inbox installed leaves you a message there too (what was done, screenshots, commits, buttons).
- What you do to the project's tasks meanwhile (Done, Undone, Land, Accept plan, and a task back in Needs you as the one it waited for is done) starts no turn of its own. It waits, and the PM's next turn, whatever starts it, begins with it as one line ("Since your last turn: #4352 done; #4368 landed in dev"), which the conversation doesn't show.
- The rules of Tasks itself (what belongs in Needs you, how tasks are started, reports) come with Nightdrive to every project's PM on each turn, on another computer too. A project's own go in the `CLAUDE.md` of its folder.
- Its conversation is compacted as it nears 200k tokens (Claude Code's auto-compact): it goes on with a summary of what was said, which costs far less on every turn than the whole conversation. The decisions it needs again belong in the tasks' notes.

### New, ended and earlier sessions

- **⋯ › New session** ends its session and empties the pane, to move it to another account (when one's limit is reached): pick the account there, and your next line starts a new one, told where the project stands (what runs, what waits for you, what is due) and where the last one's transcript is.
- **⋯ › End session** closes it: its tile leaves the bottom bar and the pane shows Start again (a running turn is stopped, once you say so; `tasks pm [--stop] end LIST`).
- **⋯ › Earlier sessions** takes an ended one up again (`tasks pm new|earlier|back`).

### Sessions that start sessions

- Claude's sessions hand work on the same way. `tasks_run` starts one on a task: a first message, plan mode, effort, model, another folder such as a worktree, a Claude account (Opus at medium unless given, kept for the turns after); `terminal` opens it in a terminal instead. It shows beside the session that started it in the bottom bar.
- `tasks_message` writes to a task's session, a line before it saying who wrote. Access asks the first time per project.
- In a thread (and Companion's) such a message is a card of its own, *Message from session* and its task's #N, which a click opens, not your bubble. It is one line, who sent it and the task's title, without its text: a click (or Enter, Tab taking you there) opens it whole, a click on its head folds it again.
- A run's first message, Do task's or Create plan's, is such a card too: the task's #N, title and its note's first lines, the instructions every run gets only when opened.

## Runs on another computer

A project's folder can be on another computer: a bigger machine at home, a build server, a Mac for iOS builds. Its runs
and its Project Manager then work there, over ssh (a [Tailscale](../tailscale/README.md) name will do), and go on when
your laptop sleeps or the connection drops. Here, the thread, Allow and Deny, Stop and your messages work as for a
folder on this computer, and what Claude sends to your Needs you, Inbox and Mail's drafts lands on this one.

![A task's run working on mac-mini, another computer, with its thread and Stop on this one](tasks-remote.jpg)

### Setting one up

- ⋯ menu › **Claude in this project** › **Folder** › **On another computer…**, or `tasks folder LIST HOST:PATH` (HOST as ssh knows it: a `Host` in `~/.ssh/config`, or `user@host`).
- The host needs Claude Code (signed in; found in `~/.local/bin` or on its PATH), `python3` (3.9 is enough), and an ssh key that logs in without a question. Tasks brings what runs there itself.
- Should its Allow and Deny not start there, the session goes on without them (what it would ask is refused) and Claude's first line says why.
- Lingering keeps a run going after your last login there ends (`sudo loginctl enable-linger USER` on the host; `tasks folder` warns when it's off).
- **Terminal** tells you the `ssh` command that opens the session there.

### How runs work there

- Its runs work there in a systemd user unit of their own, and go on when the connection drops or this computer sleeps. Tasks mirrors them over one ssh connection, catching up once it is back.
- Tasks makes no worktree there and shows no Try or Land: the host's own `CLAUDE.md` decides how Claude works, and its sessions get the host's Claude account and MCP servers, not this computer's.
- Stop with the host out of reach ends the run here only (the thread says so): a turn still going there ends on its own, and the next Do task or message finds it.
- A start whose connection broke shows the turn once the host answers.

### Files you send there

- Pictures and files you paste or drop into a message go along: copied to the host first (`~/.cache/nightdrive/pasted/`, 100 MB at most each, kept a month), the message naming the copy. One that can't go says so in the message.
- Only files you gave go: in a message, an answer, or a task's title or note. One named by Claude or the host (a message it gives back, `tasks_message`, a note, a question's choice) isn't copied, unless its task or Project Manager was given it.

### Nightdrive's tools there

- Nightdrive's tools for the task come along, made here, as that session, so its Needs you, Inbox messages, cards and your Access are as for a run here: `tasks_done`, `tasks_edit` (waiting, a note, a step), `tasks_get`, `tasks_list`, `tasks_add`, `tasks_run`, `tasks_message`, `tasks_pm_message`, `inbox_post`, `inbox_update`, `mail_draft` (a draft in Mail, nothing sent), `remind_add` and the project's actions that run there (`tasks_actions`, `tasks_action_set`, `tasks_action_run`).
- So its Project Manager starts its tasks' runs too, working where a Do task would: its `dir` is a folder on that host, and it can't ask for a terminal.
- Files it attaches (to Inbox or a draft) are copied over from the host (20 MB a call).
- A button that opens a path or runs a command can't come from there, and a step's command runs on the host: its Run and copy give `ssh -t HOST '…'`.
- Starting or writing to a session (`tasks_run`, `tasks_message`, `tasks_pm_message`) asks once per project for each computer: your Allow for a session here doesn't count there, and the card says which computer asks.
- A call made while the link is down waits and is made once it is back.

### Actions there

Its **actions** run there too: a command over ssh in the folder there (`--dir` is a folder on that host), with its log
and how it went here, and Claude's as any run. A lost connection ends a command's run as *cut off* within half a
minute; what it had begun may go on there.

### Opening its site

Ask a session there to open its site in your browser and it opens here (`open_address`), after one Allow per site on a
card that says which computer asks:
- **A site with an address** this computer reaches (http, https) opens as it is.
- **A dev server on that computer's localhost** (`http://localhost:3000`) comes here over ssh, on this computer's localhost only, and opens as `http://HOST.localhost:3000`, or on another port when 3000 is in use here.
  - Allow is for that port of that computer, not another's nor this one's.
  - The forward ends once unused for an hour, not with the session; `systemctl --user stop 'nightdrive-forward-*'` ends them all now.
  - The host's ssh server must allow forwarding (`AllowTcpForwarding`, on by default).
- **A page that is only a file** there isn't copied: Claude serves its folder on the host's localhost and opens that.

### Your mail there

- Of your mail a session there reads (`mail_thread`) only what you gave it: a mail dragged from Mail into a message to it (or to its Project Manager), or into its task's title or note.
- It can hand that mail on, with its line in a task it makes or a message it writes, so a run the Project Manager starts reads it too.
- Nothing else opens there, also not a mail whose line Claude wrote by itself, and it can't search.
- It gets the whole thread as text and the attachments' names, not the files; Access › Mail holds as here.

## Your tasks

Under it all, Tasks is a task list of its own: projects, dues, a number on every task (`#42`) that you and Claude use,
a notification when one is due, and a new task from any window with ⌘⌥Space. A big task holds smaller ones and is ready
when they are done, and *Quick tasks* keeps the small things to come back to. The Hub keeps it the same on all your
computers, and [Companion](../../docs/companion.md) has it on your phone, where you can answer Claude too.

### Needs you

The sidebar has *Needs you*, its count on a coloured pill, what needs you now:

- Claude asking (a done task's session too).
- A reply, a finish or a turn that broke off you haven't read (opening the task reads a reply).
- A task a session says waits for you, and why.
- One whose branch waits to land (Try and Land on its row).
- One Claude says is done: *Review* (a full ball in the theme colour), until you check it and press its row's or page's **Done** (`⌃D`, Ctrl: ⌘D is the Drawer).
- A run in the project's own folder (no worktree) whose files are still uncommitted there, as *Uncommitted*, until they are committed.

How it behaves:

- **Seen** on its row or page (`⌃⇧D`) takes any of them out and leaves the task as it is, open with its due, with Undo; the next turn brings it back.
- Needs you lists its tasks in the order they came to it, the oldest first and a new question last. A row keeps its place while you stay there (after *Land in main*, its Done is where the button was).
- A task moved later (Later, `z`, or a due ahead) stays out of it until then, unless it asks. One in Review or waiting for you too stays out: it says *Needs you at 18:00* meanwhile and comes with its due's notification (a due on today's date without a time hides nothing).
- A session whose turn ended while an agent or a command it started still runs says *Waiting for an agent · 4 min* and stays out of Needs you (it is in Running), as Claude goes on by itself once that ends; the task's page names what runs. What waits for you in another way (a question, Review, Land, a plan) stays in Needs you. Commands alone hold it for 30 minutes, as a local server never ends: then it is *Your turn* again. A session in a terminal doesn't tell this.

### Done and Review

- The ring before a task's title is its checkbox: a click marks it done and a done one's check opens it again, as does a click on Review's ball or Land's mark (Done). While Claude works on it, asks or waits for your reply, its mark only says so.
- A task with tasks inside it has a ring of segments, one per task inside, filled green as they are done (past 12, one arc); it ticks off only once they all are.
- Only you mark a task done. Claude's `tasks_done` (or `tasks done` in its session) leaves it in Review, read or not.
- Its next turn opens it again (even one you marked done, so the turn's commits get their Land), and its done there puts it in Review again.
- A task whose check needs another task done first says *Waiting for #M* there instead, each number opening its task (Claude's `tasks_done` with `waits_for`, `tasks done N --waits-for M`, or `tasks edit N --waits-for M`; empty clears it). It stays out of Needs you until they are all done, then comes back in Review; the page's *Don't wait* puts it there at once.
- **Done** asks first on a task that is *Uncommitted*, that waits, or whose branch has commits not landed (`tasks done --anyway N` in a script).

### The other views

- Under Needs you: *Running* (every project's tasks whose session runs now or waits for its own agent or command, done ones too, with its last step and how long it has worked; one that asks you is in Needs you too), Today, Upcoming, your projects (lists) and Done.
- Today has what is due today and what is late; Upcoming every task with a date, the next 7 days one by one, then Later; a project the same, with its tasks without a due last, under No due.
- Dues are written the way Settings › Region does (`Fri 6.11. 9:30`; `Fri 11/6 9:30 AM` in the US).
- In every list (a project, Today, Upcoming, the search) a task with open tasks inside has their count (`› 4/15`): a click or Space shows the open ones indented under it, another hides them, and it stays so as you switch views.
- A task inside another that is in the same view goes under it rather than in a row of its own; the heading's and the sidebar's count, a project's too, is the rows of their own. One whose task isn't there keeps its own row and says which it is in (`In #42 …`).
- A narrow window hides the sidebar and puts the note and Claude's conversation on a switch. One that narrows stays on the side you were using: the conversation while the keys are in it or a message waits unsent, else the note.
- Dragging a file or text over a narrow window: a project's list shows a **Project Manager** place at its foot, and on a task's page the Note / Claude switch takes the drag. Drop there and it goes into that message (a file dropped on Note is attached), or hold there a moment and the conversation comes forward. A drag that leaves puts the view back.
- A task has a number (`#42`): you and Claude refer to it by that, in commits too.
- Claude adds and changes tasks with its tools too (Settings › Claude › Access › Tasks).

### Tasks inside tasks

- A task with tasks inside it waits for them. Claude's done on it while some are open is a plan: *Plan ready* in Needs you, with **Accept plan** (`⌃D`, `tasks accept ID`) where Done would be. You can still ask about the plan: Accept plan is back once the answer has come.
- Accepted, it stays open as an effort, out of Needs you, its state how many inside are done (`0/8`); the last one's Done puts it in Review (*All 8 done*).
- A run that ends without done while its task has open tasks inside (a review's findings) waits for them the same way, its last reply on the page; one that asks still shows.
- Your own Done on it (its row's or page's, `⌃D`, a notification's; a plan's once accepted) asks first, as it marks the open ones inside done too (`tasks done --with-inner ID`; one Undo puts them all back).
- A task inside the one a run works on, which that run finishes itself, is done at once: you check the run's own task, not each piece. One with a run of its own goes to Review as any other.
- A new task inside one in Review takes it out again.
- Opening a done task inside done ones again opens them too, up the chain (Undo puts them back). On a page, a done task with one still open inside it isn't struck through and shows its own count (`1/2`).

### Your own steps

- What only you can do before a task is done (a command to run, a restart, a build to send) a session puts on the task (`tasks edit ID --step TEXT --cmd CMD`, Claude's `tasks_edit`), not only in its report.
- Its row says *1 step*, and its page lists them under *Yours to do*: each command in a block with a copy button and *Run* (in a terminal: success ticks it), and a box to tick (`tasks step ID --tick K|all`, `--untick K`, `--remove K`), on a done task too.
- Your Done with one not ticked asks first (*1 step not ticked: … Done?*) and ticks them with the Done (`tasks done --steps-done ID`); one Undo puts it all back.

### Quick tasks

- Small things to come back to that are no task of their own: a notification you put off with its *Later*, and every open step of yours on an open task. They are under Needs you in the sidebar, *Quick tasks*.
- Each has the icon of what it came from (the notification's, or a terminal for a command, an upload for TestFlight, a package for a build), and opens the very thing it came from (the mail, the task, its command).
- A click or ⏎ opens one (it stays), *Run* (`r`) runs its command in a terminal and clears it once it succeeds, ✓ or Ctrl+D clears it (Undo in the message).
- One also goes by itself once it is dealt with: a mail when you reply in its thread (a one-shot rule, *Quick task: …* in `nightdrive rules list`). A step cleared here is ticked on its task, and one ticked there is gone here.
- A task due later keeps its steps out until then, as Needs you does.
- `tasks quick list` (`--all`: the held ones too), `tasks quick open|run|done ID`, `tasks quick add TITLE --open '["nightmail","show","ID"]'` (`--app`, `--entry`, `--wmclass`, `--body`, `--cmd`, `--clear`, `--glyph`: its Lucide icon; `--stdin` takes them as JSON); Claude's `tasks_quick_list` and `tasks_quick_done`.

### A new task from anywhere

⌘⌥Space in any window, Add task in the launcher, or Add task in the menu of the top bar's checklist opens New task, a
small floating window, only for that:

- ⏎ adds the task and closes it, ⇧⏎ adds it and starts Do task, ⌃⇧⏎ (the Ctrl key) adds it and opens it in Tasks, Esc closes it.
- **Project** and **Due** under the field (Tab, then ← →, or a click) pick where it goes (the last one used comes first next time) and when: Today unless changed, Tomorrow, No due, or Pick a day… (a month opens under it, ← → ↑ ↓ and ⏎ pick, or type the day).
- ⌘V puts a picture or copied files under the field, and they are attached to the task.
- The desktop stays in sight and usable behind it: drag the window aside by its card, and ⌘⌥Space brings it back forward; pressed in it, it closes it.

### A task's page

A task's page has its note, the tasks inside it, and Claude's conversation on it. The note is written in where it shows,
formatted as in [Notes](../notes/README.md) (headings, lists, boxes that tick with a click, a bar over selected text), and
saves by itself. A line a session adds meanwhile is merged in, and only lines you both changed ask Keep mine or Keep
theirs. A long note shows its first lines until Show more or Space.

### Projects

- A project's ⋯ menu (or a right click on it in the sidebar) › **Icon and colour…** gives it an icon and a colour of the theme's, so projects tell apart: in the sidebar, by its name, beside its tasks in Today and Upcoming, and on a task's page (also `tasks list-look LIST --icon NAME --color NAME`; `""` goes back to the plain folder).
- Any [Lucide](https://lucide.dev/icons) icon: typing searches them by name and Lucide's English tags ("ship", "email"), the usual ones first. ↓ goes into the icons, ↑ back, Tab round the colours, the search and the icons; the arrows or h j k l move, ⏎ saves, Esc cancels.
- **Claude in this project** in a project's ⋯ menu has how Claude works in it: its folder (here or on another computer), worktrees and landing, the account and the MCP servers. Switches keep the menu open; ←, ⌫, Esc or a click on ‹ at its top goes back, a click outside closes it.
- **Pin** in a project's ⋯ menu keeps it in the sidebar: with more than 5 projects and one pinned, the pinned come first and the rest fold under the **More** heading (a click or Space in the sidebar opens it; it stays as you left it).
- Both are in your order: drag a project, or ⌥↑ ⌥↓ in the sidebar. Dragged over the More heading it is pinned or unpinned. Those you haven't moved come last under More, by name. A new project is pinned last, so it shows.
- ⌘K finds every project. Also `tasks list-pin LIST` (`--to up|down|top|bottom`; `--off` unpins, `--off --to …` moves it under More).
- **Archive** in a project's ⋯ menu takes it out of the sidebar and its tasks out of Today and Upcoming (Needs you, Running and search still show them). **Archived**, after the projects in the sidebar (under More when there is one), lists them with the day each was archived: a click or ⏎ opens one, its button or `a` brings it back. ⌘K finds them too. Also `tasks list-archive LIST` (`--off`).

### Types, dues and repeats

- A task's **type** (bug, feature or idea) is a small fixed set, not free tags: Claude gives one to each task it makes, so bugs, new work and ideas for later tell apart. It is kept in the task's standard `CATEGORIES`, which the Hub and CalDAV sync as they are; another app's categories there stay.
- A change to marked tasks (`w`, `Ctrl+D`, `d`, `b`, a move) shows on their rows at once; one that takes over half a second says so in the toast (*Moving 30 tasks…*) until it is done, and one Undo takes it all back.
- A task whose due moves to a later day (`w`, Later, its page, `tasks edit --due`, `tasks snooze`, Claude) takes its open tasks inside along: those due before the new day (late, today, on the old day) get it too, keeping their own time; those due on it or later stay. The toast says how many (`+4 tasks inside`), and Undo puts them back too.
- A repeating task (↻ by its due) has one time open at once. Done leaves it in Done and adds the next time as a new task with the same title, note and project.
- The next time is due on the rule's next day after the done one's due (not after the day you did it), so a late one stays late and no more pile up behind it. Monthly on the 31st is a shorter month's last day. Don't repeat (in `w` › Repeat…) or the trash ends it.

### Notifications

- A notification comes when a task is due, with Done and Later. A task due on a day without a time is notified at 9:00 that day; one made after 9:00 for that same day isn't, as its time had passed when it was made.
- The notification is Nightdrive's default rule for `task.due`: `nightdrive rules mute default:task.due` turns it off, and a rule of your own can replace it (docs/signals.md).
- A task Claude adds (its tools, or the `tasks` command in a Claude session) shows a notification with Open, **Do task**, which starts Claude on it (or opens its page when it can't start yet, such as a list without a folder), and Undo. Yours show none.
- Those one session adds within a few minutes are one notification ("Claude added 15 tasks: #4466–#4480"), whose Undo takes them all back. `nightdrive rules mute default:task.added` turns it off; `task.added` is still sent for each task.

### Claude and your tasks

- A task's run or a project manager shows what it adds in its own conversation instead, as a card, with no notification: the same card as what other apps' Claude adds (a print in Forge), with the task's type, title, number, list and due.
- Those added in a row are one card ("5 tasks added"), a click opens its list. A click on a task opens it; **Do task** starts one with no session yet, and Undo takes it back. A done or removed task is struck through.
- Ask Claude: "remind me to call the dentist tomorrow at 10", "what's due this week?", "move the bread to Saturday", "make a list for the trip".
- Its changes show no notification of their own (Tasks has ⌘Z), except a task or list moved to the trash or removed, which shows one with Undo; Claude can undo any of them.
- A code, PIN or password in a task reaches Claude hidden (`[code hidden]`), unless Access › Tasks › *Codes, card numbers and passwords* is on.

## Actions and builds

**Actions** are what a project needs run by hand (publish the website to staging, deploy to production), kept on this
computer alone.

- The **Actions** button left of New task (`⇧A`) opens their menu, in groups, with how each last went (*ok, Fri*; a click on that, or `→`, opens what it printed), and **Edit or remove…**. The button turns while one runs and has a red dot after a failure.
- The output opens in Tasks, followed while the action runs, with **Copy** (`c`), **Run again** (`r`) and **Open as file**.
- As one you started ends, a line says so, with **Show**. With **Show the result when done** (in Edit, or `--show-result`) its output opens by itself instead, for one run for what it prints (a list, a report), unless you are writing something.
- With Tasks not in front a notification tells you; its **Open** shows the output (`tasks result ID`), which the notification itself never has but for a failure's last lines.
- **New action…** opens a conversation with Claude, which plans the action with you and adds it. Claude runs one when you ask for it and adds them (`tasks_action_run`, `tasks_action_set`), asking you on screen.
- An action can be Claude's (`--ask` below): running it starts a session in the project's own folder on a task of its own, where its report comes; while that task is open, it is run again there.

In a terminal:

- `tasks action PROJECT --new` does what New action… does; `--add "Website to staging" --cmd ./publish.sh --group Website` adds one; `--run NAME` runs it in the project's folder (`--dir` another) in the background.
- `tasks action PROJECT` shows each one's last run (`--json`), `--log NAME` its output.
- `--confirm` makes it ask before every run (a script gives `--yes`), `--terminal` runs it in a terminal window, `--edit NAME` changes it and `--remove NAME` takes it away.
- `--ask "Publish to staging and check the page"` in place of `--cmd` makes it Claude's.

### Builds

- **A build** (TestFlight, say) is an action that collects what landed in a repo into one build, for a repo built often by hand. It is this computer's alone.
- Set one with `tasks build REPO_PATH --set --name TestFlight --cmd 'tools/mac.sh ./build.sh'` (run with bash in the checkout; `--log FILE` for its output, else `~/.local/state/nightdrive/tasks/builds/REPO.log`).
- The Actions menu of each project whose tasks land there then has *TestFlight · 2 new: #4380, #4382*, the tasks landed since the last good build, and the button a dot while there are any. Picking it runs the build in the background; its end shows as any action's.
- Done, each task it took in gets a line in its note (*TestFlight build 142, 8ba4dd5c1*: the number the command printed as `build number: 142`, and the commit) and its steps for that build ticked, and the count starts again. Failed, the tasks stay new.
- Runs aren't told to add a step to send such a build.
- `tasks build [REPO]` says what is new (`--json`, Claude's `tasks_build`), `--start` builds, `--mark-built` counts from now, `--remove` takes it away.

## Keys

| Keys | |
| --- | --- |
| Hyper T | Opens Tasks, or brings its window forward |
| ⌘⌥Space | New task, from any window; again brings it forward, or closes it |
| `?` | Tasks' keys (they are Files') |
| `j` `k` or ↑ ↓ | Move in the list; ⏎ opens a task, Esc goes back; ← or `h` in the list goes to the sidebar. A view opens with no task picked: the first key picks the one under the pointer, else the top one in sight |
| `gg` `⇧G` or Home End | The first, the last task; in the sidebar, view |
| `Tab` `⇧Tab` | To the sidebar and back, from the list or a task's page (there `⇧Tab` is the note or Claude) |
| `1` … `9` | A view of the sidebar by its place (Needs you, Running, Today …), from a task's page too |
| ⏎ on a task's page, `⇧⏎` in the list | Do task (Continue once it has a session); `⇧⏎` leaves the list on show, starts every marked task (`s`), each in a session of its own, and on a task inside picked on a page (`j` `k`) starts that one without opening it, as its row's own Do task (under the pointer) |
| `⇧P` | Create plan |
| `⇧O`, a double click on a task | The task in a window of its own, beside the list (also `tasks window N`): its page with the same keys; a task inside it opens there too, Esc goes back and then closes it |
| `n` `⌘N` | New task, in the project on show, or on a task's page in its project (also `tasks new [LIST]`; `tasks new --inbox ID` makes it from an Inbox message, as its Make a task does): ⏎ adds it, `⇧⏎` adds it and starts Do task, `⌃⇧⏎` (Ctrl) adds it and opens its page. It is due today unless you change it (`Tab`) or pick No due |
| `⇧N` on a task's page | A task inside it |
| `j` `k` or ↓ ↑ on a task's page | Pick a task inside it; ⏎, → or `l` opens it, ↑ from the first or Esc lets go |
| `a` | Ask: Create plan, or a question to Claude about the task: Still relevant?, Next step? … (also `tasks ask --question KEY ID…`) |
| `⌃D` | Done, or open again |
| `⌃⇧D` | Seen: a reply (or a turn that broke off) out of Needs you until the next one, the task left open; on the marked ones too |
| `s`, `⇧↓` `⇧↑` (`⇧J` `⇧K`), Ctrl-click, `⇧`-click, `⌘A` | Mark several tasks in the list: `a` then asks about them all (e.g. Still relevant? for ten old ones), `⌃D` marks them done, `d` trashes them, `w` gives them all one due (each keeps its own time unless you type one), `x` cuts them; one Undo for all; `⇧⏎` starts Do task on each; Esc or a click on the list's free space lets them go |
| `x`, `v` | `x` cuts the marked tasks, the picked one, or the task whose page is open (their rows fade); `v` (or `p`) moves them into the project on show (out of the tasks they were in), or on a task's page inside that task. The tasks inside them go along, one Undo for all; Esc in the list lets go of the cut |
| `e` | Into the note, to write (Esc, or `⌘S`, which also saves at once: back to the page's keys). It saves by itself; there `⌘B` `⌘I` bold and italic, `⌘K` a link, `Ctrl+1`…`6` a heading (`Ctrl+0` none), Tab nests a list item, `⌘⇧M` shows the Markdown as it is, and selected text gets a bar of formats. `⌘` and a click on a `#42` opens it |
| Space | The open tasks inside the picked one, shown under it or hidden (as a click on its `› 0/8`) |
| Space on a task's page | A long note whole, or back to its first lines (also Show more, Show less, or a click on its faded end) |
| `w` | Due: Today, Tomorrow, End of week, This weekend, Next week, Next month, or Pick a day… (a month: arrows, ⏎; Tab: the time). **Repeat…** makes it repeat every week, month or year on its due's day. A click on the due on a task's page opens the same; its priority has its own menu. The list stays where it is when a due changes (here, `z` or Later): the pick goes to the next task, not after the moved one |
| `⇧W` | Due and priority in one panel: typed as `fri 930`, `+3d` or a date the way Settings › Region writes it, or picked from a month |
| `!` | High priority |
| `b` | The task's type: Bug, Feature or Idea (or none), shown as a chip on its row; the type on a task's page opens the same. With tasks marked, all of them |
| `f` | Show only bugs, features or ideas, in every view and the search, until you pick Every type (the button at the list's top right, there while the view has tasks or a filter is on) |
| `z` | Later: an hour on, or a day for a task without a time |
| `m` on a task's page | Write to the task's session; in a project's list or with the project picked in the sidebar, to its Project Manager (to its question's buttons first, while it asks; they take the keys a task's question does, → below). ↓ past the last task goes there too, ↑ in its empty field back |
| `⇧Tab` on a task's page | Note or Claude: the other side, the keys into it (the note's text or the message field), from the page, the note or the field. In the note, on an indented list item it outdents instead |
| `⌘J` on a narrow task's page | Claude, with the keys in its field, where the note and Claude take turns; again, back to the note |
| ↑ in the empty message field | Edit your last message still queued for the next turn (↑ again: the one before); ⏎ saves it in its place, Esc cancels |
| → on a task's page | To Claude's question or its Allow and Deny (a question also with ↓ ↑ `j` `k`); with no question, to the message field. Esc back. A click on a task takes the keys back from a field, what is written there stays |
| In Claude's question | ↓ ↑ `j` `k` (or ← →) go from option to option, Space picks one (several in a multiple choice), ⏎ answers with what is picked, Send also with nothing picked in a multiple choice (Claude gets *None of these*), ↓ from the last goes to the message field to answer in your own words (Other; ↑ in it comes back, unless a message of yours waits in the queue: then ↑ edits it). Allow and Deny take Space only |
| `⇧M` | Show or hide the Project Manager (`⌘J` too, opening it with the keys in its field, as every app's Claude) |
| `⌘End`, the round ↓ | Read back in a conversation (a task's or the Project Manager's), new lines don't pull it down: a round ↓ shows over its end, and it or `⌘End` goes back to the newest line and follows again |
| Dictation | With no field in use: into the task's message field (when it has a session), in a project's list the Project Manager's, to send with ⏎ |
| `⇧A` | The project's actions: run one (`⏎`), see what its last run printed (`→`; there `c` copies it, `r` runs it again), or plan a new one with Claude |
| `⇧S` | Start the project's Project Manager, while it has no session (as **Start** in its pane) |
| `c` | Copy the number (a click on it does too); `⇧C` copies the note |
| `⌘C` | Copy the text selected with the mouse in the conversation, the note, Claude's question or Yours to do; with none, the number |
| `r` or F2 | Rename (a project, in the sidebar) |
| `d` | To the trash (a project, in the sidebar: with its tasks), with Undo |
| `⇧T` | The task's session in a terminal |
| `t` | Try the task's change from its worktree (the row's or the page's **Try**) |
| Ctrl L | Land its branch (**Land in main**), once it waits to land: on its page or its row in the list |
| `/` or ⌘F | Search every project and Done: words in a title or note, or `#42`, which puts that task first (also `tasks search WORDS`). A task found inside another that is closed has a row of its own |
| `⇧N` in the list, ⌘⇧N | New project (also the + by Projects) |
| ⌥↑ ⌥↓ | Move a task in its project or in Today (or drag it): tasks with a due go by date, and among those due the same day (or at the same time) and those without a due high priority comes first, then normal, then low, each in your order; a task you move stays where you put it until its priority changes; a move never changes a due |
| Drag on a task's page | The tasks inside it have an order of their own, whatever their dues: drag one up or down (⌘Z takes it back). One made or moved inside goes last |
| Drag to a project | A task dropped on another project in the sidebar moves there, with the tasks inside it (⌘Z takes it back). A marked task takes the other marked ones along, in their order, here and in the list |
| Drag out | A task dragged out of the window, into a terminal with Claude Code, goes as a line: `Task #42: "…" (Nightdrive; read it with tasks_get)` |
| Drop in | A mail dragged from Mail's list (or any text, a link, files) let go on the task list or a project in the sidebar opens New task there, the mail's line as the title, `Mail: "…" – Name, 3.12.2026 (thread:…, read it with mail_thread)`, so Claude reads the mail when it does the task (more lines go in the note, files are attached). On the Project Manager's pane (in a narrow window its place at the list's foot), or a task's Claude field, it goes into the message instead |
| ⌘Z | Undo the last changes, one by one |
| ⌘K | Go to a project: type a few letters of its name, ⏎. Or a task: type its number (4143 or #4143), ⏎. Works from the message fields too (a task's, the PM's): Esc goes back to the field, its text kept |
| ⌥← ⌥→, the mouse's back and forward buttons, two fingers sideways on the touchpad (left: back, right: forward) | Back and forward through the views and tasks you opened, as in a browser (not while the keys are in a field with words in it, or in the note). A message written and not sent, or a note left with Keep mine or Keep theirs unanswered, stays with its task or project, and is there again when you come back to it |
| `1`–`9`, ⌃↑ ⌃↓ | A row of the sidebar, from a task's page too; ⌘B hides or shows it. Under 640 px it hides: ⌘B, `h` or the list's sidebar button opens it in the list's place, and a view picked (or Esc) brings the list back |

## In a terminal

`tasks help` lists the commands. Every command takes a task's number in place of its ID (`tasks show 42`). `--json`
gives what Claude reads.

### Tasks

- `tasks add "Buy milk" --due today --list Shopping` (in a task's run, without `--list`, in that task's list); `tasks add --parent 42 TITLE` puts a task inside another (`tasks edit ID --parent ""` takes it out).
- `tasks list --view upcoming`, `tasks list --query milk`, `tasks list --kind bug` (only that type's; `none`: those without one).
- `tasks list --since 2026-11-29` gives the tasks done since then, `--note-chars N` cuts the notes (`0`: none) and `--last-chars N` the session's last lines. `tasks list --json --brief` gives each task's short form (number, title, due, kind, what waits and runs), for a big list: Claude's `tasks_list` with `brief`.
- `tasks edit ID --due fri --list Home` (`--no-due` takes the date away).
- `tasks done ID`. From a Claude session it only marks it ready (`[r]`, `ready` in `--json`), or with open tasks inside plan ready (`[p]`, `plan_ready`), until `tasks accept ID` makes it an effort (`accepted`). One with open tasks inside asks first; `--with-inner` answers yes.
- `tasks undone ID` opens it again or takes ready back.
- `tasks move ID --to up` (`down`, `top`, `bottom`, or `--before ID`, `--after ID`; before or after a task inside the same task, or with `--inside`, among the tasks inside it).
- `tasks snooze ID --until "tomorrow 9:00"`, `tasks trash ID` (Claude's card for it names the task: `tasks card ID`).
- `tasks batch --json`: many of edit, done, undone, trash, snooze and restore at once, as a JSON list of their arguments on stdin (the window's changes to marked tasks).
- `tasks seen ID` marks its reply read, as opening it does or Seen (out of Needs you until the next turn; `--clear` takes the mark away).

### Notes, types, repeats and waiting

- `tasks edit ID --note-file FILE` (`-` for stdin) writes a long note, `--note-append TEXT` adds to its end. `tasks box ID --tick K` (`--untick K`) ticks its K-th checkbox. `tasks note write ID` writes it whole as the window's editor does (`--help`).
- `--kind bug|feature|idea` (add or edit; `none` takes it away) gives its type.
- `--repeat monthly:1` (add or edit; `weekly:mon`, `yearly:12-24`, or `weekly`, `monthly`, `yearly` for the due's day; `""` stops it) makes it repeat, `repeat` in `--json`.
- `--waiting WHY` (add or edit; `""` clears it, done too) says why a task waits for you: Claude's sessions set it, and it shows in Needs you.
- Set by another task's session, its page says *Asks in #N* and takes you to that one's thread, where the question is. Your answer in that thread (a message, Allow or Deny, a choice) clears it.

### Dues

A due is `[DAY] [TIME]`:
- the day `today`, `tomorrow`, `mon` … `sun` (the next one), `2026-11-05`, `+3d` or a date the way Settings › Region writes it (`5.11.`, `11/5/2027`);
- the time `9:30`, `930`, `14` or `3pm` (alone: the next such time);
- or `+30m`, `+2h`.

`tasks when "fri 930"` shows how one reads.

### Lists

`tasks list-new Shopping`, `tasks list-rename Shopping Groceries`, `tasks list-look Groceries --icon shopping-cart
--color lime` (`--palette` lists the choices), `tasks list-pin Groceries` (`--off`; `--to up`, `--before LIST`: its
place among the pinned, with `--off` among the rest), `tasks list-archive Groceries` (`--off`), `tasks list-remove
Groceries` (`--with-tasks` for one that has tasks).

### Opening the window

- `tasks task 42` opens the window at a task, `tasks window 42` opens the task in a window of its own, `tasks project LIST` opens the window at a project. `tasks do 42` is a notification's Do task.
- From a Claude session's shell (`CLAUDECODE=1`) these and `search`, `new`, `project`, `settings` and `open` leave your window alone: `tasks search WORDS` prints what it finds (as `tasks list --view all --query`), the others say what to use, and `--window` opens it anyway.

### Claude's sessions

- `tasks start ID` runs a turn (`--plan`: Create plan), `tasks say ID TEXT` writes to it (`--replace OLD`: in place of your queued message OLD), `tasks stop ID` ends a turn.
- `tasks permit ID allow|session|deny` answers it (`session`: Allow for this session). `--answer TEXT` once per question with choices, or `deny --say TEXT`: your own words in their place. `--request ASK`: only the ask with that id in `tasks runs --json`, refused when it asks another by then.
- `tasks terminal ID` opens it in a terminal. `tasks thread ID` shows what was said (the whole session, its questions and answers too; `[queued]`, `[sent]`, `[failed]` what is on its way).
- `tasks ask --question KEY ID…` asks Ask's question (`--questions` lists them, `--text T` one of your own; several tasks at once, the busy ones skipped; Claude's `tasks_ask`).
- `tasks runs` shows what runs, `tasks land ID` takes a task's branch into its checkout, `tasks unland ID` reverts its landings there (`--head SHA`: one) and `tasks worktrees` lists the worktrees.
- `tasks run ID` and `tasks message ID TEXT` are Claude's `tasks_run` and `tasks_message` (`tasks help`).
- A project manager: `tasks pm show|start|say|stop|permit|new|earlier|back LIST` as above; `tasks pm message LIST TEXT` is Claude's `tasks_pm_message`.
- A Claude session in a terminal that adds a task, sets its waiting, writes its note or marks it done is kept on it (a line added to its note only when it names the task, as a commit's `(#N)`: a release line doesn't). The page's Claude pane names it with its state (working, waits for you, ended) and *Show terminal*, and Do task asks to be pressed again before starting a second session beside it (`outside` in `--json`).

### Another app's conversation

- Another app's own conversation (Story's, one per story) runs the same way: `tasks chat show|say|stop|permit|new KEY`.
- The app gives its key, folder (`--dir`), name, rules (`--system`) and what it may never run (`--deny RULE`, a Claude Code permission rule; its tools see `NIGHTDRIVE_CHAT=KEY`).
- `--sandbox` holds its commands in Claude Code's sandbox: no network, writing only in its folder, no MCP server but Tasks' own. With it, `--allow RULE` runs that rule's commands without asking (the app's own work there).
- `--only-tools A,B` gives it those of Nightdrive's tools and its questions, nothing else.
- `tasks chat list PREFIX` lists the conversations whose key begins so, and whether each runs.

### A tasks folder for trying things

To try something apart from your own tasks, give it a tasks folder of its own:
`NIGHTDRIVE_TASKS_DIR=~/.local/share/nightdrive/tasks-test XDG_STATE_HOME=~/.local/state/tasks-test
NIGHTDRIVE_TASKS_NO_SIGNALS=1 qs -p ~/dotfiles/plugins/tasks/app` (and the same before `tasks`).

- The Hub syncs only `~/.local/share/nightdrive/tasks` and its trash, and the last variable keeps its changes off the signal bus and your rules.
- Such a folder keeps this computer's settings (projects' folders, managers, Land) beside it, in `tasks-test-config`, not in `~/.config/nightdrive/tasks`; `NIGHTDRIVE_TASKS_CONFIG` names another.

## Signals

Tasks sends these for rules ([Signals](../../docs/signals.md)), such as "when a task in the Home list comes due, turn
on the hall light". `nightdrive signals watch 'task.*'` shows them.

- `task.added`, `task.done` (yours), `task.ready` (Claude says it is done), `task.snoozed`, `task.trashed` (with `by`: `user` or `claude`) and `task.due` when a task's time comes, each with the task's `id`, `title`, `list` and `due`.
- `quick.added` and `quick.done` for quick tasks (`kind`, `title`, `app`, `by`).
- `tasks.action.ended` when a project's action or build ends (`name`, `project`, `result`: `ok` or `failed`, `seen`: Tasks in front showed it).

## Where they are

- Each task is a VTODO file (iCalendar, the standard), a folder per list, in `~/.local/share/nightdrive/tasks`: the layout vdirsyncer keeps a CalDAV calendar in, so syncing them with iCloud or another server can come later without a conversion. A list's name, colour, icon, place among the pinned or the rest and archive mark are in its `displayname`, `color`, `icon`, `pinned`, `place` and `archived` files.
- [Hub](../../docs/hub.md) syncs them between your computers now, a task edited on two of them merged field by field. What another app wrote in a file (alarms, repeats, its own fields) is kept when Tasks changes it.
- A list's order is each task's `X-APPLE-SORT-ORDER`, which Nextcloud Tasks, tasks.org and Apple's CalDAV Reminders read too; a task moved on two computers before they synced keeps the newer move.
- Quick tasks put off from a notification are VTODOs too, in a folder of their own there (`quick-tasks`, marked by its `quick` file, so no list shows it), and Hub syncs them too: one cleared on one computer is gone on the others. A cleared one stays a week for its Undo.
- A task moved to the trash stays in `~/.local/state/nightdrive/tasks/trash` for 30 days.
- `tasks disable` stops the notifications and takes Tasks out of the apps; your tasks stay.

## Troubleshooting

- **A forwarded dev server's page stops answering** after sleep or a dropped link: reload the page.
- **A dev server refuses the forwarded page:** one that answers only to names it knows needs `.localhost` among them.

Needs: nothing to set up (Python and notify-send, which Nightdrive has)
Keys: Hyper T, ⌘⌥Space (a new task)
