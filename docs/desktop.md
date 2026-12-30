# The desktop, day to day

Small things about windows, apps and the computer that are worth knowing. The top bar's menus, displays and notifications
are in [The top bar](top-bar.md).

## Windows

- **Closed by mistake?** ⌘⇧U opens the window you closed with ⌘W again, in the same place. A terminal comes back in the
  same folder, with Claude Code in the same conversation. Press again for the one before it.
- **Background apps**: ⌘W only hides chat apps and the music player, so they keep running. Their shortcut brings them
  straight back, as does a click on their notification, and ⌘Q quits them. A new message doesn't pop them up on its own.
  Settings › Apps › In the background picks which apps (a web app, say), Nightdrive's own list too.
- **Back and forward with two fingers**: in Nightdrive's apps a swipe sideways on the touchpad goes back (to the left)
  and, where the app remembers it, forward (to the right). An arrow at the window's edge shows when to let
  go. Reader's pages and Photos' pictures turn with the same swipe instead.
- **A fullscreen window** (a game) isn't closed by a stray key: ⌘W or ⌘Q asks you to press it again within 2 seconds.
- **Tabs**: ⌘⇧G makes a window a group. Hiding, closing or moving a tab takes only that tab; the rest stay.
- **The drawer**: ⌘⇧D puts the window in it, and in the drawer sends it back to the workspace and place it came from. A
  tab goes alone, and back on its workspace it joins its group again.

## Default apps

Settings › Apps › Default apps (or `nightdrive defaults`) picks what opens links, mail, folders, text, code,
images, video, music, PDFs, calendar files and map (`geo:`) links, and which terminal ⌘Enter opens: kitty, Ghostty, foot, Alacritty or
WezTerm. Hyper B, F and E open the browser, Files and Email you chose.

- **Text files** (.txt, .csv, .json) open in Nightdrive's Text until you choose another editor, and so does code until
  you choose a code editor.
- **A link from another app** opens in a new window, not as a tab. Settings › Apps › Firefox changes it for Firefox;
  Brave, Chromium and Chrome always do it.
- **PDFs** open in the browser you chose until you choose a PDF app (or install a reader that takes them).
- **A document no installed app opens** (an .xlsx, an .epub) says so, with an app to install where one is known.
- **The terminal** opens in `~/Projects`. Ctrl+click there opens a link, or a path in the output: a file in the
  code editor at its line.
- **The shell**: Ctrl+R searches the history, Ctrl+T picks a file and Alt+C changes to a folder, hidden ones
  included but not `.git` or what a repo's `.gitignore` leaves out. Where Yazi is installed, `y` opens it and leaves
  the shell in the folder you closed it in (q; Q leaves it where it was).

## App shortcuts

