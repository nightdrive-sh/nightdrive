# Claude and your desktop

With Nightdrive's tools on, Claude Code can use your desktop: find a mail and draft the reply, add a task or an event,
play an album, set the wallpaper, tell you which key does what. You ask in plain words in any Claude Code session (⌘⌃Enter
in the Launcher, `nightdrive ask`, a terminal), and you decide in Settings how far it may go.

The tools come from `nightdrive mcp`, an MCP server on your own computer. Each tool runs a command an app already has
(`nightmail`, `contacts`, `deck`, `tasks`…), so nothing is there only for Claude, and everything works without Claude too.
Claude writes (⌘⇧C) and Mail's replies don't get the tools: what they read can't make them do anything.

Your Claude Code sessions, their place in the bottom bar and a second account are in [Claude sessions](sessions.md).

In short, Claude is part of the desktop as far as you let it be:

- **Ask Claude**: Hyper Space anywhere, or type in the Launcher and press ⌘Enter. Claude does it with Nightdrive's tools,
  and what's selected in the window is offered to attach ([Ask Claude](#ask-claude)).
- **Sessions**: the bottom bar shows every Claude Code session and which one needs you ([Claude sessions](sessions.md)).
- **Tasks' runs**: *Do task* hands a task to a session; its questions and its report wait on the task's page
  ([Tasks](../plugins/tasks/README.md)).
