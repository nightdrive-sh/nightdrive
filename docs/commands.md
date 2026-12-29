# The nightdrive command

`nightdrive` reaches the settings and the desktop from a terminal. This page has what its own list leaves out;
`nightdrive` alone lists every command. Most that print something take `--json`, for scripts.

## Updating and the system

| Command | What it does |
|---|---|
| `nightdrive update` | Updates Nightdrive and the system; `update check` only looks for changes, and for system files (in /etc) that differ from the repo's; `update status [--json]` lists what waits (Nightdrive's changes, dnf's packages, Flatpak updates) and whether to restart |
| `nightdrive channel` | The update channel; `channel dev` or `channel stable` switches |
| `nightdrive doctor` | What is wrong and how to put it right: links, services, the programs that run with the session, `~/.local/bin` in its PATH, Hyprland and Quickshell errors, the signal bus, packages, the Hub, the backup, disk space, the update channel. `--fix` offers the safe fixes, asking about each; exits with 1 when something is wrong. Also Launcher › System › *Check for problems* |
| `nightdrive version` | The release you have, and the channel |
| `nightdrive restart` | Restarts the top bar, menus and notifications |
| `nightdrive minimal --dry-run` | What turning an install on Fedora KDE into Fedora Minimal would remove ([how](install.md#from-fedora-kde-to-minimal)) |
| `nightdrive backup` | Backs this computer up with restic, its state, the backups kept, a file's earlier versions (`versions`, `fetch`), restore ([Backup](backup.md); also Settings › Backup) |
| `nightdrive hub` | Your apps' files on your other computers ([Hub](hub.md)) |
| `nightdrive companion` | Your sessions and dictation on a phone or tablet ([Companion](companion.md)) |
| `nightdrive welcome` | Opens Welcome to Nightdrive, as Launcher › System › *Set up Nightdrive* |

## The look

| Command | What it does |
|---|---|
| `nightdrive theme color teal` | The theme colour: violet, blue, teal, green, amber, rose or graphite |
| `nightdrive theme set background '#181722'` | One setting of the look, as the Theme Editor (Launcher › Settings › Theme); `theme look` lists them, `default` as the value puts one back |
| `nightdrive theme save "My theme"` | Saves the colour and the look as a theme of your own; `theme themes` lists them, `use ID` switches, `delete ID` removes one, `reset` goes back to Default |
| `nightdrive theme font "DM Sans"` | The font of the menus, the Launcher and the apps: an installed family (`fc-list : family`); `default` goes back to Inter |
| `nightdrive wallpaper set IMAGE` | The wallpaper. An image from elsewhere (Downloads) is copied to your own backgrounds first; `wallpaper current` prints it |
| `nightdrive bar-style opacity 80` | The top bar's opacity; also `icons`, `icon-opacity` and `highlight` |
| `nightdrive topbar adjust` | The top bar's icon and text sizes, half a pixel at a time, live; kept in `~/.config/topbar/local.adjust.conf`, so updates still come |
| `nightdrive topbar date dmy` | The clock's date: `dmy` 19.10., `mdy` 10/19, `iso` 10-19, or `auto` for the region's |
| `nightdrive region set fi` | How dates and times are written: `fi`, `se`, `de`, `uk`, `us` or `iso` ([Region](desktop.md#region)) |
| `nightdrive appearance` | The wallpaper, theme, night light and the top bar's look now, as JSON |
| `nightdrive sync` | The shared settings the same on every machine, through the Hub ([sync](sync.md)): `sync join [--name NAME] [--reinstalled]` once per machine, then `sync` (`--dry-run`, `--keep here\|there`), `sync status` (`--json`), `--no-programs` |
| `nightdrive sync programs` | The programs synced to every machine ([sync](sync.md#programs)) and their state here (`--json`); `programs install` installs the missing ones after asking (`--yes`), `programs skip SRC ID` never installs one here (`unskip` again), `add`/`forget SRC ID` put one on the list or take it off (it stays installed) |
| `settings sound` | The [Settings](settings.md) window at a page or a setting; `settings list` has their names |
| `nightdrive settings get bar` | The shared settings ([sync](sync.md)): an area's values on this machine as JSON, or `get AREA KEY` one value; `set AREA KEY=VALUE…` changes keys (`KEY=` unsets one), `path` prints the folder |
| `nightdrive settings override bar opacity=80` | A value for this machine only, over the shared one ([sync](sync.md#this-machines-own-values)): without `=VALUE` it keeps the one it has now; `share AREA KEY…` takes it back, `overrides` lists them, `machine` prints this machine's name |

`theme color` changes aerc's colours too, if you use it, unless you picked a styleset of your own. The Launcher has a
Font page only with `font` in the local slot `trials` ([Private additions](make-it-yours.md#private-additions)).

## Screens, sound and power

| Command | What it does |
|---|---|
| `nightdrive display list` | Each screen's even scales; `display scale eDP-1 2` sets one, `display mode eDP-1 2560x1440` the resolution, `auto` for either the default |
| `nightdrive displays` | Arrange displays in Settings ([Displays](top-bar.md#displays)); `select OUTPUT` picks that screen |
| `nightdrive arrange` | Where the screens are; `arrange side DP-1 left HDMI-A-1` puts one beside another, `main DP-1` makes it the main display, `away HEADLESS-IPHONE` puts a phone out of reach, `reset` goes back to Hyprland's own places |
| `nightdrive brightness 60` | The screen's brightness in percent; without a number, prints it |
| `nightdrive nightlight on` | Night light's warm tint: `on`, `off` or `toggle` |
| `nightdrive sound` | Volume and outputs as JSON; `sound volume 40` sets the volume (`--mute on`), `sound output NAME` the output |
| `nightdrive battery`, `nightdrive bluetooth` | The battery's charge, time left and health, and `weak_charger` when it drains though plugged in; the Bluetooth devices, with their battery in percent or, for one that knows only steps, `battery_step` (JSON); `bluetooth power on`/`off`, `bluetooth connect`/`disconnect DEVICE` (a paired one, by name or MAC) |
| `nightdrive low-power on` | Low Power Mode: `on`, `off`, `toggle` or `status`; `suggest off` stops the 10 % warning offering it |
| `nightdrive game-mode playing` | [Game Mode](desktop.md#games): `playing` (while a game runs), `on` (always), `off`, `toggle` or `status` |
| `nightdrive power sleep` | `sleep`, `lock`, `logout`, `restart` or `shutdown`, asking your rules first ([Signals](signals.md)). While a program holds the computer on (after a kernel update, an NVIDIA driver being built), `restart` and `shutdown` say so instead; `--anyway` goes past it with your password |
| `nightdrive clean` | Locks the keyboard and touchpad for 15 seconds, to clean them |

- **`--keep`** at the end of a `display` or `network` change shows a card that asks whether to keep it. Without an answer
  it goes back in 20 seconds.
- **`brightness 0`** turns the laptop's screen dark. Brightness up, the slider or another percent lights it, and so does
  any key when it is the only screen.
- A rule may hold or cancel `low-power`, `game-mode` and Do Not Disturb ([Signals](signals.md)).

## Network and printers

| Command | What it does |
|---|---|
| `nightdrive network` | Wi-Fi and the network as JSON, with whether the internet answers; `network wifi off` (or `all`) turns it off, `on` again; `network connect SSID` joins a saved or open network (`--password`: read from stdin; `--keep` asks whether to keep it); `network wifi reset` starts a Wi-Fi chip that stopped answering again |
| `nightdrive printers` | The printers on this network: state, toner or ink left, two-sided and colour, the default |
| `nightdrive printers print FILE` | Prints a PDF, an image, text or an Office document (with LibreOffice): `--printer NAME`, `--copies N`, `--duplex`, `--pages 1-3,5` |
| `nightdrive printers jobs` | What is waiting, `--completed` what is done; `printers cancel ID` (or `--all`) cancels |
| `nightdrive printers default NAME` | Sets the default and remembers it for this Wi-Fi |
| `nightdrive printers testpage` | Prints CUPS's test page |
| `nightdrive connect NAME` | Another computer's desktop in a window here, over ssh, on a screen as large as the window; `--output SCREEN` (or `own`, the focused one) shows its own screen instead. `--scale auto\|N`: how large its apps are (remembered per computer). Closing the window ends it on both computers. `--wake` wakes a computer that is off without asking, `--stats` says each second how fast the picture is |
| `nightdrive connect` | Your computers in Tailscale and which are on, Nightdrive's desktops first (`--json`) |
| `nightdrive connect close NAME` | Closes NAME's screen window here, ending the share on both computers (✕ on it in Tailscale's menu, Close in the Launcher) |
| `nightdrive connect viewers` | Who is looking at this computer's screen from another now (`--json`); `connect stop [ID]` ends it, every one without ID |
| `nightdrive wake learn NAME` | While NAME is on: reads over ssh its wired card and network and says how to turn Wake-on-LAN on if it is off. `--via HOST` adds a helper for waking it from away |
| `nightdrive wake NAME` | Starts NAME: the magic packet from here on its network, else through the helper; waits until its ssh answers (`--timeout S`, `--no-wait`, `--json`). `wake list`, `wake forget NAME` |

A printer is named as `printers` lists it, as print dialogs show it, or by its UUID ([Printing](printing.md)).

NAME in `wake` is the name `ssh NAME` reaches the machine by (its Tailscale name, a `Host` in `~/.ssh/config`), with a key
so ssh asks nothing. A helper is any Linux on that network that is always on and has `python3` (Home Assistant with its
SSH add-on, a NAS): `learn` checks that it sees the machine's card. Waking works through the wired card only, with
Wake-on-LAN on in the machine's firmware too; learned machines are kept in `~/.config/nightdrive/wake.json`.

`connect` needs the same: NAME as ssh reaches it, with a key. Someone has to be logged in to its desktop, and a locked
one shows its lock screen. Nothing listens on the network: the screen goes through ssh, and ends when the window closes,
Ctrl+C is pressed, the network drops or either computer sleeps.

The window has a screen of its own on the other computer, made while you look: as large as the window (it follows when
you resize it) and at this screen's scale, so the apps there lay themselves out for it. The workspace shown on its
focused screen moves there, and so does any you choose while looking (a number in its top bar, ⌘Tab); its sessions bar
and notifications show there too. They all go back when the window closes. The computer's own screens don't change;
the one the workspace came from shows another. Someone at the computer shares the pointer and keyboard with you: their
mouse gets out over your screen's left edge, and *Stop* in their top bar's menu ends it.

Rest the pointer on the middle of the window's top edge for a bar that makes the apps smaller or larger (− +, as
display scales here) or goes back to Auto; the choice is kept for that computer, and `--scale` gives one at the start.
`--output own` (or a screen's name) shows its own screen as it is instead, turned on if it is off: panned by moving the
pointer to an edge when larger than the window, and *Fit* in the bar (`--scale fit`) shows all of it. So it is also when
its Hyprland can't make a screen, and with TigerVNC's viewer.

While the pointer is over the window the ⌘ keys go to the other computer, as over a VM's window;
moving the pointer away gives them back. A computer has one window: connecting to it again brings
that one forward, and the ✕ on it in Tailscale's menu (or `connect close NAME`) ends it. The keys that move between windows always stay here: ⌘ + a number or an arrow (with ⇧ too), ⌘⇧F (full
screen), ⌘⇧T, ⌘⌥− / ⌘⌥+ and dragging with ⌘. The other computer needs wayvnc
(`nightdrive update` installs it).

The picture comes exact, packed so that only what is new in it costs anything. A video or a photo doesn't pack: while it
moves it comes as JPEG, as sharp as the network carries in time, and exact again a moment after it stops. If the picture
lags, `--stats` tells where: *unpacked* is a picture's way over the network and through this computer,
*answered* the time from a key or click to the next picture, the other computer's own work included.

A computer that is off but learned by `wake` is woken first, when you say yes. Tailscale's menu (*Screens*, at its top) and the Launcher (*Connect to NAME*) offer it for the computers known to run Nightdrive's
desktop: those in [`nightdrive sync`](sync.md), and any `connect` has reached once (servers are never asked). While a
computer's screen is looked at, its top bar has the orange screen icon, and yours has the icon with the arrow coming in
while another's screen is open here (both ways at once: orange, the arrow both ways). Its menu, *Shared screens*, lists
the ones open here under *Viewing* (a click brings the window forward, ✕ closes it) and who looks at yours under *Sharing
this screen* (a click stops it); `connect viewing` and `connect viewers` list the same, and
`connect show NAME` brings its window forward.

## Reminders, notifications and rules

| Command | What it does |
|---|---|
| `nightdrive remind 15 "Tea"` | A reminder in minutes, at a time, on waking, at login or at a location ([Reminders](reminders.md#reminders)) |
| `nightdrive schedule 14:45 "make"` | A command, or a message to Claude, at the same times ([Scheduled commands](reminders.md#scheduled-commands)) |
| `nightdrive followup add --every 1h -- "…"` | Claude follows something up in the background, once or until it is done ([Claude follows up](claude.md#claude-follows-up)) |
| `nightdrive places add work` | Names the Wi-Fi network you're on; `centre home LAT LON` gives a location its circle for your phone, `notice home iphone` has a computer that stays there notice it ([Locations](reminders.md#locations)) |
| `nightdrive notifications` | The latest ones (`--limit N`); `dnd on` and `off` is Do Not Disturb, `send "Title" "Text"` shows one (`--app NAME`; `--phone`: on your phone too), `remove TAG` takes it away |
| `nightdrive signals watch` | Nightdrive's events in one stream, as they come ([Signals](signals.md#commands)) |
| `nightdrive rules add` | Does something when an event comes ([Rules](signals.md#rules)); `rules hub ID on` runs it on the Hub ([On the Hub](signals.md#on-the-hub)) |
| `nightdrive alarm "Text"` | An alarm that sounds until acknowledged |
| `nightdrive inbox` | Messages to look at later ([Inbox](inbox.md#the-command)) |

## Windows, files and screenshots

| Command | What it does |
|---|---|
| `nightdrive windows` | The open windows; `focus WINDOW` brings one forward (an address or an app), `shot WINDOW` takes its picture, `open firefox` opens an app or brings it forward, `open https://…` an address |
| `nightdrive screenshot region` | `region` (drag it, or click a window, or right-click for the display), `window` or `full` (every display): saved and copied; `clip`, `winclip` or `fullclip`: only copied; `text`: a region's text to the clipboard (OCR) |
| `nightdrive screenshot save AREA` | Claude's screenshot into Screenshots: `screen`, a display's name or `pick` (`--json`); none with a window Claude never sees in it. `unsave PATH --sha SHA` is its Undo |
| `nightdrive screen-record toggle` | Records `region`, `window` or `screen` as an MP4 in Videos; again, or `stop`, ends it. `start AREA`, `stop` and `last` with `--json` are Claude's: `screen`, a display's name or `pick`, for at most `--limit` seconds (600) |
| `nightdrive clipboard copy` | Claude's copy: stdin's text to the clipboard, what was there kept for `restore KEY --if SHA`, its Undo (never a password manager's copy) |
| `nightdrive files recent` | The newest files in Downloads, Pictures and Documents (`--in downloads`, `--name TEXT`) |
| `nightdrive files open PATH` | Opens one in its default app; `trash PATH…` and `restore NAME…`, `mkdir PATH`, `move --into FOLDER PATH…`, `rename PATH NAME` and `move-back`, which undoes a move or a rename |
| `nightdrive files folders` | The folders offered to Claude in Access; `files check PATH…` lists what a send would take |
| `nightdrive defaults` | The default apps; `defaults set pdf org.gnome.Papers` sets one |
| `nightdrive terminal` | Opens the terminal chosen in Default apps (`--dir DIR`, `-- COMMAND`; `--wait` keeps the window until Enter and says whether the command failed) |
| `nightdrive snippets` | Your text snippets: `list`, `set`, `remove` |

`files` works only in your home folder and with nothing hidden. It never moves over a file, and opens no programs or
scripts. `windows shot` takes no picture of a window Claude never sees ([What Claude never
gets](claude.md#what-claude-never-gets)).

## Apps, plugins and software

| Command | What it does |
|---|---|
| `nightdrive apps` | Nightdrive's own apps and whether each is installed; `apps install garage` installs one, or several |
| `nightdrive plugins` | The optional parts; `plugins install home-assistant` runs one's installer. Several at once (`plugins install photos podcasts forge`) install in that order, sudo asked once (again where you have plugins from elsewhere): one that fails doesn't stop the rest, and the end lists what came and what didn't (exit 1) |
| `nightdrive plugins off ferry` | Hides an installed part and stops its services, for one that misbehaves; `on` brings it back (`apps off` too). On every machine that syncs its settings; `--here` on this one only |
| `nightdrive plugins add GIT-URL` | Adds a plugin from someone else's repo, marked external, after asking (`--yes`); none of its code runs until `plugins install`; `nightdrive update` keeps it up to date, `plugins remove ID` deletes it |
| `nightdrive software search gimp` | Fedora's packages and Flathub's apps; `info dnf ID` (or `flatpak`, `plugin`), `installed` and `plugins` tell more |
| `nightdrive software install dnf ID` | Installs one (or `flatpak ID`), `remove` removes it, `preview install …` shows first what would change. dnf asks for the password in the system's own dialog |
| `nightdrive chat` | [Chat](../plugins/chat/README.md), a prototype not offered yet: the window (`chat open NETWORK TARGET`, `restart`, `log`) |
| `viewer FILE.pdf…` | Opens each PDF in a window of its own in [Viewer](../plugins/viewer/README.md) (one open already comes forward); `viewer install` makes it the PDF app unless you chose one |
| `photos cloud` | [Photos Cloud](../plugins/photos/README.md#photos-cloud): the photo library's copy in an rclone remote; `storage-box USER`, `setup REMOTE`, `auto on\|off`, `upload` (`--changed` once you have looked at the many that changed at once), `verify`, `rebuild`, `show`, `forget` a photo that is lost; `refresh` and `leave` where another computer writes it; `free on --limit 200GB` leaves the oldest originals only there, and `fetch` and `keep` bring them back; all with `--json` |
| `photos icloud` | [Photos from iCloud](../plugins/photos/README.md#photos-from-icloud): `signin`, `setup --since DATE` (or `--all`), `fetch` (`--dry-run` only lists), `auto on\|off`, `every 15\|30\|60` (minutes), `start` and `stop` in the background, `show`, `signout`; all but `show` with `--json` |
| `nightdrive games` | Your games, Steam's too (`--all` adds those you own but haven't installed); `games launch ID` starts one, or switches to it when it runs, `games properties ID` opens its settings in Steam |
| `nightdrive games big-picture` | Steam's [Big Picture](../plugins/games/README.md#big-picture) on a workspace of its own; `off` closes it, `toggle`, `status` (`--json`) |
| `nightdrive games settings GAME` | A Steam game's [settings](../plugins/games/README.md#a-games-settings): `proton=NAME`, `fps=60`, `mangohud=on`, `options=TEXT` change them, `default` or `off` takes one away, `reset` all of them (`--json`) |
| `nightdrive games check` | Which of your Steam games work on this computer ([Games](../plugins/games/README.md#does-it-work-here)): the last results (`--json`). `--all` checks every installed one, `check GAME` those you name: each opens for a moment and closes |

## Claude

| Command | What it does |
|---|---|
| `nightdrive ask "Fix the clock"` | Opens Claude Code in a new terminal with that as its first message ([options](#options-of-ask)) |
| `nightdrive sessions` | Your Claude Code sessions, running and closed, the newest first (`--query TEXT`, `--limit N`); `sessions resume ID` goes on with one |
| `nightdrive claude accounts` | Your Claude Code accounts ([Two Claude accounts](sessions.md#two-claude-accounts)); `off NAME` turns one off for now, `on NAME` back ([Turning an account off](sessions.md#turning-an-account-off)) |
| `nightdrive claude usage` | The usage limits as JSON (`--account NAME`, `--all`) |
| `nightdrive mcp install`, `nightdrive mcp remove` | Gives Claude Code Nightdrive's tools, or takes them away; `mcp status` tells whether they're on. In the account it runs in (`CLAUDE_CONFIG_DIR`); remove only there |
| `nightdrive mcp access` | What Claude may use; `open` opens the window, `level strict` (`normal`, `open`) sets every area, `set mail read allow` one ([Access](claude.md#settings--claude--access)) |
| `nightdrive dictation` | The microphones and what plays while you dictate ([Dictation](dictation.md)) |

### Options of `ask`

| Option | |
|---|---|
| `--dir DIR`, `--name NAME` | Its folder, and its name in the bottom bar |
| `--model MODEL`, `--effort LEVEL` | opus and medium unless given |
| `--plan` | Starts in plan mode |
| `--background`, `--workspace WS` | Without taking the keyboard; on that workspace |
| `--account NAME` | One of `claude accounts`; without it, the account of the session it's run from |
| `--task N` | It works on task #N of Tasks |
| `--session-id ID` | A new conversation with that id |

Run from a Claude Code session, the new one is grouped beside it in the bottom bar.

## For work on Nightdrive itself

`sandbox` runs the desktop in a headless container ([The sandbox](sandbox.md)); `sandbox soak` takes it through hours of
sleeps, restarts and cut networks and reports what broke ([The soak](sandbox.md#the-soak)). `plugin check` checks a plugin against
the rules ([Making a plugin](../plugins/README.md)).

`demo [NAME]` opens a web demo from `docs/demos` in the browser, a look or motion drawn on the desk to agree on before
it is built ([Demos](demos/README.md)); without a name it lists them.

`gpu` shows whose turn it is on an Apple Silicon Mac's GPU, and `gpu run -- CMD` runs a heavy program in a turn of its own;
`gpu log` tells who had the last ones, how they ended, and what was on the GPU when it timed out
([The GPU's turn](sandbox.md#the-gpus-turn)).

`bench [ITEM…]` times how fast everything opens, to its first frame: each app (cold: the first start in a new home;
warm: the next ones), the shell, the launcher and the menus. `bench --list` has the items, `apps` and `desktop` name
all of either.

- It prints the median, the spread and the change since the last run on this machine, kept in
  `~/.local/state/nightdrive/bench.json` (`--no-save` leaves it as it was). All of it takes about 10 minutes;
  `--rounds N` and `--cold N` set the starts of each.
- Run it on an idle machine: a game or a build in the background makes the times worthless.
- Over ssh it measures on the desktop you have running there, which must be unlocked with its screen on; if it can't, it
  says why in a line.
- The apps open out of sight in a throwaway home, so without your data, and the rest in a sandbox. `--desk` measures the
  shell, the launcher and the menus on your desktop itself, without Podman: it restarts the shell and opens them there,
  so leave the keyboard alone meanwhile.
- `bench --budget [APP…]` checks what loading each app costs (processor time, against the smallest app on the kit)
  against `config/hypr/scripts/bench-budget.json`, and exits 1 for one over it. CI runs it for every app and `verify`
  for the changed ones. `--set-budget` writes the present costs, and 30 %, as the budgets.
