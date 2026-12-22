# The Launcher

**⌘Space** opens it, as does the N█ logo at the top left of the bar. Start typing, and one search reaches apps, clipboard
history, passwords (with 1Password), emoji, settings, keybindings, software and power.

## Asking Claude

Type a request and press ⌘Enter, or Enter on the **Ask Claude** row. Claude does it with Nightdrive's tools and answers
in a toast, where you can write back ([Ask Claude](claude.md#ask-claude)). ⌘⌃Enter sends it to Claude Code in a terminal
instead.

## When nothing matches

**Open in Browser** opens what you typed in the default browser: an address as it is, anything else as a search with the
browser's own search engine.

## Calculations

Type `3*8`, `15% of 80`, `5 km in miles` or `100 eur in usd`: the answer is the first row, and Enter copies it. Exchange
rates refresh daily. Settings › Launcher › *Decimal comma in results* answers `3,5`.

## Tools

- **Snippets**: Enter pastes one. With auto-expand on, typing a snippet's trigger anywhere replaces it with the text. A
  snippet can have several lines (Shift+Enter), like an email signature. With a [Hub](hub.md#snippets), they are the
  same on all your computers.
- **Remind** and **Schedule**: something to tell you, or to run, later ([Reminders](reminders.md)).
- **Rules**: what the desktop does when something happens ([Signals](signals.md#rules)).
- **Screen Recording**: a region, a window or a display as an MP4 in Videos (⌘⌥R too). It is silent until you turn on
  the microphone, the computer's sound or both; the choice stays. ⌘⌥R again, or a click on the top bar's red dot, stops it.
- **Screenshot**, **Emoji** and **Color Picker**.
- Found by searching: **Rename current space** names the workspace you're on in the bar, and **Clean keyboard** locks
  the keyboard and touchpad for a while ([Cleaning the keyboard](desktop.md#cleaning-the-keyboard)).

## Installing software

**System › Install › Software** searches Fedora's packages and Flathub's apps at once, one row per app, with the details
before installing. When both have the app, Tab takes Flathub's. Browse has the 100 most popular apps and categories.

Nightdrive's optional parts are beside it:

- **Recommended**: apps Nightdrive sets up for you (1Password, Home Assistant, Garage, Forge, Home…)
- **Webapp**: ready-made web apps with a key, or any site of your own ([Web apps](desktop.md#web-apps))
- **Plugins**: features for the desktop

A part that isn't installed doesn't show anywhere: no Launcher level, bar icon or key. **System › Remove** takes software
and web apps away; Ctrl+Enter there removes one without asking.

## About this computer

**System › About Nightdrive** (or search "version") shows the release, the channel and the computer, with links to the
website, the documentation and the GitHub issues.

## Which apps it lists

Apps has only those in [`config/fuzzel/apps-allow.txt`](../config/fuzzel/apps-allow.txt), and search finds the rest.
Ctrl+Enter on an app adds it to the list or takes it off, and ⌥Enter starts it at login. An app whose program isn't
installed is left out, even if its `.desktop` file remains.
