# Nightdrive

**A keyboard-driven Hyprland desktop for Fedora, on a PC or an Apple Silicon Mac (Fedora Asahi Remix).**
⌘ shortcuts that work in every app, one launcher for everything, a top bar of thoughtful little menus, and a synthwave look.

![Nightdrive: Firefox, the Deck window playing FM-84, Mail and the Launcher on top](docs/screenshots/desktop.jpg)

**Hi, I'm [Jari Lehtinen](https://github.com/jarilehtinen).** I've always dreamed of making a desktop of my own. As a web
developer, user interfaces and ease of use are at the core of what I do. So I built a
desktop around what I wanted: windows managed and moved from the keyboard, one launcher for
everything, a top bar that just works, fast and light. With Claude Code, the dream came true, evening by evening.

> **Work in progress.** Nightdrive is my daily setup, published so others can use it or borrow from it. It's made for a PC
> and an Apple Silicon Mac: used every day on a MacBook Pro 14″ (M2 Max), and tested on PCs and in virtual machines.
> Feedback, issues and ideas are very welcome.

## Why Nightdrive?

[Hyprland](https://hypr.land) is a great tiling compositor, but on its own it's a toolkit: no bar, launcher, theme or apps.
Nightdrive puts all of that together into one opinionated desktop.

- **One main key, the Windows key on a PC or Command on a Mac.** This README writes it ⌘ (the Super key).
  ⌘C / ⌘V / ⌘X work in every app, including the terminal. ⌘S saves, ⌘W closes, ⌘Q quits, ⌘Space opens the Launcher.
- **Caps Lock is Hyper, the app key.** Hyper + a letter opens an app or brings it to the front: Hyper B the browser,
  Hyper F Files, Hyper M music. No app uses Hyper itself, so the keys are yours: pick the app for any letter or digit
  in the Launcher (Settings › Apps › App shortcuts).
- **Fits the machine it's on.** The installer recognises a PC, an Apple Silicon Mac or a virtual machine and sets it up to
  match: the keyboard layout you picked when installing Fedora, the graphics driver (NVIDIA too), the display scale. On a
  MacBook the top bar sits in the notch area, the top-row keys control volume, brightness, the keyboard backlight and
  dictation, and sleep is tuned for Asahi.
- **Everything is a keystroke away.** One launcher handles apps, passwords, clipboard history, emoji, screenshots, settings,
  installing packages and power. You rarely need a terminal for everyday things.
- **Apps of its own.** Files, Mail, Contacts, Calendar, Tasks, Notes, Text, Recorder, Deck, Garage, Disk Usage and Ferry come with it, made
  for the keyboard and in the desktop's colours.
- **Simple and readable.** Plain config files, a few small scripts, and comments that explain *why*.

## Highlights

### A launcher for everything

**⌘Space** opens the Launcher, as does the N█ logo at the top left of the bar. Start typing, and one search reaches all of it:

- **Apps** and **clipboard history**
- **1Password**: copy a password, username or one-time code
- **Emoji**, **screenshots** and a **colour picker**
- **Settings** and every **keybinding**
- **Software**: install and remove with `dnf`, and updates
- **Power**: lock, sleep, log out, restart and shut down
- **Music**: while it plays, a player row above the list

Type a request and press ⌘Enter, or Enter on the **Ask Claude** row: Claude does it with [Nightdrive's
tools](docs/claude.md) in a toast at the bottom centre, showing each step and its answer, and you can write back (⌘⌃Enter sends
it to Claude Code in a terminal instead; ⌘O moves the conversation into a window of its own, see [Claude](docs/claude.md)). A picture pasted into its field (⌘V) or files dropped on it go with the
next request, shown above the field with a × each; Claude reads only those, through its `ask_attachment` tool. The tools are experimental: what Claude reads with them (a mail, a file) goes to
Anthropic as part of the conversation ([What reaches Anthropic](docs/claude.md#what-reaches-anthropic)). When nothing
matches, **Open in Browser** under it opens what you typed in the default browser: an address as it is, anything else
as a search with the browser's own search engine. Search "Rename current space" to name the workspace
you're on in the bar.

It counts too: type `3*8`, `15% of 80`, `5 km in miles` or `100 eur in usd`, and the answer is the first row; Enter
copies it. Exchange rates refresh daily, and Settings › Launcher › *Decimal comma in results* answers `3,5`.

![The Launcher](docs/screenshots/launcher.jpg)

### Apps of its own

Files, Mail, Contacts, Deck, Ferry, Notes, Text, Tasks, Calendar, Today, Disk Usage and Games come with every install; Garage waits in
Launcher › System › Install › Recommended. They're made for the keyboard, in the desktop's colours, and fit any window: tiled
narrower, the sidebar steps aside; narrower still, the list and the message take turns.

- **[Files](plugins/files/README.md)**: your files and folders, with yazi's keys beside the ⌘ ones, a preview at the
  side and a big one on Space; it opens the folders other apps open, and shares the clipboard and trash with them
- **[Mail](plugins/mail/README.md)**: any IMAP account, quiet reading, notifications you can answer from
- **[Contacts](plugins/contacts/README.md)**: iCloud, Google or CardDAV, in sync both ways; Mail and the Launcher find them
- **[Deck](plugins/deck/README.md)**: Spotify (Premium) with your albums on a shelf, in the bar, the Launcher and the media keys
- **[Garage](plugins/garage/README.md)**: virtual machines from a ready-made Fedora or an ISO, with snapshots to go back to
- **[Disk Usage](plugins/disk-usage/README.md)**: what takes up the space, folder by folder, and the caches and Trash to clean up
- **[Ferry](plugins/ferry/README.md)**: a mailbox over Tailscale between your computers and your phone
- **[Notes](plugins/notes/README.md)**: your Markdown notes in `~/Notes`, written in its window, in folders and with
  #tags, found as you type there and in the Launcher; Apostrophe still opens them, if you like it better
- **[Text](plugins/text/README.md)**: plain text files, configs and scripts, side by side; what opens a .txt, .csv or
  .json, saved only when you say so
- **[Calendar](plugins/calendar/README.md)**: your iCloud, Google and CalDAV calendars by month, week, day or agenda,
  with reminders as notifications, invitations from Mail and repeating events; the Launcher finds what's coming
- **[Tasks](plugins/tasks/README.md)**: your tasks and the work Claude does on them: Create plan and Do task run a Claude
  session inside the window, its conversation on the task's page. Today, Upcoming, your projects, and a notification when
  one comes due; Claude adds and changes them too ([Claude and your desktop](docs/claude.md))
- **[Today](plugins/today/README.md)**: the day's review in one window: events, tasks due, what needs you, unread mail,
  Inbox and the Claude sessions waiting; a notification invites you on the day's first unlock, and on a light day
  Claude suggests what to do
- **[Games](plugins/games/README.md)**: your games with their covers, Steam's too; the controller's Xbox button opens it,
  and the d-pad and A play one

![Mail four ways: folders, list and message; list and message; and in a narrow window the list, then the message](docs/releases/0.6.0-mail-sizes.jpg)

### Claude writes

Select a rough draft or your notes in any app and press ⌘⇧C. Claude writes it out in a tone that fits the place, in the
same language: Enter puts it in place of the selection, ⌘⇧C again writes another version, Esc cancels. With nothing
selected, it asks what to write. In a Claude Code session it writes your prompt; in a terminal (turn it on in its
settings) it writes the command, with a warning if it deletes, overwrites or needs root, and runs it only on Enter.

It needs a Claude Pro or Max plan. Launcher › Settings › Claude writes sets the model and instructions of your own. What
it sends is under [Good to know](#good-to-know).

![Replying in Mail: a few careless words, ⌘⇧C, and Claude's reply goes in with Enter](docs/releases/0.6.0-claude-writes.gif)

### Ask Claude about this window

Press ⌘⌃C (or Launcher › Tools › Ask Claude about this window) and Ask Claude opens with what you're looking at
attached above its field: the files selected in Files, else the text you just selected, else the picture or text on the
clipboard. Write your question and Enter sends both. The piece's ▾ (or a right click) offers the rest instead: a
screenshot of the window, an older selection; with nothing selected that list opens by itself. Claude reads the piece
only through its `ask_attachment` tool. For a Claude Code session, copy it and paste it there.

Nothing is read from the windows Claude never sees (password managers, private windows, your own list in Claude writes'
settings), a password manager's copy on the clipboard is never read, and clipboard text that looks like a password, a
code or a card number goes only when you choose it.

### Menus you want to click

Click an icon and a small menu opens under it:

- **Wi-Fi** (and Ethernet with your wired profiles) and **Bluetooth**. A device connecting shows a notification with
  **Disconnect**, for headphones that join every computer they know: it disconnects them from this one and keeps them paired.
  A controller (Xbox) remembers one computer: to move it here from another, forget it there, hold its pair button until
  its light flashes fast and pair it in the menu. One paired without its key kept (it connects but does nothing) says
  **pair again**: click it with the controller in pairing mode. A keyboard's code to type shows in the menu, or as a
  notification while the menu is closed
- **Display**: brightness, night light, each screen's scale and refresh rate, and Arrange displays: the screens as tiles
  to drag where they stand on your desk (the laptop's too, with the lid closed), so the pointer crosses where they meet,
  the main display (workspaces 1–9: Make main, or `m`) and a phone dragged to Away, out of the pointer's reach.
  Notifications, Ask Claude, volume, brightness and reminders show on the main display (unplugged, the next one). A drop
  is applied at once. Beside the picture, the picked display's resolution, scale and refresh rate; a screen made larger
  or smaller stays beside its neighbours. **Other displays**: mirroring to a TV
  (Screen Mirroring plugin), an iPad or iPhone as a display of its own (VNC Display plugin)
- **Battery**: time left, the battery's health and **Low Power Mode** (tuned's power-saver profile; the icon turns
  yellow). The low battery warning at 10 % offers to turn it on, plugging in the charger turns it off; Launcher ›
  Settings › Battery has both switches
- **System**: load, memory, temperatures and the heaviest processes
- **Date and time**: a month's calendar with week numbers; ‹ › browse the months. With Calendar, today's events under it: a click opens one
- **Tailscale**: your devices, and on or off
- **Sound**: volume and the output, the microphone's volume and which one
- **Headphones**, while Bluetooth headphones are connected: their battery (AirPods per pod and case), an EQ preset made
  for them, noise cancelling, and music or headset mode
- **Microphone** and **Camera**, only while an app uses them: which apps
- **Notifications** (≡ at the right end, or ⌘Esc): the ones you've had, and Do Not Disturb. A click opens the app, a
  right click removes one, Clear removes all. Popups from one app stack up, newest on top: **+N more** opens the stack,
  each with its own buttons. A critical one, or one that waits for your answer (Claude's permission requests), stays on
  screen until you answer or dismiss it, and gets through Do Not Disturb without a sound; a low one goes straight to
  this list, without a popup. The list stacks them the same way, under **Needs you** what still waits for an answer.
  With Tasks on, **Later** on a notification (popup or list) keeps it as a quick task (Tasks › Quick tasks) and closes
  it: it opens the very mail, task or event again later, and a mail's goes by itself once you reply in its thread.
- **Music**: what Deck is playing, with the cover, the progress and the controls
- **Claude**: your Claude Code sessions and usage limits, under a robot (the bottom bar's too). A red dot on it tells a
  session is asking you something or finished while you were elsewhere, and a click goes to its window. A right click
  changes what it shows beside it: 5-hour or weekly usage as a number or a thin bar under the robot (orange past 90 %,
  red past 95 %), the number of sessions, or nothing. **runs out Tue** after Weekly's reset says the week's limit would
  end before it at your pace, judged by your earlier weeks once there are some (it needs half a day of use first;
  the history is in `~/.local/state/nightdrive/claude-usage`). The **bottom bar** has every session in a row at the bottom of the main screen
  (windows make room), with your quick tasks and Ask Claude at its right end. Launcher › Settings › Bottom bar turns it,
  each of these parts and its sound on or off; a part whose program isn't installed (Claude Code, Tasks) doesn't show.
  A session asking you something gets a red question mark and one waiting for your permission an orange shield
  (red after 3 minutes, hopping faster), which hop until you go to its window, one whose last reply ends on a ✅ line gets a green check, and a click goes to its window.
  The bar stays with no sessions too. The **+** after the last session lists today's tasks in
  Tasks (a click starts one, as its Do task; one already in the bar opens its page) and **New session**
  (`qs ipc call sessionsbar newMenu` opens it).
  Left of Ask Claude at its right end, an icon for each quick task (Tasks › Quick tasks: a notification you put off
  with Later, a step of yours on a task), five and then **+N**: hover shows its line, a click opens it, a right click
  clears it.
  As one starts to ask or gets its check, a soft sound (rising for a question, falling when done), never for the window
  you're in nor in Do Not Disturb; Launcher › Settings › Bottom bar › Bottom bar sound turns it off. A
  session that opened others with `nightdrive ask` (a project manager, say) gets a bot and a bold name, the ones it
  opened following it; a project manager whose project has an icon in Tasks shows that icon in its colour instead.
  A session of a project's task follows its project manager also when nobody opened it (Do
  task, a terminal, a resumed one); the groups, their sessions and the others go in the order of their workspaces, and on one
  workspace by window, left to right and top to bottom, a dot between each group or lone session.
  A lead stays one when the sessions it opened have closed. Chips are as wide as their names, and share the bar
  equally only when they don't fit. After the name, once past 5 minutes, how long its turn has run or it has waited
  for you (not on a finished one); a turn past 10 minutes, likely stuck, shows its time in orange. A session named
  `#N topic` (`nightdrive ask --name`) shows the task number small there, not in its name, while the name fits.
  **Hyper ←** / **Hyper →** go to the previous / next session in this order, bar or no bar, and **Hyper ↑** /
  **Hyper ↓** to the previous / next lead, and **Hyper 1** … **Hyper 9** to the first … ninth (a session's card
  shows its key; a digit you gave an app in App shortcuts stays the app's). The bar follows Settings › Top bar opacity, its focused session the active
  workspace's colour.
  **Launcher › Sessions** lists them all, the closed ones too: the running first (Enter goes to the window), then the
  rest, the newest first (Enter opens a terminal in its folder and goes on with the conversation, on its account).
  Typing searches their names, folders and task numbers (`#3120` or `3120`).
  **A project manager's space**: a session named *… Project Manager* or *… PM* (`claude -n`; or a background session,
  `claude --bg`, in the window that shows it with `claude agents`) gets a workspace of its own, as the left column, full height and half the width; started on a workspace with other windows, it moves to
  the first empty one. The sessions it opens with `nightdrive ask --background` open there on the right, as one group
  of tabs: one shows, its tab strip lists them, and a click, **⌃⌥⌘ ← / →** or the Hyper keys above switch between
  them. A new one is the last tab, behind the one shown, and the keyboard stays where you are. Nothing else joins
  the group: another window opened there is a tile beside it. A window a Claude session opens itself (a test terminal,
  an app's preview) never takes the keyboard, on any workspace: it is a tile where you are, for you to click. Alone, once its sessions
  have all closed, it fills the width; restarted, it goes back to its space (by its name). Moved to another workspace,
  alone or with ⌘ ⌥ ⇧ + a number, it makes that one its space, and its sessions open there whichever workspace you are
  on; a session moved away with ⌘ ⇧ + a number or ⌘ ⇧ D leaves the group and stays where it went (back from the drawer, it rejoins it). Other workspaces, and sessions no PM opened, are as before.
  **Two Claude accounts** (a Claude Code config dir each, `CLAUDE_CONFIG_DIR`): `~/.claude` and every `~/.claude-*`
  you have signed in to are found by themselves. The second account then gets a Claude icon of its own beside the
  first, each with its own menu (its sessions, **New session** on it and its usage), right-click setting and dot,
  and a session on another account than `~/.claude` has the account's name small beside its name in the bottom bar. To name them, or add a config dir kept elsewhere, list them in
  `~/.config/nightdrive/claude-accounts`, a line each: `~/.claude-work work` (the dir, then the name; without one, a
  dir's name is its own: `~/.claude-work` is *work*). `nightdrive claude accounts` shows what it found.

⌘⇧Space walks through the menus with the arrow keys, and ⌘+drag moves an icon. On a narrow screen the icons that don't
fit go into a **…** menu, the ones farthest from the clock first. If that's still not enough, the logo and then the empty
workspaces make room.

![The music, home and headphones menus in the top bar](docs/screenshots/menus.jpg)

### Apps without a terminal, and only the parts you want

**Launcher › System › Install › Software** searches Fedora's packages and Flathub's apps at once, one row per app, with the
details before installing (Tab there takes Flathub's when both have it). Browse has the 100 most popular apps and
categories. System › Remove takes software and web apps away; Ctrl+Enter there removes one without asking.

Nightdrive's own apps (Files, Mail, Contacts, Calendar, Notes, Text, Tasks, Deck, Ferry, Recorder, Disk Usage, Inbox) and Tailscale come with every install;
Garage, Nightdrive's app for virtual machines, waits in System › Install › Recommended. The rest are optional parts,
under System › Install:

- **Recommended**: apps Nightdrive sets up for you (1Password, Home Assistant…)
- **Webapp**: ready-made web apps with a key, or any site of your own
- **Plugins**: features for the desktop

A part that isn't installed doesn't show anywhere: no Launcher level, bar icon or key.

### A drawer for what you want at hand

⌘⇧D drops the active window into the drawer, and ⌘D slides the drawer up over your windows, dimming and blurring the rest.
⌘D again puts it away. ⌘⇧D in the drawer sends the window back to the workspace and place it came from. A tab goes alone,
out of its group, and back on its workspace it is a tab in that group again. It suits notes,
a to-do list or a chat you want one keystroke away without giving them a workspace of their own.

![The drawer empty, and with a terminal and Files in it](docs/screenshots/drawer.jpg)

### Little things that add up

- **Dictation**: hold F5 or Fn on a Mac, Insert on a PC, speak, and let go. It runs fully offline with Voxtype and Parakeet ([setup](docs/dictation.md)).
- **Snippets**: Launcher › Tools › Snippets; Enter pastes one. With auto-expand on, typing a trigger anywhere replaces it
  with the text. A snippet can have several lines (Shift+Enter), like an email signature.
- **Remind**: Launcher › Tools › Remind, pick the minutes (or type them: 25, 1h30m, or a time: 22:45), On wake, At
  login or On arriving / On leaving a place, type the message, Enter. It comes as a banner at the top of the screen with
  a sound, apart from the notifications, and stays until Done; Later waits again 15 min, 1 h or until tomorrow 9:00. A
  two-finger swipe closes the banner without Done: the reminder stays open (`remind open`), and a banner not closed
  shows again after a Quickshell restart. Until Done the top bar's notifications icon counts the open ones, and
  they are first in the Notifications menu (Later, Done) and under Open in Tools › Remind (Enter twice: Done). Claude
  sees them too and can mark one done ("the bins are out"). With Tasks on, Make a task (on the menu's row, under the
  banner's Later) adds it as a task due today and marks it Done. The waiting ones are listed in Tools › Remind too:
  Enter twice cancels one. They wait over a logout or a restart; one that came due meanwhile shows at the next login.
- **Schedule**: Launcher › Tools › Schedule, pick when (minutes, a time, On wake, At login, On arriving / On leaving a
  place; or type it: 25, 14:45, arrive work), type a command or a message to Claude, Enter. The row says how it is read,
  **Run** or **Ask Claude**; the row under it is the other reading. The waiting ones are listed there: Enter twice
  cancels one, Ctrl+Enter runs it now. The same as `nightdrive schedule` (below).
- **Places**: name the Wi-Fi networks where you are: Settings › Places › "*network* is…" at the office (or
  `nightdrive places add work`), or tell Claude "this network is work". A place is known by its network, so no location
  service is needed. Enter on a place lists its networks: Enter twice takes one off, and typing a name adds another.
- **From your phone**: [Ferry](plugins/ferry/README.md), one of Nightdrive's apps, is a mailbox over Tailscale between your
  computers and your phone. Two experimental plugins: [LocalSend](plugins/localsend/README.md) receives files from a
  phone once you accept them, and [AirPlay Receiver](plugins/airplay-receiver/README.md) mirrors an iPhone, iPad or Mac
  into a window.
- **[Screen Mirroring](plugins/mirroring/README.md)**: your screen on an Apple TV or an AirPlay TV, with sound, from the
  display menu or the Launcher (search "airplay"). Google Cast works from Chromium (⋮ › Cast…). Sharing the screen, for
  these and video calls, asks in a themed window: the whole screen or one window.
- **Themes**: seven colours that change the whole desktop at once, two synthwave wallpapers and your own (Settings ›
  Theme). GTK windows such as Files and the file picker follow the colour too.
- **Background apps**: ⌘W only hides chat apps and the music player, so they keep running (a tab alone: the rest of its group stays). Their shortcut brings them straight back.
- **Claude Code waits for you?** Its notification says which session and what it wants, and a permission request can
  be answered right there (Allow, Deny) when the notification shows all it allows: a long command, one run outside the
  sandbox, a file edit or an MCP tool gets Review instead, which goes to its session. While the bottom
  bar is there to see (on with its sessions, not under a fullscreen window or the drawer, you at the computer), it does the telling: a
  session that finishes, waits, asks you something or wants your permission gets its chip's mark and no notification
  (none in the history either; Companion still gets the question or request), and one opened in the background says
  nothing. Nor does one opened from the window you're in, as you asked for it.
- **Closed by mistake?** ⌘⇧U opens the window you closed with ⌘W again, in the same place. A terminal comes back in the
  same folder, with Claude Code in the same conversation. Press again for the one before it. A fullscreen window (a
  game) isn't closed by a stray key: ⌘W or ⌘Q asks you to press it again within 2 s.
- **No internet?** When Wi-Fi or a cable is connected but the internet doesn't answer for 10 s, a notification says
  so, and **Back online** when it comes back; meanwhile the network icon is orange, Wi-Fi's with a "!". A hotel's or
  café's sign-in page gets a notification of its own: click it to sign in. None when you turn Wi-Fi off or right after
  waking up. It follows NetworkManager's own check, once a minute. Off: Launcher › Settings › Notifications › Internet
  connection.
- **Battery ran out?** When the battery is low (under 20 % as the laptop goes to sleep, and each minute from 5 %), the open
  windows are kept. If it runs out, the next login asks whether to open them again, each on its workspace.
- **Web apps**: any site as an app window, from Launcher › System › Install › Webapp; System › Remove › Webapps removes
  one, with its logins. Their notifications have the web app's own name and icon (and emoji: Slack's `:thumbsup:` as
  👍), and a link to another site opens in your default browser; a window of the app's own site (Slack's sign-in to
  another workspace) stays an app window, never a Chromium one. A page that tries to open Slack's, Zoom's or Teams'
  desktop app (which have no Linux version here) gets a notification instead of an "Open With…" dialog: use the page's
  link to the web version.
- **Default apps**: which app opens links, mail, folders, text, code, images, video, music, PDFs and calendar files, and
  which terminal ⌘Enter opens: Launcher › Settings › Apps › Default apps (or `nightdrive defaults`). Hyper B, F and E
  open the browser, Files and Email you chose. Text files (.txt, .csv, .json) open in Nightdrive's Text until you
  choose another text editor, and code too until you choose a code editor. A link
  from another app opens in a new window, not as a tab: Firefox's is a setting there (Settings › Apps › Firefox), and
  Brave, Chromium and Chrome always do. A document no installed app opens (an .xlsx with no spreadsheet app, an .epub
  with no reader) says so, with the app to install where one is known, instead of opening as a zip in the file manager.
- **App shortcuts**: which app Hyper + a letter or digit opens: Launcher › Settings › Apps › App shortcuts. Your choice
  replaces a default, Nightdrive's or a plugin's. The other shortcuts are in the config files ([Make it yours](#make-it-yours)).
- **Cleaning the keyboard**: search "clean keyboard" in the Launcher (or `nightdrive clean`): the keyboard and touchpad
  stop working for 15 s, with a countdown, and come back by themselves (also if you close the lid). A mouse still works:
  click the countdown to end it sooner.
- **Mouse**: the wheel's scroll speed, from 0.5× to 3×, in Launcher › Settings › Mouse. The trackpad keeps its own.
  The keyboard goes to the window the mouse moves into. A drag let go over another window (text selected
  past a window's edge) leaves the keyboard where it was, until the mouse goes on into a window or you click.
- **Game Mode**: the CPU at full speed for a game, in Launcher › Settings › Game Mode (or `nightdrive game-mode on`).
  Without it the CPU slows down between frames to save power, and a game stutters (a long frame every second); off goes
  back to the profile from before. It is power-profiles-daemon's performance profile (tuned's throughput-performance).
- **Games**: the controller's Xbox button opens [Games](plugins/games/README.md) (without that app, Launcher › Games),
  and the d-pad, A and B work there; while a Steam game runs, the button is Steam's. Launcher › Games lists the same
  games, and searching finds Steam's (`nightdrive games` too).
- **Region**: how dates and times are written, apart from the language: Finland 3.11.2026, the US 11/3/2026 and 2:30 PM
  with weeks from Sunday, ISO 2026-11-03 and a few more, in Launcher › Settings › Region (or `nightdrive region set fi`).
  Nightdrive's apps follow at once; it is `LC_TIME` in `~/.config/locale.conf`, so other programs started after follow
  it too, and write their month and day names in the region's language. Not chosen, the apps write ISO dates and 24 h.
- **Remote login**: SSH into this computer from another one, off by default. Turn it on in Launcher › Settings › Remote
  login. It works over Tailscale from anywhere, and on the networks you allow: each one asks with a notification the
  first time (safe at home or work, not at a café), a cable again behind another router. That takes firewalld, which the
  installer turns on where there is no firewall; with one of your own (ufw, nftables) the networks are yours to limit. Root can't log in, and once
  `~/.ssh/authorized_keys` has a key, neither can a password (from the next `nightdrive update`).
- **Login apps**: what starts at login, in Launcher › Settings › Apps › Startup (or ⌥Enter on an app). Background apps
  start hidden. Only 1Password (if installed) is on by default, as its SSH agent and the Passwords level need it.
- **Login screen**: a password-only login screen in the theme's colours, for the user who installed Nightdrive. It is the
  lock screen too. Another user logs in from the text console (Ctrl+Alt+F3, with Fn on a Mac keyboard). If the lock
  screen ever dies, it comes back by itself, still locked; if it keeps dying, a plainer lock (hyprlock) takes over. If a
  screen stays blank or on Hyprland's "lockscreen app died" screen, ⌃⌥F3 replaces it with a new one.

## What's included

| | App | How it fits in |
|---|---|---|
| Window manager | [Hyprland](https://hypr.land) | Lua config, ⌘ keybindings |
| Bar, menus, Launcher | [Quickshell](https://quickshell.org) | one themed shell for the top bar, its menus, the Launcher and the on-screen displays; the microphone and camera show in the bar while an app uses them |
| Terminal | [kitty](https://sw.kovidgoyal.net/kitty/) | ⌘Enter, opens in `~/Projects`; ⌘C / ⌘V; Ctrl+click opens a link, or a path in the output (a file in the code editor at its line). Ghostty, foot, Alacritty or WezTerm instead: Settings › Apps › Default apps |
| Browser | Firefox | themed, tabs below the address bar, no tab bar with one tab, starts with an empty window (Launcher › Settings › Apps › Firefox) |
| Mail | [Mail](plugins/mail/README.md) (Nightdrive's own) | quiet reading, notifications you can answer from, replies Claude writes for you to read first |
| Contacts | [Contacts](plugins/contacts/README.md) (Nightdrive's own) | iCloud, Google and CardDAV, in sync both ways; Mail and the Launcher find them too |
| Calendar | [Calendar](plugins/calendar/README.md) (Nightdrive's own, vdirsyncer and khal) | iCloud, Google and CalDAV; reminders as notifications, today's events in the clock menu, invitations from Mail |
| Music | [Deck](plugins/deck/README.md) (Nightdrive's own Spotify player, needs Premium) | bar icon, music menu, player row in the Launcher, media keys |
| Phone | [Ferry](plugins/ferry/README.md) (Nightdrive's own) | a mailbox both ways with your phone and other computers, over Tailscale |
| Sync | [Hub](docs/hub.md) (Nightdrive's own) | Tasks the same on all your computers through a small server of your own, over Tailscale (Settings › Hub) |
| Printing | [CUPS](docs/printing.md), driverless | the printers on the network you're on (IPP Everywhere, AirPrint) and USB ones, in every app's print dialog with no driver to install, Settings › Printers for the default, the jobs and a test page, and a notification when a job has printed or the printer needs paper or toner |
| Backup | [restic](docs/backup.md) (`nightdrive backup`) | this computer once a day, encrypted, to an SSH server, a bucket or another disk; snapshots to restore from |
| iPad | [Companion](docs/companion.md) (Nightdrive's own) | your Claude Code sessions, dictation and six buttons of your own on an iPad or a phone, over Tailscale (Settings › Companion) |
| Virtual machines (optional) | [Garage](plugins/garage/README.md) (Nightdrive's own, qemu and KVM) | Hyper G; ready-made Fedora VMs or an ISO, snapshots to go back to |
| Disk space | [Disk Usage](plugins/disk-usage/README.md) (Nightdrive's own) | what takes up the space, folder by folder; Clean up empties the Trash and caches |
| Passwords (optional) | [1Password](plugins/1password/README.md) and its `op` CLI | Passwords level in the Launcher, SSH agent |
| AI | [Claude Code](https://claude.com/claude-code) (log in once with `claude`) | ⌘Enter asks from the Launcher, ⌘⌃Enter in a terminal, Claude writes (⌘⇧C), sessions and usage limits in the bar |
| Dictation | [Voxtype](https://github.com/peteonrails/voxtype) (Parakeet, offline) | hold F5 or Fn (Mac), Insert (PC) to talk |
| Network | NetworkManager, BlueZ, [Tailscale](plugins/tailscale/README.md) | Wi-Fi, Bluetooth and Tailscale menus |
| Audio | PipeWire, [EasyEffects](https://github.com/wwmm/easyeffects) | output switching (AirPlay speakers too, starting at most at 30 % and forgotten at the next login, as on a Mac), EQ presets for headphones, AirPods battery and settings, the headphone jack asks what went in |
| Notifications | Quickshell | the app's icon and buttons, history and Do Not Disturb in the bar, a low battery warning, the internet dropping; a crashed app's notification can Ask Claude why or Copy a short report (program, version, signal, the first frames) to paste into a session |
| Sounds | Nightdrive's own, made from scratch | notification sounds to choose from, and the desktop's own (volume, screenshot, charger, devices, lock) and the bottom bar's; Launcher › Settings › Notifications (the bottom bar's: Settings › Bottom bar) turns them off and sets how loud they are (Sound volume; a mixer's “System Sounds” doesn't change them) |
| Fonts | [Inter](https://rsms.me/inter/), [JetBrains Mono](https://www.jetbrains.com/lp/mono/) | Inter in the menus, the Launcher and the apps, in GTK apps, Firefox's and Thunderbird's own UI, and wherever an app asks for sans-serif; JetBrains Mono in the terminals, for code and paths, and wherever monospace is asked for |
| Files and images | [Files](plugins/files/README.md) (Nightdrive's own), Loupe | yazi's keys, a preview, Quick Look on Space; opens every folder. Nautilus stays installed as Files (Nautilus), found by search |
| Markdown | [Apostrophe](https://apps.gnome.org/Apostrophe/) | `.md` files open in it, themed |
| Web apps | Chromium app windows | your own, or ready-made ones: WhatsApp, Slack and YouTube with a key, and Teams |
| External display | Hyprland | workspaces 1–9 on the main display, one on the laptop's screen (⌘0) and one on a second display (⌘§, the key left of 1); with the lid closed only the displays are used; where the screens are and which is the main one in Launcher › Settings › Display › Arrange displays |
| Lock and idle | the login screen as the lock, hypridle | a screensaver after 10 min (a synthwave sunset, a falling-characters rain or a big clock; on the Main display, the others black), lock after 30 min (Settings › Screensaver); while locked, the same screensaver after the same 10 min, and a key or the mouse brings the password back (`nightdrive preview lock-saver [saver\|rain\|clock]` shows it) |
| Smart home (optional) | [Home Assistant](plugins/home-assistant/README.md) | rooms, devices and scenes in the Launcher, pinned devices in the bar |
| Mail, alternative (optional) | Thunderbird | themed, with a minimal toolbar ([details](docs/thunderbird.md)) |
| [Mac Keyboard Shortcuts](plugins/keyd/README.md) (optional) | [keyd](https://github.com/rvaiya/keyd) | ⌘N, ⌘O, ⌘P and the other free ⌘ letters as the app's Ctrl; ⌥⌫ deletes a word, ⌘⌫ to the line start; in Files Enter renames, ⌘O opens |

The optional parts, and more (LocalSend, AirPlay Receiver, Screen Mirroring, VS Code, Jottacloud…), are in Launcher ›
System › Install or `nightdrive plugins`.

## Requirements

One of these, with a minimal Fedora 44: Nightdrive adds what the desktop needs, nothing else. The installer tells which
machine it's on and sets it up to match.

- A **PC** (x86_64) with **Fedora 44** from the [Everything netinstall image](https://fedoraproject.org/misc/), with
  *Fedora Custom Operating System* picked in its Software Selection, and NVIDIA, AMD or Intel graphics. See
  [docs/pc.md](docs/pc.md) for the install and what's different on a PC.
- An **Apple Silicon Mac** (M1 or M2 series) with **[Fedora Asahi Remix](https://asahilinux.org/fedora/) 44**, its
  **Minimal** image (one of the choices in the Asahi installer). See [docs/mac.md](docs/mac.md) for the install and
  what's different on a Mac.
- A Fedora 44 **virtual machine** on the computer you already have, Mac or PC ([docs/vm.md](docs/vm.md)).

The KDE edition of either (Fedora Asahi Remix with KDE Plasma, Fedora 44 KDE) works too: KDE stays as a fallback session
until `nightdrive minimal` removes it ([Install](#install)).

Claude's features (Claude writes, Ask Claude, Mail's Reply with Claude, Deck's Curated, setting things up with Claude in
Welcome to Nightdrive) need a paid Claude plan, Pro or Max. The rest of Nightdrive works without one.

## Install

On a fresh Fedora 44 (above), logged in as your user on its text console, with a network connection:

```sh
nmcli device wifi connect "Network name" --ask   # on Wi-Fi; a cable needs nothing
curl --proto '=https' --tlsv1.2 -fsSL https://nightdrive.sh/install | bash
```

That runs [`bootstrap.sh`](bootstrap.sh): it installs git, clones Nightdrive into `~/dotfiles`, checks out the release
the site names (it stops if GitHub's `main` doesn't have it) and starts its installer.
`bash -s -- --dev` clones the dev channel instead; the [installer options](#installer-options) go after `--` too. The
same by hand:

```sh
sudo dnf install -y git   # a fresh Fedora has no git
git clone https://github.com/nightdrive-sh/nightdrive.git ~/dotfiles
cd ~/dotfiles
./install.sh
```

It tells which machine it's on and what it is about to do, and waits for Enter. Then sudo asks for the password once and
the rest runs unattended: the system update takes a while. If it stops (a lost connection), it says where: run it again.
On a Mac it first asks for the keyboard layout, if it's still the Minimal image's `us`, as the
login screen's password is typed with it (`--keyboard "fi mac"` answers in advance).

A minimal Fedora gets what a desktop edition would have: it boots to the login screen, the firewall is on and lets
LocalSend and AirPlay in as on Fedora KDE, and SSH goes off until you turn on Remote login (Launcher › Settings), unless you use it: you
install over ssh, someone is logged in with it, or you have a key in `~/.ssh/authorized_keys`.

Claude Code, Tailscale and Nightdrive's apps (Files, Mail, Contacts, Calendar, Notes, Text, Tasks, Deck, Ferry, Recorder, Disk Usage, Inbox) come with every
install and stay quiet until you set them up. The optional parts that are on by default (Apostrophe, YouTube) come too;
the rest can be added later from the Launcher (System › Install) or with `nightdrive plugins install ID`
(`nightdrive apps install garage` for an app).

**Trying it on the system you already use?** Nightdrive removes none of your packages, apps or files. This is what it
changes, and the way back; the installer lists what it did on your computer at its end, and keeps the list in
`~/.local/state/nightdrive/install.txt`:

| Changes | Back |
|---|---|
| Your settings and commands that Nightdrive has its own for (`~/.config/hypr`, `kitty`, Firefox's `user.js`…) are moved to `<name>.bak-<time>` | Move them back |
| The login screen, and the desktop starts at boot, locked | `config/greeter/switch.sh off` (below); `--no-greeter` keeps yours |
| The boot splash, and the GRUB menu is hidden | `config/splash/install.sh off`; `--no-splash` keeps them |
| GTK apps' fonts, icons and colours, in your other desktops too | `~/.local/state/nightdrive/gtk-before-install.sh` |
| SSH, if it stays on: only over Tailscale and on the networks you were on, no root login, and no passwords once you have a key | Launcher › Settings › Remote login |
| A server's firewall gets a desktop's zone (a zone you chose, or changed, stays) | `sudo firewall-cmd --set-default-zone=public` |
| A computer with no firewall gets firewalld, turned on: SSH, ports above 1024 and the ports in use stay open. Another firewall (ufw, nftables) isn't touched | `sudo systemctl disable --now firewalld` |
| mako is turned off, as Nightdrive shows the notifications | `systemctl --user unmask mako.service` |

Then **reboot**.

If the login screen can't start (Hyprland can't, say for a missing graphics driver), a text login comes up in its place:
log in, and `start-hyprland` starts the desktop or shows why it can't. Ctrl+Alt+F3 gives one too. `config/greeter/switch.sh`
picks the login screen:

| `switch.sh` | Login screen |
|---|---|
| `autologin` | Nightdrive's, the desktop behind it (the default) |
| `on` | Nightdrive's, starting the desktop after the password |
| `text` | A text login that starts the desktop after the password (`!bash` at its prompt for a text console), until the graphics are fixed |
| `off` | The one in use before Nightdrive's (KDE's on Fedora KDE, which stays installed as a fallback; GNOME's gdm…); on Fedora Minimal, which has none, the text login |

### Installer options

Give them to `./install.sh`, or after `--` in the curl line (`bash -s -- --choose`).

| Option | What it changes |
|---|---|
| `--no-greeter` | No Nightdrive login screen. On Fedora KDE, keeps KDE's; pick **Hyprland** there (not *Hyprland (uwsm-managed)*). On Fedora Minimal, which has none, a text login (greetd's agreety) that starts the desktop after the password |
| `--no-autologin` | The Nightdrive login screen starts the desktop after the password, instead of being its lock (black flashes at boot) |
| `--no-splash` | Keeps Fedora's boot splash and the GRUB menu (`config/splash/install.sh off` later) |
| `--yes` | Starts without waiting for Enter (without a terminal, as in a script, it never waits) |
| `--choose` | Lists the optional parts (and on a Mac the removals) first, to tick or untick |
| `--remove-unused` | On a Mac, also removes what one seldom uses: the Minimal image's server services (network logins and shares, smart cards, system logs, crash reports) and other Wi-Fi chips' firmware (`packages-remove-asahi.txt`). dnf shows everything that goes and asks |
| `--keyboard "fi mac"` | The keyboard layout and variant for the login screen, the desktop and the text console, without asking (xkb names: `localectl list-x11-keymap-layouts`) |
| `--vm` | The virtual machine settings, if the VM isn't detected as one ([docs/vm.md](docs/vm.md)) |
| `--no-nvidia` | On a PC, leaves an NVIDIA card's driver alone instead of installing RPM Fusion's ([docs/pc.md](docs/pc.md)) |
| `--with 1password,slack` | These optional parts on top of the defaults (`--dry-run` lists the ids) |
| `--without youtube` | The defaults without these; combines with `--with`, and leaves out Tailscale or one of Nightdrive's apps (`mail`, `tasks`…) too |
| `--all` / `--none` / `--defaults` | Every optional part / none / the defaults (Apostrophe, YouTube); Tailscale and Nightdrive's apps come with each |
| `--dry-run` | Says what it would do, with the optional parts' ids and the packages' names, then stops |

To pick the optional parts yourself, run `./install.sh --choose`: it lists them first (a number toggles one, Enter
continues):

```
  Nightdrive apps
   1 [x] Contacts          Your iCloud and Google contacts in a window of their own, kept in sync
   2 [x] Deck              Spotify player (needs Premium), Launcher and top bar
   3 [x] Ferry             Files and text both ways with your phone over Tailscale, no app
   4 [ ] Garage            Virtual machines: start, snapshot and restore them
   5 [x] Mail              Mail over notmuch: quiet reading, notifications, Claude's replies

  Recommended apps
   6 [ ] 1Password         Password manager: Launcher › Passwords, op CLI, SSH agent
   7 [x] Apostrophe        Markdown editor (Flatpak), opens .md files
   …

  Web apps
  13 [ ] Slack             Slack as a web app (Hyper+S)
   …

  Plugins
  17 [ ] AirPlay Receiver  Mirror an iPhone, iPad or Mac here (UxPlay, experimental)
   …

  22 [ ] Install all       every optional part above

  23 [ ] Remove unused     28 packages a Mac seldom uses: realmd sssd-common sssd-kcm nfs-utils …
```

The last row is a Mac's only, the same as `--remove-unused`.

### First login

At your first login, **Welcome to Nightdrive** opens and asks whether you have Claude Code (a Pro or Max plan).

- **With Claude**, sign in there first, and choose how much Claude may use of your desktop (*Claude's access*, see
  [Claude and your desktop](docs/claude.md)). Then Claude sets up Tailscale, Mail, Contacts, Calendar, Tasks, Deck and
  Ferry with you, each in a session of its own that does only that one thing.
- **Without**, it shows each one's steps right there, one at a time in plain words.
- **I'll do it myself** lists the apps, each opening its README in Apostrophe.

Leave what you don't need. Launcher › System › *Set up Nightdrive* (or `nightdrive welcome`) opens it again, and later
logins remind you with a notification until you finish it or say not to.

A few things stay manual:
- 1Password: in Settings › Developer, turn on *SSH agent* and *Integrate with 1Password CLI*. The Launcher's Passwords level
  needs the CLI integration.
- Thunderbird, if you chose it: open it once, then run `./link.sh` again to give it Nightdrive's theme (its profile
  doesn't exist before the first start).
- Optionally, set up dictation ([docs/dictation.md](docs/dictation.md)).

`./link.sh` on its own just (re)links the config files and is safe to run again. The repo can live anywhere; `~/dotfiles` is
only a convention.

### From Fedora KDE to Minimal

An install on Fedora KDE goes on as it is, with KDE as a fallback session. `nightdrive minimal` makes it what a fresh
install on Minimal is. Run it with `--dry-run` first: it lists what would go (KDE and what only it needed, some 600
packages) and what stays as yours, and changes nothing. Then, from Nightdrive's desktop or a text console (not Plasma):

```sh
nightdrive minimal   # asks once; --keep kate,okular keeps KDE apps you still use
```

It switches to Nightdrive's login screen, takes a read-only btrfs snapshot of the root and lets dnf remove what nothing
you keep needs. The kernel, the boot loader and what the system needs to start or repair itself always stay (in a virtual
machine also its guest agents): if dnf would remove one of them, it stops first. Common command-line tools (rsync, wget,
man pages…) stay too, as do a VPN plugin one of your connections uses and cron when it has jobs. KDE's settings move to `~/.local/share/nightdrive/kde-config-<time>`, and Wi-Fi
networks whose password was in KDE's wallet ask for it again.

The way back is printed at the end and kept in `~/.local/state/nightdrive/minimal-undo.txt`: `sudo dnf history rollback`
while the repos still have KDE's versions, or the snapshot in the root's place. Either way, put KDE's settings back
before you log in to Plasma (the file's `cp -a` line), as Plasma makes its own anew; `/home` isn't in the snapshot, so
they wait there. Once you're happy with Minimal, delete the snapshot (the same file says how), as it holds on to KDE's
files.

### Updating

Nightdrive checks for new changes every six hours and shows a notification with an **Update** button when there are some.
You can also update any time from the Launcher (**Update**) or a terminal:

```sh
nightdrive update
```

An install without one of Nightdrive's apps (Files, Mail, Contacts, Calendar, Notes, Text, Tasks, Deck, Ferry, Recorder, Disk Usage, Inbox) gets it with the next
update, once. Remove one, and it stays removed: Launcher › System › Install › Recommended or
`nightdrive apps install mail` brings it back.
Settings › Apps › Nightdrive apps turns one off or on.

It never overwrites your own edits: a repo with uncommitted changes is skipped with a note. On an install older than the
command, run it once as `~/dotfiles/bin/nightdrive update` (a plain `git pull` misses the new links and packages).

Updates come from **Stable** (the `main` branch), released once tested. **Development** (`dev`) gets every change
first: Launcher › Settings › Update channel, or `nightdrive channel dev` (`nightdrive channel stable` goes back).

Stable gets the changes as releases, each with notes on what's new: an update that brings one shows its notes at the end,
`nightdrive version` tells which release you have, and every release is in the [changelog](CHANGELOG.md). The Launcher's
**System › About Nightdrive** (or search "version") shows the release, the channel and the computer, with links to the
website, the documentation and the GitHub issues.

#### The nightdrive command

The same `nightdrive` command reaches the settings from a terminal (`nightdrive` alone lists everything):

| Command | What it does |
|---|---|
| `nightdrive update` | Updates Nightdrive and the system (above) |
| `nightdrive update check` | Only looks for new changes, and for system files (in /etc) that differ from the repo's (what the six-hourly check runs) |
| `nightdrive channel` | The update channel, stable or dev; `nightdrive channel dev` switches to it |
| `nightdrive version` | The release you have, and the channel |
| `nightdrive minimal --dry-run` | On an install on Fedora KDE: what turning it into Fedora Minimal would remove, and what stays as yours; without `--dry-run` it does it ([Install](#install)) |
| `nightdrive theme color teal` | Theme colour: violet, blue, teal, green, amber, rose or graphite; aerc (if you use it) gets it too, unless you have picked a styleset of your own |
| `nightdrive theme set background '#181722'` | The look: the terminals', the Launcher's, Firefox's and Thunderbird's background and opacity, the window borders and shadows; `nightdrive theme look` lists the settings, `default` puts one back (also Theme Editor, Launcher › Settings › Theme) |
| `nightdrive theme font "DM Sans"` | The font of the menus, the Launcher and the apps (with `font` in the local slot `trials`, also Launcher › Settings › Theme › Font, which lists the fonts on trial): an installed family (`fc-list : family`); without a name, prints it; `default` goes back to Inter. Sizes are made for Inter; JetBrains Mono is drawn a little smaller to look as big |
| `nightdrive theme save "My theme"` | Saves the colour and the look as a theme of your own; `nightdrive theme themes` lists them, `use ID` switches, `delete ID` removes one, `reset` goes back to Default |
| `nightdrive wallpaper set <image>` | Changes the wallpaper (an image from elsewhere, such as Downloads, is copied to your own backgrounds first); `nightdrive wallpaper current` prints it |
| `nightdrive display list` | Each screen's even scales; `nightdrive display scale eDP-1 2` sets one, `mode eDP-1 2560x1440` the resolution (`auto` for either goes back to the default). With `--keep` last, a card asks whether to keep it and it goes back in 20 s unless you do. `display json` gives it all as JSON |
| `nightdrive displays` | The Displays window (Settings › Display › Arrange displays). `nightdrive arrange` lists where the screens are (`--json`); `arrange side DP-1 left HDMI-A-1` puts one beside another, `main DP-1` makes it the main display, `away HEADLESS-IPHONE` a phone out of reach, `reset` back to Hyprland's own places |
| `nightdrive sound` | Volume and outputs as JSON; `sound volume 40` sets the volume (`--mute on`/`off`), `sound output NAME` the output |
| `nightdrive brightness 60` | The screen's brightness in percent; without a number, prints it. `0` turns the laptop's screen dark: brightness up, the slider or another percent lights it, and so does any key when it is the only screen |
| `nightdrive screenshot text` | Pick a region: its text goes to the clipboard and is printed (OCR, as ⌘⌃S); `region`, `window` and `full` save a screenshot too, `clip`, `winclip` and `fullclip` only copy it |
| `nightdrive network` | Wi-Fi and the network as JSON, with whether the internet answers; `network wifi off` (or `all`) turns it off, `on` again; `--keep` as with the display |
| `nightdrive printers` | The printers on this network: state (out of paper, toner low), toner or ink left, two-sided and colour, the default (`--json`, as for all of these); `jobs` lists what is waiting (`--completed` what is done), `cancel ID` (or `--all`) cancels, `print FILE` prints a PDF, an image, text or an Office document (through LibreOffice, if installed) to the default printer (`--printer NAME`, `--copies N`, `--duplex`, `--pages 1-3,5`), `default NAME` sets the default and remembers it for this Wi-Fi (the default follows the network) and `testpage` prints CUPS's test page. A printer is named as `printers` lists it, as print dialogs show it, or by its UUID ([Printing](docs/printing.md)) |
| `nightdrive bluetooth` | Bluetooth's devices as JSON; `nightdrive battery` the battery's charge, time left and health |
| `nightdrive low-power on` | Low Power Mode on a laptop, `off` or `toggle`; `status` (`--json`). `suggest off` stops the 10 % warning offering it. A rule may hold or cancel it (docs/signals.md) |
| `nightdrive game-mode on` | Game Mode: the CPU at full speed for games, `off` (back to the profile from before) or `toggle`; `status` (`--json`). A rule may hold or cancel it (docs/signals.md) |
| `nightdrive games` | The games here, from their `.desktop` files and Steam's library (`--json`; `--all` adds the Steam games you own but haven't installed); `launch ID` starts one, switches to it when it is running, or opens Steam's install dialog for one not installed |
| `nightdrive bar-style opacity 80` | Top bar opacity; also `icons`, `icon-opacity` and `highlight` |
| `nightdrive nightlight on` | Night light's warm tint, `off` or `toggle` (also Launcher › Settings › Display) |
| `nightdrive appearance` | The wallpaper, theme, night light and the top bar's look now, as JSON (`wallpaper list --json`, `theme state`, `bar-style show` give each part) |
| `nightdrive notifications` | The latest notifications (`--limit N`, `--json`); `dnd on` / `off` turns Do Not Disturb on or off (a rule may hold or cancel it), `send "Title" "Text"` shows one (`--app NAME`) and `remove TAG` takes it away again |
| `nightdrive remind 15 "Tea"` | A reminder in 15 minutes (`90m`, `1h30m`; up to a week) or at a time (`22:45`, the next one), as Launcher › Tools › Remind sets one; also on `wake` (the first unlock after the computer next wakes), at the next `login`, or on arriving at or leaving a place of `nightdrive places` (`remind "arrive work" "Finish the sheets" --from 05:00`: not before then, so said in the evening it waits for the morning). One that comes behind the lock waits for the unlock; an arrival that hasn't come in a week comes anyway, saying so. `remind list` shows the waiting ones (`--json`), `remind cancel ID` (or `all`) takes one away. One that came stays open until done: `remind open` lists them, `remind done ID` takes one away (`reopen ID` undoes it, as Undo does after Claude's), `remind show ID` gives a waiting or open one, `remind later ID 15` (`60`, `tomorrow`: 9:00) makes it wait again; one closed without either comes back once in an hour, then at the next login, then only on the list. Each is a rule on the signal bus ([Signals](docs/signals.md) › Rules), told once even with the bus down |
| `nightdrive schedule 14:45 "make"` | Runs a command at a time (`14:45`, the next one), in minutes (`15`, `1h30m`; up to a week), on `wake` (the first unlock after the computer next wakes from sleep), at the next `login`, or on arriving at or leaving a place of `nightdrive places` (`schedule "arrive work" make`, `"leave work"`: its Wi-Fi comes or goes; `--from 05:00`: not before then, so said in the evening it waits for the morning; one that hasn't come in a week asks, **Run** or **Skip**), once, with a notification saying what ran and how it went (its output: `journalctl --user -u 'nightdrive-*schedule-ID*'`); one argument is a shell line, several are words. A line whose first word isn't a program (`schedule wake "start the morning's tasks"`) is a message to Claude instead: a new Claude Code session gets it in a window of its own, or with `--to SESSION` (an id or a name from `nightdrive sessions`, e.g. `--to "Nightdrive Project Manager"`) that session: typed into its window after a 5-second warning if it runs (not while it waits for your answer or has a draft of yours in its input line: it waits up to 10 minutes, then the notification says it wasn't sent; the draft is read in kitty only, other terminals get it typed as before), else resumed with it. Adding it says which it is (**Run** or **Ask Claude**, as `schedule list` does); `--run` or `--claude` says it instead. `--dry-run --json` only says how it would be read. `schedule list` shows the waiting ones (`--json`), `schedule run ID` runs one now, `schedule cancel ID` (or `all`) takes one away and `schedule uncancel ID` gives it back. Claude can schedule one too (its tools in [Claude](docs/claude.md)), say to go on with the work in the morning: you allow each on the card, and it shows as by Claude. Nothing runs behind the lock: a time or an arrival that comes while the computer sleeps or is locked runs at the unlock. One missed over a logout or a restart runs at login if it is under 12 hours late; an older one asks, **Run** or **Skip**. Each is a rule on the signal bus ([Signals](docs/signals.md) › Rules) and runs once, even with the bus down |
| `nightdrive places add work` | Names the Wi-Fi network you're on as a place (`add home "Koti" "Koti 5G"` names others), for reminders and commands that wait for arriving or leaving; `places` lists them and whether you're there (`--json`), `places here` says where you are, `remove NAME` and `forget NAME SSID` take one away. Names match in any case; one network may be in two places (eduroam). Kept in `~/.config/nightdrive/places.json`, yours only. `places check` (`--json`) notices arriving and leaving, run by itself when the network changes, at waking, login and unlock: arriving is joining a place's network after 2 h away (a weekend asleep counts, a lunch nap doesn't), leaving is its network gone for 3 min; `journalctl -t nightdrive-places` shows them |
| `nightdrive signals watch` | Follows the signal bus, Nightdrive's events in one stream, as they come (`'mail.*'` for some; `--json` for scripts); `signals emit user.NAME key=value` sends one of your own, `recent` and `state` show what it remembers, `list` the signals there are; `nightdrive rules add` acts on them, can hold Sleep or Shut down with a card first, and `nightdrive alarm` raises an alarm that sounds until acknowledged ([docs/signals.md](docs/signals.md)) |
| `nightdrive windows` | The open windows (`--json`); `focus WINDOW` brings one forward (an address or an app), `shot WINDOW` takes a picture of one on screen (never of a window Claude never sees), `open firefox` opens an app or brings it forward, `open https://…` an address |
| `nightdrive files recent` | The newest files in Downloads, Pictures and Documents (`--in downloads`, `--name TEXT`, `--json`); `open PATH` opens one in its default app, `trash PATH…` moves to the trash, `restore NAME…` puts back, `mkdir PATH` makes a folder, `move --into FOLDER PATH…` and `rename PATH NAME` move and rename (never over a file; `move-back` is their undo) and `check PATH…` lists what a send (Claude's Ferry tool) would take. Only in your home folder and nothing hidden; programs and scripts aren't opened. Claude's tools keep also to the folders in Access (docs/claude.md); `folders` lists those it offers |
| `nightdrive topbar adjust` | Top bar icon and text sizes, half a pixel at a time, live |
| `nightdrive topbar date dmy` | The clock's date: `dmy` 19.10., `mdy` 10/19, `iso` 10-19 or `auto` (the region's, Settings › Region, which also sets its time: 2:30 PM in the US); also Launcher › Settings › Top bar › Date format |
| `nightdrive region set fi` | How dates and times are written: `fi`, `se`, `de`, `uk`, `us` or `iso`; `nightdrive region` shows it, `list` lists them (`--json`); also Launcher › Settings › Region |
| `nightdrive apps` | Nightdrive's own apps (Files, Mail, Contacts, Deck, Ferry, Garage, Disk Usage, Notes, Text, Tasks, Calendar) and whether each is installed; `nightdrive apps install garage` installs one, `off` and `on` as for plugins |
| `nightdrive plugins` | Optional parts and whether each is installed and on; `nightdrive plugins install home-assistant` runs one's installer |
| `nightdrive plugins off ferry` | Hides an installed part from the desktop and stops its services, for one that misbehaves (`on` brings it back; also the switch on its page in the Launcher) |
| `nightdrive software search gimp` | Fedora's packages and Flathub's apps, as System › Install › Software finds them; `info dnf ID` (or `flatpak`, `plugin`), `installed` and `plugins` tell more (`--json`). `install dnf ID` or `install flatpak ID` installs one, `remove` removes it, `preview install …` shows first what would change; dnf asks for the password in the system's own dialog |
| `nightdrive plugins add <git-url>` | Adds a plugin from someone else's repo, marked external in the Launcher; `nightdrive update` keeps it up to date, `nightdrive plugins remove ID` deletes it |
| `nightdrive ask "Fix the clock"` | Opens Claude Code in a new terminal with that as its first message, as ⌘⌃Enter does from the Launcher; `--dir DIR`, `--name NAME`, `--model MODEL` (opus unless given), `--effort LEVEL` (medium unless given), `--background` (without taking the keyboard), `--workspace WS` and `--account NAME` (one of `nightdrive claude accounts`; without it, the account of the session it's run from); `--session-id ID` (a new conversation with that id), `--plan` (in plan mode) and `--task N` (it works on task #N of Tasks). Run from a Claude Code session, the new one is grouped beside it in the bottom bar |
| `nightdrive sessions` | Your Claude Code sessions, running and closed, the newest first, as Launcher › Sessions lists them (`--query TEXT`, `--limit N`, `--json`); `sessions resume ID` goes on with one: its window, or a terminal in its folder |
| `nightdrive claude accounts` | Your Claude Code accounts, each a config dir (`--json`); `nightdrive claude usage` the usage limits as JSON (`--account NAME`, `--all`), as the Claude menu shows them |
| `nightdrive mcp access open` | Claude's access, the window of Launcher › Settings › Claude › *Access*: each area's Read, Modify and Delete, `Allow`, `Ask` or `No`. `level strict` (`normal`, `open`) sets them all, `set mail read allow` one, and `nightdrive mcp access` alone shows what applies. `nightdrive mcp install` gives Claude Code the tools, `remove` takes them away |
| `nightdrive welcome` | Opens Welcome to Nightdrive: setting up Tailscale, Mail, Contacts, Deck, Ferry… with Claude (signed in first), each on its own, by hand a step at a time, or from their READMEs (Launcher › System › *Set up Nightdrive*) |

## Keys

⌘ is the Super key: the Windows key on a PC, Command on a Mac. Hyper is Caps Lock: Hyper + a letter opens an app, and
which app is yours to choose (Launcher › Settings › Apps › App shortcuts).

| Keys | Action |
|---|---|
| ⌘ Space | Launcher |
| ⌘ ⌥ Space | Ask Claude: opens or closes its toast at the bottom centre |
| ⌘ Enter | Terminal (in the Launcher with text typed: Ask Claude, as ⌘⌥Enter) |
| ⌘ ⌥ Enter | Ask Claude: what you typed in the Launcher, done with Nightdrive's tools only, its steps and answer in a toast at the bottom centre (Claude Code without text) |
| ⌘ ⌃ Enter | Claude Code in a terminal (with text typed in the Launcher: sends it as the prompt) |
| ⌘ C / ⌘ V / ⌘ X | Copy, paste, cut, in every app |
| ⌘ S | Save |
| ⌘ W | Close (background apps are only hidden) |
| ⌘ Q | Quit |
| ⌘ ⇧ U | Open the closed window again |
| ⌘ ⇧ F | Fullscreen |
| ⌘ ⇧ T | Tile or float the window |
| ⌘ ⌥ − / ⌘ ⌥ + | The window narrower / wider (US keyboard: ⌘ ⌥ =) |
| ⌘ ⇧ J | Split direction (⌘ ⇧ arrows move the window) |
| ⌘ ⇧ G | Window tabs: make the window a group, or break it up (⌘ ⌥ ⇧ arrows: into the group that way, or out; ⌃ ⌥ ⌘ ← / →: its previous / next tab; ⌘ ⇧ + a number and ⌘ ⇧ D move a tab alone, out of its group) |
| ⌥ Tab / ⌥ ⇧ Tab | The app's next / previous window |
| ⌘ 1…0 | Go to a workspace |
| ⌘ ⇧ 1…0 | Move the window there |
| ⌘ D | Drawer: show or hide |
| ⌘ ⇧ D | Put the window in the drawer, or take it back out (a tab alone; back, into its group) |
| ⌘ ⇧ V | Clipboard history |
| ⌘ ⇧ E | Emoji |
| ⌘ ⇧ C | Claude writes, in any app ([Claude writes](#claude-writes)) |
| ⌘ ⌃ C | Ask Claude about the selection, files or a picture ([Ask Claude about this window](#ask-claude-about-this-window)) |
| ⌘ ⇧ S | Screenshot of a region, to the clipboard (Save in the notification keeps a copy); its size in points shows as you drag, so Esc after it just measures |
| ⌘ ⌥ S / ⌘ ⌥ ⇧ S | Screenshot of a window / of the screen |
| ⌘ ⌃ S | The text in a region to the clipboard (OCR, English; other languages: their `tesseract-langpack-<lang>`, and e.g. `eng+fin` in `~/.config/nightdrive/ocr-languages`) |
| Hyper B / F / E / M / P | Browser / Files / Email / Music / 1Password |
| ⌘ ⇧ Space | Walk through the top bar menus with the keyboard |
| ⌘ Esc | Notifications |
| F5 / Fn / Insert | Dictation, held: F5 or Fn on a Mac, Insert on a PC ([another key](docs/dictation.md)) |
| ⌘ ⌥ + dictation key | Dictate to Ask Claude: sent as you let go, a small card shows the answer ([Claude](docs/claude.md)) |
| ⌘ ⇧ K | All shortcuts (also in the Launcher under *Keybindings*) |

The full list is in [`config/hypr/SHORTCUTS.md`](config/hypr/SHORTCUTS.md).

### Keys in every app

Nightdrive's own apps (Mail, Files, Notes, Tasks, Inbox, Recorder, Deck, Contacts, Calendar…) share their keys, so one
learnt in one works in the next. `?` shows an app's own.

| Keys | Action |
|---|---|
| `j` `k`, ↑ ↓ | Move in a list |
| `l` `o` ⏎ / `h` ← | Open / back (from the list to the sidebar) |
| `gg` `G`, Home End | First, last |
| `1`–`9` | The sidebar's rows |
| `/` ⌘F | Search |
| `s` | Select and go on to the next; ⇧↑ ⇧↓ on the way, ⌘A all, `Esc` lets go |
| `c` `x` `v` | Copy, cut, paste (or move there), as ⌘C ⌘X ⌘V; `p` pastes too |
| `n` `r` `d` | New, rename, delete (F2 renames, Delete deletes) |
| ⌘⇧N | New folder (Files, Notes, Mail; a project in Tasks) |
| ⌘Z | Undo |
| `Esc` | Close or go back |
| `?` ⌘Q | The app's keys; quit |

The exceptions: in Mail `r` replies; Files opens a new window with ⌘N; `p` plays where nothing can be pasted
(Deck, Recorder, Inbox, Files' big preview; in the last three ← → go back and on in a sound, in Inbox to the one before or after,
and in Deck to the track before or after); ⏎ writes a new line in Notes and Story while writing, does the task on a task's
page in Tasks, saves in Recorder while it records, closes or saves an event in Calendar and restores a snapshot in Garage;
in Deck `n` goes to what plays, `r` picks an album and `o` where the sound plays; Calendar's `h` `j` `k` `l` and ← → move
in its grid (on an event `j` joins its meeting), ← → ↑ ↓ move a screen in Displays, and ← → `h` `l` go between Read,
Modify and Delete in Claude access; in Garage `s` starts or stops a machine; in Story `s` opens the story's menu, `c` goes
to Claude and Esc from the tree into the text; in Ask Claude's own window ⏎ sends and, on Claude's card in it, allows,
and Esc denies; in Today `r` asks Claude's suggestions again, and ← → `h` `l` go between Overview's cards (⏎ `o` open). Where
`s` selects, what it did moved to `S`: Files sorts, Tasks starts a Project Manager, Inbox goes to a message's session.

## Make it yours

- **Machine settings.** The installer writes the machine's own into `config/hypr/local.lua`: the display scale and the
  keyboard layout, which the login screen uses too. A scale or refresh rate picked in Launcher › Settings › Display wins
  over it. The defaults at the top of [`config/hypr/hyprland.lua`](config/hypr/hyprland.lua) are a MacBook's (scale 2,
  Finnish Mac keyboard).
- **X11 apps** (REAPER, Steam, Discord) draw at the screen's full resolution, so they are sharp but small on a scaled
  screen: turn up the app's own scale or zoom in its settings. Steam gets the main display's scale by itself
  (`STEAM_FORCE_DESKTOPUI_SCALING`, read as it starts; a new scale reaches the launcher's Steam at the next login):
  `STEAM_SCALE = 1.5` in `local.lua` picks another, `STEAM_SCALE = false` leaves it to you.
- **Per-machine overrides** go to `config/hypr/local.lua`, which git ignores.
- **HDR** stays off: a fullscreen HDR video doesn't switch the screen to HDR, as that washed out the colours on screens
  and drivers without it. Where HDR works, `hl.config({ render = { cm_auto_hdr = 1 } })` in `local.lua` turns it on.
- **Keybindings** are in [`config/hypr/bindings.lua`](config/hypr/bindings.lua), a plugin's in its own folder. Apps
  open with Hyper (Caps Lock, `MOD3`) + a letter, chosen in the Launcher (Settings › Apps › App shortcuts); a Hyper key
  bound in `local.lua` (`hl.bind("MOD3 + D", …)`) is a default that a choice there replaces.
- **Optional parts** (recommended apps, ready-made web apps, plugins): a one-line part, such as a web app or an app from
  dnf or Flathub, is a line in [`plugins.txt`](plugins.txt), with its keybinding in `bindings.lua`'s `optional` list and
  SHORTCUTS.md (with an `{id}` tag). A part with files of its own (a top bar module and menu, keys, a service, commands)
  is a folder in [`plugins/`](plugins), like [`plugins/ferry`](plugins/ferry). [`plugins/README.md`](plugins/README.md)
  explains how to make one, with a small example to copy. A plugin of your own can live in its own repo, with the
  folder's files at its top: `nightdrive plugins add <git-url>` clones it.
- **Background apps**: apps that ⌘W should only hide are in
  [`config/hypr/background-apps`](config/hypr/background-apps).
- **Reopened terminals**: the programs that ⌘⇧U starts again in a closed terminal (editors and the like) are in
  [`config/hypr/reopen-commands`](config/hypr/reopen-commands).
- **Launcher apps**: only the apps in [`config/fuzzel/apps-allow.txt`](config/fuzzel/apps-allow.txt) are listed. Search finds
  the rest. An app whose program isn't installed (its `TryExec`, or else its `Exec`) is left out, even if its `.desktop`
  file remains.
- **Private additions**: some things don't belong in a public repo, like work tools or a personal dashboard. You can keep them in
  your own private repo and link them into git-ignored *local* slots. Nightdrive loads them when they exist:

  | Slot | What you can add there |
  |---|---|
  | `config/hypr/local.d/*.lua` | autostart entries, window rules, keybindings |
  | `config/hypr/background-apps.local`, `reopen-commands.local`, `SHORTCUTS.local.md` | more background apps, more programs ⌘⇧U starts again, your own entries in the shortcut list |
  | `config/quickshell/local/` | `<Name>Menu.qml` bar menus, `LauncherExtension.qml` for your own Launcher levels, and `trials`: a line per feature on trial to show (`font`: Launcher › Settings › Theme › Font) |
  | `config/fuzzel/apps-allow.local.txt` | more apps shown in the Launcher |
  | `config/kitty/local.conf`, `config/ghostty/local.ghostty`, `config/alacritty/local.toml`, `config/foot/local.ini` | your own kitty, Ghostty, Alacritty and foot settings (font, size, keys), over Nightdrive's |
  | `config/firefox/user.local.js` | your own Firefox prefs (`user_pref(…)`, e.g. the Browser Toolbox), after Nightdrive's; written into the profile by `nightdrive update` |
  | `config/topbar/local.modules.jsonc`, `status.local`, `local.adjust.conf` | your own bar modules (at the left end of the icons), their status and icon sizes |

## How it fits together

- **Quickshell** draws the top bar and its menus. The modules are listed in `config/topbar/modules.jsonc`. Each one gets its
  state from `config/topbar/scripts/status <name>` (an icon name, a text and a class), and a click opens `<Name>Menu.qml`
  under it. Icons are SVGs: Lucide by name, or `pack:name` from any [Iconify](https://icon-sets.iconify.design) set (fetched
  once). Sizes are in `config/topbar/adjust.conf`.
  Quickshell reloads when one of its files is saved, and a short popup says so ("The top bar reloaded", "restarted", or
  "didn't reload" with the error), so it doesn't go unnoticed. If it crashes, it starts again by itself and says so; after
  three crashes in two minutes it stays off: `nightdrive restart` starts it.
- The menus use ordinary command-line tools such as `wpctl`, `nmcli`, `bluetoothctl`, `upower`, `tailscale`, `cliphist` and `dnf`.
  There are no daemons of their own.
- The theme script (`config/hypr/scripts/theme`) derives every shade from one colour. It writes a small file for Quickshell,
  hyprlock and GTK (`config/gtk-*/gtk.css` imports it), then reloads them.
- Deck writes its playing state to a small JSON file. The bar, the music menu and the Launcher read that file.

## Good to know

- **Known issues** that have a workaround but no fix in Nightdrive yet are listed in [docs/known-issues.md](docs/known-issues.md),
  each with its own issue labelled `known issue`.
- **A background service that keeps failing tells you.** Mail's, Calendar's and Contacts' syncs, the reminders, due
  tasks and the update check run on timers, out of sight: when one fails 3 times in a row, a notification says which,
  with its last error and **Show the log** (`journalctl --user -u UNIT`), at most once a day per service. A sync
  doesn't count a failure while you're offline, and waits until it has failed for 2 hours.
- **Hyprland comes from Nightdrive's own COPR.** Fedora's own repositories have no Hyprland, so on every machine the
  installer takes the Hyprland packages from [`@nightdrive/nightdrive`](https://copr.fedorainfracloud.org/coprs/g/nightdrive/nightdrive/)
  (aarch64 and x86_64; specs in [nightdrive-packages](https://github.com/nightdrive-sh/nightdrive-packages)) and limits
  that repository to them. Its signing key is checked by fingerprint before dnf trusts it (`nightdrive update` asks
  for sudo once to set this up on an existing install). Ghostty comes from there too, VNC Display's wayvnc
  (Fedora 44's is too old), and Quickshell, which the top bar runs on (Fedora 44's crashes on Hyprland 0.57).
- **More inotify instances.** The installer (and `nightdrive update`) sets `fs.inotify.max_user_instances` to 1024
  in `/etc/sysctl.d/60-nightdrive-inotify.conf`: Fedora's 128 runs out with the top bar, a few windows and terminals,
  and the next program then fails to start with "Too many open files". A higher value of your own still wins.
- **The Claude menu** reads your plan's limits with Claude Code's own sign-in, so Claude Code must have been run once.
- **Claude Code's sign-in ends** after a while. In its last days Claude writes, Ask Claude, Mail and Translate notice
  it and give a notification with the dates, once a day per account: **Sign in** opens a terminal with
  `claude auth login` on that account. After the dates, they stop working until you sign in.
- **Claude writes (⌘⇧C)** sends the selected text (or what you type in its card), and the window's class and title, to
  Anthropic through Claude Code, and only when you press the key. Claude has no tools there, not even your MCP servers
  or claude.ai connectors, and nothing is saved as a session. Its text goes in only after you've seen it, the clipboard
  gets its own content back, and the text isn't kept in the clipboard history.
- **Claude and your desktop.** With Nightdrive's tools on in Claude Code (Launcher › Settings › Claude › *Access*, or
  `nightdrive mcp install`), any Claude Code session can use your desktop as far as Access allows. Each area (Mail,
  Appearance…) has Read, Modify and Delete, each *Allow*, *Ask* (Nightdrive's own card asks you each time) or *No* (not
  there for Claude at all). *Strict* gives only Nightdrive's docs and status; *Normal* asks before reading what is
  private (mail, contacts, calendar, notes, recordings, notifications, the screen) and before deleting; *Open* allows the
  rest.
  Sending, installing and devices always ask; passwords are never there. What each area gives, and how to turn it off:
  [docs/claude.md](docs/claude.md).
- **No credentials are stored in this repo.** Tokens stay with each app (Deck, Claude Code) or in 1Password.

## Want to participate?

Nightdrive is work in progress, and help of almost any kind moves it forward:

- **Try it on your machine.** It's used daily on a MacBook Pro 14″ (M2 Max) and tested on a PC and in virtual machines.
  A report from your PC (NVIDIA, AMD or Intel graphics) or Apple Silicon Mac is valuable (in Discussions), whether
  everything worked or something broke.
- **Ask or share in [Discussions](https://github.com/nightdrive-sh/nightdrive/discussions):** questions, ideas, how it runs
  on your machine, or a screenshot of your setup.
- **Open an [issue](https://github.com/nightdrive-sh/nightdrive/issues)** for a bug or a rough edge. A screenshot or the output
  of the failing command helps a lot.
- **Send a pull request.** Keep it small and in the spirit of the rest: plain files, comments that explain *why*, and nothing
  personal (that goes in the git-ignored local slots, see [Make it yours](#make-it-yours)). [`AGENTS.md`](AGENTS.md) has the
  working notes, handy for people and coding agents alike. Not running Nightdrive yourself? `nightdrive sandbox` runs the
  desktop in a headless container on Linux with Podman and a GPU, for checks and screenshots ([docs/sandbox.md](docs/sandbox.md)).
- **Wallpaper artists welcome.** There's only so much time, and wallpapers are where I'd most love a hand. The ones in Nightdrive
  were made with ChatGPT image generation for now, and I'd much rather ship art by real artists. If you make synthwave
  art, or know someone who does, and would like to see it on Nightdrive desktops, say hello in
  [Discussions](https://github.com/nightdrive-sh/nightdrive/discussions).

## Credits

Inspired by [Omarchy](https://omarchy.org). Built on [Hyprland](https://hypr.land) and [Quickshell](https://quickshell.org), on top of the [Asahi Linux](https://asahilinux.org) team's work. The colours start
from the [Tokyo Night](https://github.com/enkia/tokyo-night-vscode-theme) palette, and the icons are [Lucide](https://lucide.dev) (ISC).
The wallpapers were made with ChatGPT image generation for now (artists welcome, see [Want to participate?](#want-to-participate)).

## License

[MIT](LICENSE). The bundled Lucide icon font and icons are ISC-licensed.
