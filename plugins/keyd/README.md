# Mac Keyboard Shortcuts

The text keys your fingers know from macOS, in every app, and Finder's keys in Files.

| Keys | |
| --- | --- |
| ⌥⌫ | Deletes the word before the cursor |
| ⌘⌫ | Deletes to the start of the line; in a list of Nightdrive's apps (Files, Notes, Tasks, Mail …) and in Nautilus, moves the picked rows to the trash; in Thunderbird, deletes the message |
| ⌘N ⌘O ⌘P ⌘L ⌘B ⌘I ⌘U ⌘K ⌘G ⌘E ⌘Y | The app's Ctrl + the same letter, as a Mac's ⌘ is a PC's Ctrl: new window, open, print, address bar, bold, italic, underline, link, find next … ⇧ too: ⌘⇧N is Ctrl+Shift+N (new folder, private window) |
| ⌘L | Goes to the address bar in a browser; in Files, types a path |
| ⌥← / ⌥→ | Moves by word (⇧ selects) in Apostrophe and Chromium too, where Alt+arrows would swap words or go back |
| ⌘+ / ⌘− | Zooms in and out (the app's Ctrl++ / Ctrl+−), not in the terminal, which has its own; on a US keyboard ⌘= too, and ⌘/ is Ctrl+/ |
| ⌘, | Opens the app's settings (Ctrl+,), not in the terminal; 1Password's Settings window comes up even when it is already open |
| Enter in Files | Renames the selected file, as in Finder (F2 too) |
| ⌘O in Files | Opens the selected file |

The ⌘ letters leave terminals alone (there ⌘N, ⌘K are the terminal's own, and Ctrl+N, Ctrl+U edit the command line) and Nightdrive's own apps, which read ⌘ themselves. The desktop's keys stay its own: ⌘C ⌘V ⌘X ⌘Z ⌘A ⌘S ⌘R ⌘F ⌘T ⌘J are Ctrl without the plugin too, ⌘D ⌘Q ⌘W are the drawer, quit and close, ⌘0 is workspace 10 and ⌘⌥− / ⌘⌥+ the window's width, ⌘H and ⌘M are left free, and ⌘⇧E ⌘⇧G ⌘⇧K ⌘⇧U keep doing what they do. A ⌘ + letter of your own in Hyprland (`local.lua`) needs one of the letters not listed here: keyd turns these into Ctrl before Hyprland sees them.

keyd turns the text keys into real key presses before they reach the desktop, so they work the same everywhere and never get stuck repeating. They take effect from the next login, the Files keys when Files next starts.

## Troubleshooting

- **The keyboard stops working:** press Backspace, Escape and Enter together: that stops keyd.
- **You used keyd before Nightdrive:** your `/etc/keyd/default.conf` is yours: updates leave it alone and the plugin counts as not installed. Installing the plugin keeps it beside ours as `default.conf.bak-<time>`; copy its sections back if you need them. If an older version linked our `~/.config/keyd/app.conf` over yours while your `default.conf` stayed yours, the next update puts your newest `app.conf.bak-<time>` back; an older update that copied our `default.conf` over yours kept no copy of it, and then the plugin counts as installed.

Homepage: https://github.com/rvaiya/keyd
Keys: ⌥⌫, ⌥←/→, ⌘⌫, ⌘ + N O P L B I U K G E Y, ⌘+ ⌘−, ⌘,, and Enter and ⌘O in Files
