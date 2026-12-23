# Keyboard shortcuts  (⌘ = Super)            close: q

## Apps
  Hyper              Caps Lock: Hyper + a letter opens an app (below); your own: Launcher › Settings › Apps › App shortcuts
  ⌘ Enter            Terminal (in the Launcher with text typed: Ask Claude, as ⌘⌥Enter; on the Ask Claude row or over Ask Claude: Claude Code in a terminal)
  Hyper Enter        Terminal in the home folder (⌘ Enter opens it in ~/Projects)
  ⌘ ⌥ Enter          Ask Claude: the text typed in the Launcher, with Nightdrive's tools (without text: Claude Code in a terminal)
  ⌘ ⌃ Enter          Claude Code in a terminal (with text typed in the Launcher: sends it as the prompt)
  ⌘ Space            Launcher (no row selected until you type or press ↓; ↑↓ select, Enter open, Esc close; after ↑↓ → opens the row's level and ← goes back, until you type or ↑ past the first row; on an app ⌃Enter adds/removes it in Apps, ⌥Enter starts it at login)
  Hyper Space        Ask Claude: opens or closes its field at the bottom centre (drag it elsewhere; a double click brings it back), the conversation in a card above it; what is selected in the window (files, text, or a picture on the clipboard) is offered beside its +: Tab or a click attaches it (its ▾: a screenshot instead)
  Hyper B / ⌘ ⇧ Enter  Browser (the default apps: Launcher › Settings › Apps › Default apps)
  Hyper F            Files: a new window, home
  Hyper E            Email
  F8 (play)          Play/pause {!deck}
  Hyper W            WhatsApp {whatsapp}
  Hyper S            Settings (a search over them all)
  Hyper A            Slack {slack}
  Hyper Y            YouTube {youtube}
  ⌘ Esc / F3         Notifications (history, do not disturb)
  ⌘ Ctrl L           Lock screen
  ⌃ ⌥ F3             Lock screen; replaces a lock that died or broke (Hyprland's "lockscreen app died" screen)
  ⌘ ⇧ Space          Top bar by keyboard (←/→ menu, ↑/↓ row, Enter select, Esc close)
  ⌘ ⇧ K              This help

## Copy and paste (in every app)
  ⌘ C / ⌘ V / ⌘ X    Copy / paste / cut
  ⌘ V                In the terminal, a picture too (a screenshot into Claude Code)
  ⌘ Z / ⌘ ⇧ Z        Undo / redo (not in the terminal)
  ⌘ A                Select all (not in the terminal)
  ⌘ S                Save (not in the terminal)
  ⌘ R / ⌘ ⇧ R        Reload / reload without the cache (not in the terminal)
  ⌘ F / ⌘ T / ⌘ J    Find / new tab / downloads: the app's own keys (not in the terminal; in Nightdrive's apps ⌘ J is the app's Claude)
  ⌘ ⇧ O              In the terminal: copy the last command's output
  ⌘ ⌫                Move file to trash at once, ⌘Z brings it back (in Files) {!keyd}
  ⌘ P                Print (in Files: the marked or picked files, to a printer on this network)
  ⌘ ⇧ V              Clipboard history (Enter pastes into the active window, ⇧ Enter copies only; over a Launcher text field it pastes there)
  ⌘ ⇧ E              Emoji picker (Enter pastes, ⇧ Enter copies only)
  ⌘ ⇧ C              Claude writes the selected text out (a preview first: Enter replaces, ⌘ ⇧ C writes a new one, Esc cancels; nothing selected: it asks what to write and inserts it; in terminals, if turned on: the command)

## Windows
  ⌘ W                Close window; background apps (Deck, WhatsApp, Slack, 1Password…) are only hidden and keep running, with a green dot in the Launcher (their shortcut brings them back). A fullscreen window (a game) closes only with a second ⌘W within 2 s; the same for ⌘Q. Over Ask Claude, the launcher or a menu, ⌘W closes that instead and ⌘Q leaves the window be
  ⌘ Q                Quit the app for real: closes all its windows, and an app left running in the tray is asked to quit too (also the background apps; in Deck `q` does the same)
  ⌘ ⇧ U              Reopen the window closed with ⌘W, where it was; again: the one before it (up to 10). A terminal opens in the same folder, Claude Code in the same conversation, editors start again (hypr/reopen-commands)
  ⌘ ⇧ F              Fullscreen
  ⌘ ⇧ T              Tile or float the window; a floating one goes to the centre, a small or screen-sized tile at 70 % of the screen (Deck: tiled → floating at start size in the centre; moved → back to centre; already there → tiles)
  ⌘ ⇧ J              Toggle split direction (vertical/horizontal)
  ⌘ arrows           Move focus between windows; a group of tabs (a project manager's sessions) is one window; at a screen's edge, on to the nearest window of the display beside it, if it has one (else nothing moves)
  ⌃ ⌥ ⌘ ← / →       Previous / next tab of a group of tabs
  ⌥ Tab / ⌥ ⇧ Tab    Next / previous window of the same app (on any workspace)
  Hyper ← / →        Previous / next Claude Code session, in the bottom bar's order (on any workspace; the bar may be off)
  Hyper ↑ / ↓        Previous / next lead in that order: a session that opened others (a project manager, say)
  Hyper 1 … 9        The first … ninth Claude Code session in that order (a session's card in the bar shows its key)
  ⌘ ⇧ arrows         Move window, within the space (to another display: ⌘ ⇧ § or ⌘ ⇧ 1 … 0)
  ⌘ ⇧ G             Make the window a group of tabs, or break its group up
  ⌘ ⌥ ⇧ arrows       Move the window into the group (or window) that way; with none there, out of its own group
  ⌘ + mouse drag     Move window / right button: resize
  ⌘ ⌥ − / ⌘ ⌥ +      Window narrower / wider (5 % of the screen; held, it repeats). US keyboard: ⌘ ⌥ =; the keypad's − / + too
  ⌘ + drag           A top bar icon: move it (the order is kept; also Launcher › Settings › Top bar › Items)
  ⌃ ⌘ + click       A link: the window it opens floats in the centre (not a link that opens in a tab)
  ⌘ ⌥ ← / →         Previous / next tab (any app: sends Ctrl+PageUp/PageDown)
  ⌃ ⌘ ← / →         Back / forward (browsers, web apps, Nautilus)
  ⌥ ← / →           Move by word (⇧ selects); ⌥⌫ deletes the word before the cursor (in Nightdrive's apps ⌥⌦ the one after)
  ⌥ ↓ / ⌥ ↑          Files: open the selected folder / go to the parent folder
  ⌥ + a letter       Files: the first name starting with it, again the next (more letters quickly: a longer start)

## Workspaces (like macOS Spaces)
  ⌘ 1 … ⌘ 0          Go to workspace (⌘ 0: the laptop's own screen beside an external display; lid closed, workspace 10)
  ⌘ §              Go to the second external display's workspace (⌘ ⇧ § / ⌘ ⌥ ⇧ §: move the window / all windows there; nothing without one)
  ⌘ ⇧ 1 … ⌘ ⇧ 0      Move window to workspace (a tab alone: out of its group, the rest stay)
  ⌘ ⌥ ⇧ 1 … ⌘ ⌥ ⇧ 0  Move all windows to workspace (and go there). These three and ⌘ ⇧ F also work over a VM's window, which otherwise takes every key
  ⌘ Tab / ⌘ ⇧ Tab    Next / previous workspace
  3-finger swipe     Switch workspace
  4-finger swipe     Move window in the swipe direction
  ⌘ D                Drawer: show / hide (slides up over the windows)
  3-finger swipe ↑ ↓ Drawer: show / hide
  ⌘ ⇧ D              Put the window in the drawer / take it back out (a tab alone, out of its group; back on its workspace, into the group again)

## Screenshots
  ⌘ ⇧ S              Screenshot to the clipboard: drag a region, click a window, or right-click (two fingers) for the whole display (a region's size in points shows as you drag, so it measures too: Esc takes nothing)
  ⌘ ⌥ S              Straight to a window (click it)
  ⌘ ⌥ ⇧ S            Straight to the whole screen, every display (Save in the notification keeps a copy in Downloads)
  ⌘ ⌃ S              Text in a region to the clipboard (OCR; no picture is kept)
  ⌘ ⌥ R              Record the screen: pick it as with ⌘⇧S; again, or a click on the red dot in the top bar, stops (MP4 in Videos)
  ⌘ Space → Tools › Screenshot   Region, window or whole screen (saved to a file and the clipboard), or Text
  ⌘ Space → Tools › Screen Recording   Region, window or screen, and whether the microphone and the computer's sound are recorded

## Other
  ⌘ ⌫ / Delete in Settings › Background   Delete the selected own background (press twice; moves it to the trash)
  Top-row keys       Volume, screen brightness (F1/F2, 5 % steps; below the lowest, dark); keyboard backlight = ⌘F1/⌘F2
  F3                 Notification center (hamburger menu)
  F4                 Launcher (like ⌘Space)
  F5 / Fn / Insert   Dictation, held: speak, let go to type it (F5 or Fn on a Mac, Insert on a PC)
  Hyper F5 / Fn / Insert   Dictation to Ask Claude, held: its field opens listening, let go and it's sent, the answer in its card (into the field to check when Ask Claude was already open)
  ⌘ ⌥ F5 / Fn / Insert   Dictation to Ask Claude, like Hyper F5 / Fn / Insert
  ⌘ F5              Mic on/off (toast)
  F6                 Do not disturb (hides notifications, toast shows state)
  ⌃ + click          In the terminal: a link, or a file or folder path in the output (Claude Code's too): a folder in Files, a file in the code editor at its line (file.py:42)