Settings › Apps › App shortcuts picks which app Hyper + a letter or digit opens. Your choice replaces a
default, Nightdrive's or a plugin's, and a key in your own config ([the order](make-it-yours.md#keybindings)). The other shortcuts are in the config files ([Make it yours](make-it-yours.md)).

## Web apps

Launcher › System › Install › Webapp makes any site an app window. System › Remove › Webapps removes one, with its logins.

- They open in your default browser when it is Brave, Chrome, Edge or Vivaldi (not as a Flatpak), else in Chromium:
  Firefox has no app windows. Change the default and they move along at their next start (`nightdrive defaults refresh`
  moves them if you changed it elsewhere). Each web app has a profile of its own in each browser, so log in once in the
  new one; the old logins are there if you go back.
- Its notifications have the web app's own name and icon.
- Spell checking is off, as Chromium has no dictionary for every language (Finnish, for one). Turn it on in the web app:
  right-click a text field › Spell check; the choice stays.
- 1Password fills logins in them when your own Brave or Chromium has its extension and the 1Password app is installed:
  each gets the extension (from the Chrome Web Store, which keeps it up to date) and it uses the app's sign-in. Added
  the extension or the app just now? Run `nightdrive defaults refresh` (each login to the desktop does it too), then
  start the web app again. Pick the login from the field itself: an app window has no toolbar, so the extension's
  button and Ctrl+Shift+X aren't there. It takes about 140 MB of memory for each open web app. Remove it from your own
  browser and it leaves them too, the same way. Not in Chrome, Edge or Vivaldi.
- A link to another site opens in your default browser. A window of the app's own site (Slack's sign-in to another
  workspace) stays an app window. Not in Chrome, which doesn't load the extension this takes.
- A page that tries to open Slack's, Zoom's or Teams' desktop app, which have no Linux version here, gets a notification
  instead: use the page's link to the web version.

## Login apps

Settings › Apps › Startup (or ⌥Enter on an app in the Launcher) picks what starts at login. Background apps
start hidden. Only 1Password, if installed, is on by default: its SSH agent and the Passwords level need it.

## Mouse

Launcher › Settings › Mouse sets the wheel's scroll speed, from 0.5× to 3×. The trackpad keeps its own.

The keyboard goes to the window the mouse moves into. A drag let go over another window (text selected past a window's
edge) leaves the keyboard where it was, until the mouse moves on into a window or you click.

## Touch screen

In Nightdrive's apps a finger held still for half a second opens the menu a right click does. A tap picks, a drag scrolls.

## Text in a picture

⌘⌃S copies the text in a region of the screen (OCR). It reads English, and the languages of your locale and region:
the install and `nightdrive update` add their `tesseract-langpack-<lang>` and list them in
`~/.config/nightdrive/ocr-languages`, e.g. `eng+fin`. Edit that file to choose others (each needs its langpack).

## Screen recording

⌘⌥R records the screen as an MP4. Pick what as with a screenshot: drag a region, click a window, or right-click for the
whole display. ⌘⌥R again, or a click on the red dot and time in the top bar, stops it.

- **Files** go to your Videos folder as `screen-recording_<date>_<time>.mp4`. The notification opens the video or shows it
  in Files.
- **Launcher › Tools › Screen Recording** starts a region, a window or the screen (the display the pointer is on), and has
  two switches: **Record the microphone** and **Record the computer's sound**. Both are off until you turn them on, and
  the choice stays, for ⌘⌥R too.
- A window is recorded as the place it was in: what comes over it is in the video, and it isn't followed if it moves. A
  region over two displays is cut to the one with most of it.
- It records 60 pictures a second, 30 when the area is larger than 2560×1440 pixels.
- From a terminal or a key of your own: `nightdrive screen-record toggle region` (or `window`, `screen`), and `stop`.
- Claude can record too, when you allow each one ([What each area gives](claude.md#what-each-area-gives)), and
  a rule can act on a finished video ([Signals](signals.md)).

To film an app's window without your desktop in it, for a demo: `nightdrive testwin record`
([The sandbox](sandbox.md#one-apps-window-nightdrive-testwin)).

## Games

The controller's Xbox button opens [Games](../plugins/games/README.md) (without that app, Launcher › Games), and the
d-pad, A, B and X (a game's page) work there. Held, it opens Steam's [Big Picture](../plugins/games/README.md#big-picture), and
goes back to the desktop from there and from a Steam game, whose own menu a press opens. Settings › System › Game
controller changes what a press and a hold open. Launcher › Games lists the same games.

**Game Mode** disables CPU power saving, so games stutter less: otherwise the CPU slows down between frames. It takes
more power and battery. Settings › System › Game Mode, or `nightdrive game-mode`:

- **While playing** (`playing`, the switch in Games): on when a game starts, off when it ends, back to the power profile
  from before. Pick another profile during a game, and yours stays. It knows the games Games lists, Steam's and your apps', and needs Games on.
- **Always** (`on`): until you turn it off, for a game Nightdrive doesn't know.

It is power-profiles-daemon's performance profile (tuned's throughput-performance).

## Region

Launcher › Settings › Region (or `nightdrive region set fi`) is how dates and times are written, apart from the language:
Finland 3.11.2026, the US 11/3/2026 and 2:30 PM with weeks from Sunday, ISO 2026-11-03 and a few more. Not chosen, the
apps write ISO dates and 24 h.

Nightdrive's apps follow at once. It is `LC_TIME` in `~/.config/locale.conf`, so other programs started after follow it
too, and write month and day names in the region's language. `nightdrive sync` carries your choice to your other
computers.

## Cleaning the keyboard

Search "clean keyboard" in the Launcher (or `nightdrive clean`): the keyboard and touchpad stop working for 15 seconds,
with a countdown, and come back by themselves, also if you close the lid. A mouse still works: click the countdown to end
it sooner.

## Remote login

Settings › System › Remote login (or Launcher › Settings) lets you SSH into this computer from another one. It is off by default.

- It works over Tailscale from anywhere, and on the networks you allow. Each network asks with a notification the first
  time (safe at home or work, not at a café), a cable again behind another router.
- Limiting it to those networks takes firewalld, which the installer turns on where there is no firewall. With a firewall
  of your own (ufw, nftables) the networks are yours to limit.
- Root can't log in. Once `~/.ssh/authorized_keys` has a key, neither can a password (from the next `nightdrive update`).

## The login and lock screen

It asks only the password, for the user who installed Nightdrive, and is the lock screen too (⌘⌃L). Another user logs in
from the text console: Ctrl+Alt+F3, with Fn on a Mac keyboard.

### A finger on the lock screen

With a finger enrolled (Touch ID on [Aurora](mac.md#aurora-fedora-remix), a PC's fingerprint reader), the lock screen
shows a dim fingerprint under the password while it waits for one. It fills with light as your finger opens the lock, and
turns red for a wrong one. Typing the password works all the time.

- The password alone opens the first lock after the computer starts: it opens the keyring too.
- After five fingers that aren't yours, only the password opens it.
- Under the screensaver, press a key or move the mouse first.
- Off: `sudo authselect disable-feature with-fingerprint` (for `sudo` too). With authselect's `with-faillock` the lock
  screen never asks for a finger, as each wait would count as a wrong password.

### If the lock screen fails

If the lock screen dies, it comes back by itself, still locked. If it keeps dying, a plainer lock (hyprlock) takes over.
If a screen stays blank or on Hyprland's "lockscreen app died" screen, ⌃⌥F3 replaces it with a new one.

Which login screen starts, and how to go back to the one you had: [The login screen](install.md#the-login-screen).

## The screensaver

It starts after 10 minutes (a synthwave sunset, falling characters or a big clock) on the main display, the others black,
and the screen locks after 30, turning off half a minute later. Launcher › Settings › Screensaver changes both: the
lock comes at **Screen off after** (with Never, the screen stays on and still locks after 30). While locked, it starts
again after the same time, and a key or the mouse brings the password back. `nightdrive preview lock-saver` shows it.

## A service that keeps failing

Mail's, Calendar's and Contacts' syncs, the reminders, due tasks and the update check run on timers, out of sight. When
one fails 3 times in a row, a notification says which, with its last error and **Show the log** (`journalctl --user -u
UNIT`), at most once a day per service.

A sync doesn't count a failure while you're offline, and waits until it has failed for 2 hours.