- **Claude writes** (⌘⇧C): a rough draft in any app, written out in a tone that fits ([Claude writes](#claude-writes)).
- **Access**: each area (Mail, Files…) is *Allow*, *Ask* or *No*; sending, installing and devices always ask, and
  passwords are never there ([Settings › Claude › Access](#settings--claude--access)).

It needs a Claude Pro or Max plan; the rest of Nightdrive works without one. The tools are experimental, and what Claude
reads goes to Anthropic ([What reaches Anthropic](#what-reaches-anthropic)).

## Ask Claude

The quick way: type a request in the Launcher ("Open three Finnish news sites") and press ⌘Enter, or Enter on the **Ask
Claude** row. Hyper Space (Caps Lock + Space) opens it anywhere to write in, and closes it. **+** in the field attaches
files.

- **Where**: it opens at the bottom centre of the screen you're on. Drag it by its empty parts to move it (kept for each
  screen); double-click there to bring it back.
- **On Enter** the field folds away and the conversation shows in a card above it: each step Claude takes, then its
  answer, a line at a time.
- **While Claude works**, its robot stays at the conversation's end with a line saying what it is up to, and moves a
  little by it (a twitch, a spark, zzz). Home Assistant, Forge, Mail, Deck and Calendar tools bring lines of their own.
  Once the answer begins, the robot stays beside its first line.
- **To go on**, just type (or click the card): the field comes back under it. Files attached or a picture offered wait
  in it, folded away too, for your next message.

The card lists no keys but ⌃C while Claude works: the rest are these.

| Keys in Ask Claude | |
|---|---|
| Enter, Shift+Enter | Send; a new line |
| ⌃C | Stop Claude |
| ⌘N | A new chat; a request from the search starts one too, and so does one after 15 minutes |
| ⌘Enter | Go on in Claude Code in a terminal |
| ⌘O | Move the conversation into a window of its own |
| ↑ in the empty field | Your last three requests above it, the newest nearest the field: ↑↓ or J K move, ↑ on the top one (or the wheel at the top) shows eight, and from there the list scrolls back over the last 7 days; PgUp PgDn Home End go further, Enter brings one back, Esc or ⌘H closes it |
| ⌘H | The same list at once at eight, over a conversation too |
| ↓ on the field's last line | The keys on its **+**: Enter picks files to attach, ← → reach the offer beside it, ↑, Esc or typing goes back to the text |
| ⌘, | Settings › Ask Claude |
| PgUp, PgDn | Scroll a long answer; text dragged over with the mouse is copied with ⌘C |
| Esc, or a click beside it | Close Ask Claude, without stopping Claude |
| A click on a link | Open it in the browser (a site named bare, `lwn.net`, too); a right click: Open Link, Copy URL, Copy Link Text |

- **A new conversation** is the field alone. ↑ in it shows your last three requests above it, the newest at the foot;
  ↑ on the top one or the wheel shows eight, and the list scrolls back as far as the history goes (7 days).
- **A row** says "in window", "working…", or how it ended when not well. A click or Enter brings its conversation back,
  or its window forward.
- **Settings › Claude › Ask Claude** (⌘, opens the Launcher's page) turns ↑ off (⌘H still opens the list), and the button's name in the bottom bar (the
  robot alone then).
- **With Ask Claude closed**, the bottom bar's robot looks about while Claude is working, and turns red once it has
  answered. A click on it opens Ask Claude again. A notification says so too, and its Open brings the conversation back. Without the bottom bar
  it is in the top bar, its name beside it.
- **A request runs on its own**, so it carries on through a restart of the desktop. After 15 minutes it is stopped.
- **In a terminal** (⌘Enter) Claude has its usual tools again, in manual mode: what the tools read came along, so each
  tool asks first until you change the mode (⇧Tab).
- **The history** (⌘H) is the same list, opened at eight rows with the newest selected, over a conversation too; Esc or
  ⌘H goes back to it. **Ask Claude History** in the Launcher lists them too, where typing searches the requests.
- **On a phone or an iPad**, [Companion](companion.md)'s round Ask Claude button, on its home, shows the same conversation and goes on with it.
- Each turn's end sends `askclaude.answered` on the [signal bus](signals.md): how it ended, never the words.

**When something is missing**, Ask Claude says what in its field's place, and nothing is turned on before you press Enter:

- **Nightdrive's tools are off** (as after an update from a version without them, or `nightdrive mcp remove`): *Turn on*
  does what the switch in Settings › Claude › Access does, and the field is there at once.
- **Claude Code isn't signed in, or isn't installed**: *Sign in* or *Install* opens a terminal for it. Open Ask Claude again after.

What you had written or dictated waits in the field. ⌘⌃Enter opens Claude Code in a terminal, with or without the tools.

### What it can use

Claude Code works there with Nightdrive's tools and nothing else: no shell, files, hooks or plugins of its own. The card
and Access below decide as always. A short card comes into the conversation (Enter allows, Esc denies), a long one on its
own. What the tools read (a mail, a note) comes along, so look at what it asks then as in any session.

**The web** is there only when Access › Web allows it, as Normal does. Claude searches, reads pages and downloads files:
audio, pictures, PDF and zip of at most 25 MB (200 MB a conversation), from public servers only.

- Downloads go into the conversation's own folder in `~/.local/state/nightdrive/ask/`, kept for 7 days after its last turn.
  Claude never opens or reads them back, so a file can't tell it what to do.
- What it found comes under its answer as cards: a sound plays there, a picture opens wider on a click, a page has Open.
  Each says its source and licence ("Licence unknown" when the page doesn't say).
- Save copies a download into Downloads, beside what is there.

### A window of its own

⌘O moves Ask Claude's conversation into a window, even mid-answer. The same Claude session goes on there, and Ask
Claude is empty for a new one, so several can run side by side. The windows open again after a restart of the desktop.

- ⏎ sends, ⌃C stops, ⌃? (or F1) shows its keys and ⌘W closes it.
- Claude names the conversation in a few words once it has an answer: one small call to the Haiku model, without tools.
- Claude's card for a short request shows in the window while it is in focus, else as the full card.
- In the history it says "in window", and Enter brings its window forward. Once closed, it opens in Ask Claude again.

### Ask about a window, a picture or a file

Hyper Space opens Ask Claude offering what you're looking at, beside the field's **+**: the files selected in Files, else the
text you just selected, else the picture on the clipboard ("Attach 3 files"). Tab or a click attaches it; nothing goes
until you do. Write your question, and Enter sends both.

![Ask Claude over Files: the three pictures marked there went with the question, and Claude's answer says the mail to Aino with them is in Drafts; the field waits below, and three Claude Code sessions run in the bottom bar](screenshots/ask-claude.jpg)

- **The offer's ▾**, and the attached piece's (or a right click), offer the rest instead: a screenshot of the window, an
  older selection, the clipboard's text.
- **Launcher › Tools › Ask Claude about this window** attaches a picture of the window under the launcher, named by its
  title. Nothing selected or copied goes by itself: that is in the piece's ▾, with the files selected in Nautilus or
  another file manager too, whose copy the offer doesn't use. Run again over the same window, the new picture replaces
  the earlier one; another window's is added beside it, and only the latest window's piece has the ▾.
- **A picture pasted** into the field (⌘V) and **files dropped** on it go with the next request too, each with its ×.
  Files dropped on the bottom bar's **Ask Claude** open it with them attached, ready for your question.
- **Claude reads only those**, through its `ask_attachment` tool. For a Claude Code session, copy the piece and paste it
  there.
- **Nothing is read** from the windows Claude never sees ([below](#what-claude-never-gets)), nor a password manager's copy
  on the clipboard. Clipboard text that looks like a password, a code or a card number goes only when you choose it.

### By voice

Hold Hyper (Caps Lock) with the [dictation](dictation.md) key (Hyper F5 or Hyper Fn on a Mac, Hyper Insert on a PC; ⌘⌥
in place of Hyper works too), speak, and let go: Ask Claude's field opens as you press and listens, and what you said
is sent as you let go, as a new request, its answer in the card. Esc closes it and Claude works on; the robot in the bar
turns red once it has answered. With Ask Claude already open, the words go into its field to check before Enter.

- **Undo** on the notification of a request that changed something (a task added, the volume set) takes back all of that
  request's changes at once.
- **With Ask Claude open**, what you dictate goes into its field instead, to check before Enter sends it. While Claude is
  busy with an earlier request, Ask Claude opens with what you said in the field.
- **Claude knows it was dictated.** It reads past the dictation's usual mistakes, makes "remind me …" (muistuta) a reminder
  and "idea …" a task in the Tasks list Ideas (Ideat in Finnish).
- **When it can't tell** what you meant, or a tool refused, it asks instead of guessing. Ask Claude opens with what
  was heard and Claude's question: write or dictate your answer there. If you are dictating into a window just then, it
  waits until you're done. Such an answer begins with `[?]` (defined in `quickshell/AskClaudeUnsure.js`).
- **Without the tools on**, Ask Claude opens to offer them, with what you said waiting in its field.

### Claude follows up

Ask Claude to keep an eye on something ("tell me when the print is done", "look again tomorrow", "check every hour
whether the disk is back") and, once you allow it on the card, it comes back to it by itself.

- **Each round** runs in the background, with Nightdrive's tools only and your Access settings, and goes on in the same
  conversation, where you find every round in Ask Claude's history. It runs while the screen is locked too; a tool that
  needs your card is refused then.
- **News** comes as a notification (**Open** shows the conversation), on your phone too or in [Inbox](inbox.md) if you asked for
  that. A round with nothing new says nothing.
- **It ends** when Claude finds what it waited for, after its rounds (48 by default) or its time (a week by default).
- **Schedule** (Launcher › Tools) lists the waiting ones among the scheduled commands, where you cancel them too. From a
  terminal: `nightdrive followup add --every 1h --until "the print is done" -- "How is the print doing?"`, `list`,
  `run ID`, `cancel ID`.

## Claude writes

Select a rough draft or your notes in any app and press ⌘⇧C. Claude writes it out in a tone that fits the place, in the
same language. Enter puts it in place of the selection, ⌘⇧C again writes another version, Esc cancels. With nothing
selected, it asks what to write.

- **In a Claude Code session** it writes your prompt.
- **In a terminal** (turn it on in its settings) it writes the command, with a warning if it deletes, overwrites or needs
  root, and runs it only on Enter.
- **Settings**: Settings › Claude › Claude writes (or Launcher › Settings) has the model, instructions of your own and the apps it stays out of.
- **What it sends**: the selected text (or what you type in its card) and the window's class and title go to Anthropic
  through Claude Code, only when you press the key. Claude has no tools there, not even your MCP servers or claude.ai
  connectors, and nothing is saved as a session.
- **The clipboard** gets its own content back, and Claude's text isn't kept in the clipboard history.

## Claude beside an app's own work

![Mail with its Claude beside the list (⌘J): asked which mails wait for an answer, it names Mikko's Slides for Thursday and Priya's recipe as links to the threads](screenshots/app-claude.jpg)

Notes, Mail, Calendar, Files, Home, Deck, Story and Forge have a Claude of their own on ⌘J (in Tasks, the Project
Manager): a conversation beside what you are doing, with that app's tools only.

- **Mail**: it searches, reads and proposes; you accept, and you send. While Access › Mail › Read is Ask, one yes covers
  what it reads for the message you just wrote; the next message asks again
  ([Mail](../plugins/mail/README.md#claude-beside-the-list)).
- **Files**: the open folder and the selected files go with each message. Moves, renames and the trash are proposals
  you accept. A file you select outside the folders Claude can use goes as an attachment would
  ([Files](../plugins/files/README.md#claude-beside-the-files)).
- **Forge**: it talks over the models before you print them and proposes their settings, which one press takes to the
  print's page ([Forge](../plugins/forge/README.md#claude-beside-your-models)).
- **A picture** goes with what you write in any of them: ⌘V in the field pastes a screenshot or a copied picture, and a
  picture can be dropped on the conversation. It waits under the field, × takes it back. Other files go only in Story and
  Forge's designs, where Claude can open them.
- **Kept until the conversation ends:** Nightdrive's copy of the picture is in `~/.local/state/nightdrive/tasks/pasted/`,
  and ⋯ › New conversation deletes it. Claude Code keeps its own record of the conversation, as of any session.

## Signing in again

Claude Code's sign-in ends after a while. In its last days Claude writes, Ask Claude, Mail and Translate give a
notification with the dates, once a day per account: **Sign in** opens a terminal with `claude auth login` on that account.
After the dates, they stop working until you sign in.

## What reaches Anthropic

Nightdrive's tools are **experimental**: use them at your own risk.

When Claude reads your mail, contacts, calendars, notes, files or a picture of a window, that goes to Claude's service
(Anthropic) as part of the conversation, as anything else Claude reads does. Only what a tool returns goes, and only
when Claude uses one: nothing is sent in the background.

Limit it with the level and the areas in Settings › Claude › Access, below (on Normal, reading what is private asks
each time), and turn it all off with its switch ([Turning it off](#turning-it-off)).

What you attach to Ask Claude yourself (a picture pasted, files dropped, what you attached from a window) goes the same
way, when Claude reads it with `ask_attachment`: a picture as a picture, text with codes and keys masked. Each piece
shows in the field with its ×, so nothing goes that you didn't see.

## Three kinds of tools

| Kind | Examples | What happens |
| --- | --- | --- |
| **Reads** | search mail, today's events, what plays, the newest downloads, the docs | at once |
| **Changes** | the wallpaper, the volume, a new task, a note, a draft, files moved into a new folder, a file to the trash | at once, with a notification that has **Undo** |
| **Actions with consequences** | sending mail, a Home Assistant device, installing software, a screen's resolution, Do Not Disturb on | only after you allow it on Nightdrive's card |

![Asked in the background to make the desktop teal with a teal wallpaper from Pictures, Claude has done both: its answer above, and the notification of the two changes in Appearance with Undo below it](screenshots/claude-undo.jpg)

Any read, change or delete can ask on the card too: that is your choice in Access, area by area (below). On the
Normal level, reading what is private (mail, contacts, calendar, notes, recordings, notifications, a window on screen)
and every delete do.

### The card

It shows exactly what will be done: the recipients and the text, the device and its new state, every package dnf would
install, every path a trash takes (a folder with how many files are in it), the app and title of the window Claude
wants to see. **Enter** allows, **Esc** refuses.

- **It refuses by itself** after 60 seconds with no answer, on a locked screen (the lock covers the card and takes the
  keys), and when you stop Claude in Claude Code (Esc there, or its own timeout for a tool). The card closes then, so
  nothing is allowed that Claude no longer waits for.
- **While you type elsewhere**, the card shows but leaves your keys where they go: Enter and Esc reach it once you pause
  for a second, or click it. A card too long for the screen allows only once you have scrolled to its end.
- **No Claude Code setting skips it**: the card is Nightdrive's, not Claude Code's, so a mail or a web page Claude reads
  can't send or switch anything without you seeing it first.
- **A screen or network change** (joining a Wi-Fi network too) also asks afterwards whether to keep it, and goes back
  by itself in 20 seconds unless you do. A screen's new scale or resolution is saved only once you keep it, so a restart
  in between brings back the one before.

**On your phone**: while you are away from the computer (locked, no input for 5 minutes, or *Away* set in
[Companion](companion.md)) and Companion is open on your phone or iPad, or its app takes notifications, the card comes
there too and waits 5 minutes. The first answer counts, from the phone or the screen (which shows it only while it
isn't locked). The phone's Allow comes only through Tailscale from your own login: nothing on the computer can allow a
card for you.

### Undo

Undo is on the notification for an hour; then Redo undoes the undo.

- **Changes in a row** in one area (seven tasks; less than a minute and a half apart, for at most ten minutes) share one
  notification, "Added 7 tasks", whose Undo undoes them all.
- **Ask Claude later** ("undo the wallpaper"): it keeps the last 100 changes, and a deletion as long as its Undo is on
  screen. "Undo that" is the conversation's own last change. The last 20 notifications keep their Undo button; an older
  one says to ask Claude, who can still undo each change.
- **Undo runs only what the change's tool would**: a log edited by hand runs nothing else. A change that couldn't be
  undone isn't offered as a change at all.
- **An undo that does what only the card allows** (Do Not Disturb back on, deleting an event Claude added) asks on the
  card too. So does a Redo that would put the sound on a speaker on the network or an event in a calendar others see,
  and Claude's undo that puts the sound back on such a speaker or a light back to its brightness.
- **One that would move the focus** waits while you type: **Try again** on the notification runs it.
- **When you ask Claude to undo**, the area's Access applies as it is now: Modify No refuses, Ask shows the card.
- **Asked which changes it made**, Claude sees what a change was made with (a draft's text) only for an area it may read
  now without asking, masked as that area's reads are.

### How much

- An area takes 20 changes a minute without asking; past that each one asks on the card, which says how many there were.
- When you asked for them (fifty tasks), **Allow all** (⇧ Enter) on that card lets the area take up to 100 changes, this
  one among them, without a card for a minute. What Access sets to Ask still asks.
- A call you refused on the card isn't shown to you again for two minutes (Claude is told to ask you in the chat).
- A text Claude gives a tool is at most 100 000 characters.

## Settings › Claude › Access

![Claude's access on the Normal level: each area's Read, Modify and Delete, Allow or Ask; Notifications and What's on screen ask before a read](screenshots/claude-access.jpg)

Launcher › Settings › Claude › *Access*, much like the privacy settings of a phone:

- **On or off** at the top: whether Claude Code has Nightdrive's tools at all (also [Settings](settings.md) › Claude ›
  Nightdrive's tools).
- **The level** sets every area at once:
  - *Strict*: only Nightdrive's docs and status, so Claude can explain how things work.
  - *Normal*, the default: reading your mail, contacts, calendar, notes, recordings, notifications or a window on screen
    asks you each time; the rest is allowed. Changes run at once with Undo; deleting asks.
  - *Open*: everything allowed.

  Once you change any choice below, the level shows as *Custom* (from the level you changed).
- **Areas…** opens [Settings](settings.md) › Claude › Access (`nightdrive mcp access open`). Each area has up to three choices, **Read**,
  **Modify** and **Delete**, each *Allow*, *Ask* or *No*:
  - *Allow*: Claude does it when it needs to (a change comes with Undo).
  - *Ask*: Nightdrive's card asks you each time, showing what Claude wants to read, change or delete. A read's card
    can't show what will be found, only what Claude looks for.
  - *No*: Claude doesn't see those tools. It knows the area is off, though, and when you ask for something only they
    could do, it asks on Nightdrive's card: the area, what Claude would then do and why. Sending and devices still ask
    on their own card. On the Hub, while your computer is off, nothing more can be allowed. That card's answers:
    - **Once** (Enter) allows its next call.
    - **This session** (⇧ Enter) allows it for that conversation (resumed too, until a week unused).
    - **Always** (Ctrl+Enter) sets the choice to *Allow* here, marked *allowed on Claude's card* until you set it again.
    - **Deny** (Esc) keeps it off, and Claude can't ask again for ten minutes.

  The picked row says in plain words what its choices let Claude do, and **More ›** lists every tool in the area. A dot
  marks a choice of your own; picking a level again puts them back to the level's (it asks first), but for what you hide from Claude (Mail's blocked senders, apps' notifications), which stays hidden. An app's area shows
  while the app is installed.
- **An area's own choices**, in its details (**More ›**), are on or off, and the level sets them too: off on Strict and
  Normal, on on Open. *Remove what Nightdrive needs* and *Codes, card numbers and passwords* are off on every level, and
  Contacts' parts of a card are set as below. Space turns the picked one on or off; in a terminal,
  `nightdrive mcp access option home-assistant unlock on`. Each area's are below.

Sending, devices, installing and turning Do Not Disturb on (it hides alerts) **always ask**, whatever the level or
your choice: where all of an area's Modify or Delete is such, the choice is only *Ask* or *No*. Turning it off is a
change with Undo. What Claude reads goes to Anthropic with its answer.

### Home Assistant

Its card shows the device's name and room from Home Assistant beside the id Claude gave, so `switch.sonoff_…` can't
hide the oven. It has three choices:

- *Unlock and open*, off: Claude only locks locks, closes covers (doors, gates, blinds) and arms an alarm. Opening is
  yours.
  - It runs no scene that sets one, nor a script or automation that would unlock, open or disarm one, and writes none
    that would. What one starts is read from Home Assistant; one it can't read (such as one in YAML outside the UI's
    files) isn't run either.
  - A script, button or switch whose name says a door, gate or lock gets a warning on its card: a switch that is a
    door's relay is a switch to Home Assistant.
- *Turn automations on or off*, off: Claude can run an automation but not stop one from running by itself (a leak
  alarm), so it makes new automations but doesn't change or delete one. One Claude runs keeps its conditions ("only at
  night").
- *Presence and location*, off: Claude doesn't get what tells whether anyone is home.
  - Not presence, occupancy or motion sensors, nor where your phones are (Home Assistant's app: address, distance,
    Wi-Fi).
  - Not a sensor or `input_boolean` whose name says it (`binary_sensor.jari_home`, "Someone home",
    `input_boolean.away_mode`). It doesn't switch one either, nor write a script or automation, or call a service, that
    reads or sets one.

### Contacts

A box for each part of a card beside the name:

- *Company*, *Job title*, *Email addresses* and *Phone numbers* are on on Normal: Claude needs them to write or call
  someone.
- *Street addresses*, *Birthday*, *Web addresses* and *Note* are off on Normal: they are other people's.
- A part that is off isn't given, nor searched or looked up by: Claude can't find who a number or a street belongs to.
- A note, when on, and the company, title and nickname (a shared address book's are anyone's text) come with card
  numbers, codes and passwords masked.
- Claude's search needs a word of two characters or more (a number three digits) and gives at most 25 people. Searches
  and cards give it at most 100 different people an hour, so the address book isn't read a letter or two at a time.

### Notes

*Folders Claude uses without asking*, none until you tick one: in it, and in the folders inside it, Claude reads,
writes, corrects, renames, moves and trashes notes with no card, whether Notes is *Ask* or *No*. Each change still has
its Undo. The notes outside follow the row's own choices.

- **It is for what every Claude session may know**: each one reads the folder, and may have written there what it read
  elsewhere.
- **Giving and taking it**: Space on a folder in the details, a right click on it in Notes' sidebar, or
  `nightdrive mcp access option notes folders add Work/Plans` (`remove`). Only you can: Claude has no tool for it.
- **Lists and searches** run without a card only when Claude asks for such a folder, and tell of nothing outside it.
- **A note moved in** from outside goes by the strictest of the row's three choices, as Claude could then read, change and
  trash it; one moved out, by Modify.
- **It is that very folder**: renamed, or removed and made again, it no longer has the permission, and neither does a
  new one by its name. The details say so; tick it again. A link doesn't lead in or out.
- Picking a level takes every folder off. Codes and passwords stay hidden, and many changes in a minute still ask.

### Codes, card numbers and passwords

Mail, Calendar, Notes, Recorder, Tasks, Ferry and Notifications have this choice, off on every level: what Claude reads
there comes with these hidden, before it leaves your computer. Turn it on for an area whose codes Claude should read
(`nightdrive mcp access option mail secrets on`).

- **Hidden**: one-time codes and meeting passcodes (`[code hidden]`), login and password reset links
  (`[login link hidden]`), card numbers with their expiry and CVV (`•••• 4242`), IBANs (`FI •••• 0785`), Finnish
  identity codes, passwords and API keys after their name (`Password: …`, `DB_PASSWORD=…`, JSON) and a password in an
  address (`https://user:…@host`). A Ferry text that is a code or a password is hidden whole.
- **Kept**: order and phone numbers, dates, prices and other links.
- **Tricks don't help**: invisible characters are taken out first and digits of other forms (`４`, `⁴`) read as 0–9, so
  a code split by them or spaced out (`4 8 2 9 1 3`, `4.8.2.9.1.3`, a thin space) is hidden too, as is a number to sign
  in with ("Use 482913 to log in").
- **A reply Claude drafts** comes back with its quote hidden the same way. The card that sends it shows `[code hidden]`
  where the mail has the code, and a line on it (*Hidden from Claude*) says what goes out so: the draft goes out whole.
  Such a reply goes only to you and those on the mail it answers (to anyone else, send it from Mail).
- **A note named after a code** ("Gate PIN 4821") is `hidden-….md` to Claude instead of its file's name, which stays as it
  is; it can still read, correct and move it, and the card says which note it is. Not hidden: a folder's name, and the file's
  name where another tool gives it (the newest files, signals, a file's versions in the backup). Such a code is better in the text.
- **It goes by patterns**, so a code written in an unusual way may get through, and now and then a number that isn't
  one is hidden.

### What's on screen

It has a list instead, empty on every level: *Apps it sees without asking*. Its rows are the apps open now; Space or a
click ticks one. In a terminal: `nightdrive mcp access option screen apps add kitty` (a window class or the app's name),
`remove` to take it off.

- **On Normal** Claude's picture of a window asks each time, and the card names the app and the window's title. A
  ticked app's windows Claude sees without the card. Password managers and private windows never, ticked or not.
- **The picture is of the window alone**: another window, a menu or a notification over it isn't in it. But all that
  window shows is: a password manager's browser extension pops up inside the browser's window, and so does a password
  you made visible on a page, so close those first.
- **The list of windows** names a private window's app (not its title), so Claude can tell a password manager is open.
- **Claude gets the window the card showed** with the title it showed, or none (a tab switched meanwhile, or while the
  picture was taken). A ticked app's window showing a title Claude hasn't pictured before asks again: the bank tab after
  Wikipedia.

### Mail

Mail has a list too, empty at first: *Mail Claude never gets*. Type an address (`maija@example.com`), a domain
(`bank.fi`, which takes `mail.bank.fi` along) or a tag (`tag:health`) in the field under it and press Enter; Space takes
the picked one off. In a terminal: `nightdrive mcp access option mail blocked add bank.fi`.

- Mail from or to an address or domain on it, and mail with a tag on it, isn't in Claude's unread, searches or threads:
  a thread shows only its other messages, and a draft can't answer one.
- Its notifications are left out of the latest notifications as well, as they name the sender and the subject.
- Your own `nightmail` in a terminal still shows everything.

Claude can send or throw away a draft you wrote too (the card shows all of it), but not one with Bcc, which Mail
doesn't send.

### Notifications

*Apps whose notifications Claude doesn't see*, at first the password managers and authenticators (1Password, Bitwarden,
KeePassXC, Authenticator, Aegis…). Its rows are the apps in the notification history. In a terminal:
`nightdrive mcp access option notifications apps add Signal` (the name a notification shows, exactly: a web app whose
notifications name it differently each time isn't caught).

A list that hides can't be read (edited by hand, say): its area's Read goes to *No* until it is fixed.

### Apps and files

*Folders Claude can use*: Claude finds, opens, moves, trashes and sends (Ferry) files, and takes a new wallpaper, only
in these folders and those inside them.

- **By level**: Strict has none; Normal has Downloads, Documents, Pictures and Desktop, wherever they are
  (`~/Lataukset` in Finnish); Open the whole home. `~/Projects` isn't on Normal's on purpose: it holds code,
  repositories and settings with their keys, and Claude Code reaches it with its own tools.
- **Adding one**: the rows are home's own folders and those at its top, Space ticks one; type a deeper one
  (`~/Work/Invoices`) in the field. In a terminal: `nightdrive mcp access option apps-files folders add ~/Projects`. A
  refusal names the folders and this place.
- **Where it applies**: Notes, Mail, Calendar, Tasks and the wallpapers keep their own, and Claude Code's own commands
  aren't limited by it. Ferry, the wallpaper and Mail's saved attachments and PDFs keep to it even when Apps and files is
  *No*. A list that can't be read gives Claude no folder.
- **A path counts where it really is**: a link can't lead into one of them or out of one. A hard link (a file with
  another name too, which could be anywhere) isn't opened or sent, nor read as a note: copy it instead. Hidden files
  never, whatever the list.
- **A new wallpaper** must be a picture by its content too, not just its name.
- **A file is checked just before** it is opened or sent, so a program of yours that swaps it in that moment could get
  past the check; Claude's tools can't.

### Software

Three choices. What they leave out you install or remove yourself: the Launcher's Install and Remove are as they were.

- *Install from any source*, off: every package of an install, dependencies too, comes from Fedora's own repositories,
  Nightdrive's COPR or, on a Mac, Fedora Asahi Remix's; a Flathub app's publisher is verified. Not RPM Fusion, other
  COPRs or repositories you added. Claude's search marks what it can't install.
- *Remove what Nightdrive needs*, off: nothing goes that Nightdrive installs (Hyprland, Quickshell, PipeWire, Firefox,
  kitty…, the lists `install.sh` uses), nor what would take one along.
- *Plugins from other repositories*, off: Claude installs only Nightdrive's own plugins.

Its card says where the software comes from (Fedora, Flathub and whom it verified), for a Flatpak app what its sandbox
lets it reach (`files: home` is all your files), and for a plugin the repositories its installer adds.

- dnf then installs only the packages and versions it found when it checked, from the repositories on the card, and
  imports no signing key (one not imported yet is yours to accept, from the Launcher).
- With the choice off it won't remove what Nightdrive needs, whatever the transaction has come to.
- Looking at what an install would change asks Flathub about the app, as a search does.

### Claude Code's own permissions

**These choices cover only Nightdrive's tools** (and Web, Ask Claude's). What Claude Code may do with its own, running
commands and editing files, is set in Claude Code. A command can do what a tool here can't without asking: `nightmail`
sends mail, `nightdrive mcp access level open` changes these choices.

So keep Claude Code asking before commands. Settings › Claude › Access, its page in the Launcher and `nightdrive mcp status` warn
you, naming each rule, if your `~/.claude/settings.json` or `settings.local.json`:

- allows any command (`Bash`, `Bash(*)`), or any arguments to a shell, an interpreter, `nightdrive` or a command that
  runs or writes anything (`Bash(nightdrive *)`, `Bash(timeout *)`, `Bash(find *)`, `Bash(cp *)`, `Bash(uv run *)`);
- runs a command the card or these choices keep back (`Bash(nightmail send *)`, `Bash(nightdrive mcp *)`);
- types or clicks (`Bash(wtype *)`, `Bash(ydotool *)`: Enter on the card allows);
- lets Edit or Write change these settings, Claude Code's own or the code the tools run (`Edit`, `Edit(~/.config/**)`,
  `Write(~/.cache/**)`, `Edit(~/dotfiles/plugins/**)`);
- or has `defaultMode` `bypassPermissions` or `acceptEdits`.

A project's own `.claude/settings` aren't read: look at them yourself.

### Where the choices are kept

The choices are in `~/.config/nightdrive/claude-access.json`, which `nightdrive mcp install` writes at *Normal* when
there is none. Once it has, a missing file means *Strict*, as a broken one does, until you choose a level again. The
next choice over a broken file keeps it beside as `claude-access.json.broken`, so what you wrote isn't lost.

A change applies at once: a session already open may still list a tool you set to *No*, but its use is refused; a new
session sees the new list. Welcome to Nightdrive asks for the level once, at the first login, with *Off* picked.
In a terminal: `nightdrive mcp access` shows what applies (`custom` once you changed the level), `nightdrive mcp
access level strict|normal|open`, `set mail read allow` (an area, `read`, `modify` or `delete`, and `allow`, `ask` or
`no`).

### Some calls ask once

- **A calendar**: the first event Claude adds to it shows the card; once you allow it, Claude adds to that calendar
  without asking. A calendar marked shared asks every time.
- **A web site**, the exact host (`github.com`; `gist.github.com` is another site), the same way. An address that holds
  another address (a redirect such as `google.com/url?q=https://…`), has a long query, or whose host isn't plain
  (`user@`, `%`, letters outside ASCII) asks every time, as a `mailto:` does: what Claude puts in an address goes to
  whichever site opens it.
- **A Tasks session on another computer** asks the same way, and its localhost is a site of its own
  (`localhost:3000 on devbox`: [Tasks](../plugins/tasks/README.md)).
- A refusal remembers nothing, and *Ask* in Access asks every time.
- `nightdrive mcp access allowed` lists what you allowed this way (in `~/.config/nightdrive/claude-allowed.json`), and
  `nightdrive mcp access forget calendar_add` forgets it, or `forget calendar_add "Family (icloud/family)"` one
  calendar, `forget open_address github.com` one site.

## What each area gives

*Ask* on Normal is in bold; † always asks.

| Area | Read | Modify | Delete |
| --- | --- | --- | --- |
| Docs and status | the docs and keys of this version, the version, plugins, displays, the backup's state | undo Claude's own changes; back up now † | |
| Mail | **unread, search, threads with your notes on them, accounts** (without the senders, domains and tags you block) | a new draft, archive, save attachments or a mail as PDF (in the folders it can use); send a draft †; write, edit or delete a note of yours on a message (on the card, with Undo) | **to Trash †** |
| Contacts | **search, a card** (company, title, emails, numbers; addresses, birthday, web addresses, note: choices) | | |
| Calendar | **calendars, events** | add an event (the first one to each calendar asks; to a calendar marked shared: †) | **an event †** |
| Tasks | lists and tasks | add, done, later | **to the trash** |
| Notes | **list, search, read (`~/Notes`)** (in the folders you tick: without asking) | a new note, add to the end of one, correct a place in one, rename, move to a folder | **to the trash** |
| Recorder | **recordings, transcripts (`~/Recordings`)**, transcriptions under way | transcribe, rename | |
| Reader | the feeds, their stories (what Reader fetched) and a story's text; Saved and Read later | add a feed, put a story in Saved or Read later or take it out, open a story in Reader (with Undo) | **a feed (with Undo)** |
| Maps | find places and addresses, a place's hours and contacts, directions; your favourites (a choice, off on Normal; of your Locations only the names) | save a place in Favourites (with Undo) | |
| Podcasts | search Apple's directory, the podcasts you follow, their episodes, Up Next, what plays | subscribe, put an episode in Up Next or take it out, play one in Podcasts (with Undo) | **a podcast (with Undo)** |
| Deck | what plays, search, albums | play, queue, pause and skip, like, Pick for me | |
| Ferry | whether it's on, devices, the box | send files or a text to a device † | |
| Home Assistant | devices and sensors and their history (presence and location: a choice), [Home](../plugins/home/README.md)'s pages, scripts and automations | arrange Home's pages (with Undo), switch a device, dim a light (with Undo), lock, close, run a scene or an automation †, call any service † (unlock, open, disarm, an automation on or off: choices); write a script or an automation, on the card, with Undo (changing an existing automation: the automations choice) | a script or an automation, on the card, with Undo |
| Controllers | your [controllers](../plugins/controllers/README.md), what their knobs, pads and buttons do | give one an action, or take it away (with Undo; never what would open a door nor an Enter; what is Home Assistant's asks every time, and not at all when Home Assistant is No) | |
| Notifications | **the latest** (without the apps you list, nor Mail's of blocked mail), reminders waiting and those that came and aren't done | send one, Do Not Disturb off, set a reminder (in minutes, at a time, on waking, at login, on arriving at or leaving a location), cancel one or mark one done (with Undo); Do Not Disturb on † | |
| Inbox | the messages in [Inbox](inbox.md) | leave you a message, add to one it left | |
| Signals and rules | the [signals](signals.md) there are, the latest of those the other areas let it read (Allow only), your rules, the alarms up | make a rule † (the card shows it whole; a command among its actions: †), remove one, acknowledge an alarm | |
| Appearance | wallpaper and theme now | wallpaper, theme, colour, night light, bar style | |
| Sound and display | volume, outputs, screens, network, locations, Bluetooth, battery, computers to wake | volume, output (a speaker on the network: †), brightness; Bluetooth on or off, connect a paired device; join a Wi-Fi network (saved or open; with a password †); a screen's scale or resolution, Low Power Mode, Wi-Fi or networking off †; add a location; wake another computer † | a location |
| What's on screen | **a picture of a window** (the apps you tick: without asking), the latest screen recording's name and length | save a screenshot (the screen, a display, or a region you pick) into Screenshots, always on the card, with Undo; record the screen into Videos †, at most 10 minutes unless it asks for longer, and stop its own recording; neither with a window it never sees in it (one that comes up meanwhile ends the recording and throws it away) | |
| Apps and files | windows, newest files (in the folders it can use: a choice), a file's earlier versions in the [backup](backup.md), Claude Code sessions, what's scheduled | bring back a file's earlier version beside it (Undo trashes it); open an app or a file, bring a window forward; copy a text to the clipboard (Undo puts back what was there, but never a password manager's copy); make a folder, move or rename files (a folder, over 50 files or from one of its folders into another asks); open a web address (the first on each site asks; a redirect, a long query or `mailto:`: †); schedule a command or a message to Claude for later, also on arriving at or leaving a place † (`nightdrive schedule`: it shows as by Claude), cancel one | **files to the trash** |
| Printers | the printers on this network, their state, toner and paper, the jobs | print a file (in the folders it can use) †, cancel a print job † | |
| Forge | the materials and their values; the print under way (progress, heat, the last one's outcome) and the printer's camera; the models in [Forge's own Claude](../plugins/forge/README.md#claude-beside-your-models), which only proposes | make or rename a material of your own (with Undo); Claude's watch over the print on or off (with Undo); pause the print or go on with it † | a material of your own (its prints go back to its base; with Undo) |
| Software | search, details, what an install would change, what updates wait and whether to restart | run `nightdrive update` † (in a terminal, where you give the password), install a package, Flatpak or plugin † (from other repositories, unverified Flathub apps, others' plugins: choices) | **remove a package or Flatpak †** (what Nightdrive needs: a choice) |
| Web (Ask Claude only) | search the web, read a page (Allow or No: nothing can ask in the background) | download a file into the conversation's own folder (audio, pictures, PDF, zip; not from your own network) | |

Claude doesn't bring a window forward while you type, nor open an app, a file or an address: it waits until you pause
for a second (half a minute at most, then Claude tries again later), so what you type doesn't land in another window.

Claude moves and renames files within one disk and never over another file: a name already there stops the whole move,
and Claude asks you for another. Its Undo puts everything back where it was and removes the folder the move made,
while it is empty; if something new is in the way, nothing moves back.

## What Claude never gets

- Passwords and the keyring, and the windows Claude never sees (password managers, private browser windows, the
  apps you list in Settings › Claude › Not in these apps): Claude sees no title of theirs and no
  picture, and Ask Claude offers nothing from them.
- Hidden files and folders (`~/.ssh`, `~/.config`…): not listed, opened, moved, renamed, trashed or sent with Ferry,
  on any level, and nothing is moved into one or given a name that starts with a dot.
- Nothing in `~/Mail`, `~/Notes`, `~/Projects`, another mail folder or a git repository goes to the trash or is moved
  out of it or into it, even on Open: a mail file trashed or moved away there would be deleted from the server by the
  next sync. Nor does Claude open a web page, an SVG, XML, a playlist, an event or a contact file (they load from the
  internet or import as they open); you can, in Files.
- Anything that can't be taken back without asking: no permanent delete (mail goes to Trash, files and notes to the
  trash), no recurring events deleted, no attachments Claude adds to a mail (your own draft's go, and the card names them).
- Shutting down, users, the clipboard and its history: it can copy to the clipboard, never read it.

The server has no network port: it runs only when Claude Code on this computer starts it, and what a tool returns goes
to Anthropic as part of that session, like anything else Claude reads.

## Turning it off

- One area, or one of its Read, Modify and Delete: *No* in Settings › Claude › Access.
- Everything but the docs: the level *Strict*.
- All of it: the switch at the top of Access, or `nightdrive mcp remove`. `nightdrive mcp install` gives the tools back,
  and `nightdrive mcp status` tells whether they're on.

`install` registers the server in Claude Code for every session and allows its tools there, so Claude Code doesn't ask
about each one on top of the card; `remove` takes away just what it added.
