# Games

The games on this computer with their covers, in a window that floats in the middle of the screen. The controller's
Xbox button opens it, the d-pad or the left stick picks a game, and A plays it: the window closes, and the game has the
screen and the controller.

![Games: five covers in a row, the picked one's picture behind them](games.jpg)

## Using it

| Keys | Controller | |
| --- | --- | --- |
| ← → ↑ ↓ | d-pad, left stick | Pick a game |
| `Enter` | A | Play it; one not installed: twice to install |
| `I` | X (PlayStation: square) | The game's page, and back |
| `Tab`, `⇧Tab` | LB, RB | Installed · Library |
| `B` | Xbox button held | [Big Picture](#big-picture) |
| `M` | Y (PlayStation: triangle) | Game Mode while playing, on or off |
| `Esc` | B | Back from a page; close |
| Mouse back, or two fingers to the right on the touchpad | | Back from a page |
| | Xbox button again | Close |

- **Your games:** Steam's and every app whose category is Game, a Flatpak game too.
- **Installed · Library:** Library adds every game you own in Steam; A twice on one not installed starts its download.
- **A game's page:** its size, when you last played it and whether it works here. Play it there, or change [its settings](#a-games-settings). ← → go to the game beside.
- **A game already running:** A switches to its window instead of starting it again.
- **Steam's games open full screen** on a workspace of their own. ⌘Tab goes to the desktop and back, ⌘⇧F takes one out of full screen, ⌘Q pressed twice quits it, and you return to where you started it.
- **Game Mode while playing** turns CPU power saving off while a game runs, so it stutters less.
- **The Xbox button** opens Games from any controller that has one (Xbox, PlayStation), over Bluetooth or a cable. Held, it opens Big Picture. Settings › System › Game controller changes either: Games, Big Picture or nothing (with [Controllers](../controllers/README.md), the Launcher too).
- **Rules:** "when a game starts, turn Do Not Disturb on".

## A game's settings

On the page of a Steam game (`I`, or X), with the controller alone. They are Steam's own settings, so its window shows the
same, and what you had set there stays.

- **Proton:** Steam's choice, or one installed here (GE-Proton in `compatibilitytools.d` too). Steam installs more: Library › Tools. A game made for Linux downloads its Windows version once a Proton is picked. FEX, on an ARM Mac, has one version for every game.
- **FPS cap:** works in Windows games as such; a Linux game needs MangoHud for it.
- **MangoHud:** the frame rate and the load over the game. Not installed: `sudo dnf install mangohud`. Not on an ARM Mac, where it can't show in a game under FEX.
- **Launch options:** as you would write them in Steam. The controller gets a keyboard on the screen. The cap and MangoHud are words in the same line.
- **Back to Steam's defaults:** clears all four, your own launch options too. It asks for a second press.
- **While Steam runs,** a change waits, as Steam would write it over: Play restarts Steam first, or it goes in once you quit Steam. If you changed the same thing in Steam meanwhile, Steam's stays.
- **Copies:** beside Steam's files (`localconfig.vdf`, `config.vdf`), `.before-nightdrive` is from before the first change and `.nightdrive-last` from before the latest.
- **From a terminal:** `nightdrive games settings GAME` shows them; `fps=60 mangohud=on` after it changes them. Claude can change all but the launch options.

## Big Picture

Steam's full screen for the sofa, on a workspace of its own: hold the Xbox button, or pick Big Picture in Games or the
Launcher. Steam starts first if it isn't running.

- **Back:** hold the Xbox button again. Big Picture closes, and the desktop is as you left it.
- **A game started there** closes back to it.
- **From a game to the desktop:** hold the button. The game keeps running, and holding it again takes you back. This works whatever you chose for the button in Settings; a press in a game or in Big Picture is Steam's own menu.
- **From a terminal:** `nightdrive games big-picture` (`off`, `toggle`, `status --json`). Claude can open and close it once you allow it.

## Does it work here?

`nightdrive games check --all` starts each installed Steam game in turn, watches its window and closes it: a minute or
two a game, more on an ARM Mac. `nightdrive games check GAME` checks one, by name or id. The result then shows under
the game's cover:

- **Plays:** its window drew a moving picture.
- **Opens:** a window came, but its picture stayed still: a menu or a dialog. Or it is the publisher's launcher, waiting for Play.
- **Fails:** it didn't start, crashed, closed by itself, or its window never came or stayed blank. The picked game says which.

The games take the screen meanwhile, so leave the computer alone; `⌃C` stops, closing the game. Log in to Steam first,
and quit a game you have open. On an ARM Mac each game waits for its [turn on the GPU](../../docs/sandbox.md#the-gpus-turn). `nightdrive games check` shows the results with a guess at each failure's cause, and
`--json` adds the Proton version and the last lines of the log. Each computer keeps its own results, and Claude can read them.

## Details

- **Steam:** a game Steam is still downloading shows how far, and A opens it in Steam. Library leaves out the games you hid in Steam and its tools, demos and soundtracks; A on one not installed asks first (A again, or the toast's Install, so a stray press while looking around starts nothing), then opens Steam's install dialog, and the game then shows in Installed as it downloads. If Steam's files can't be read (an update of Steam may change them), Library says so. Each view keeps its own picked game. Steam games start through Steam, which may take a while (more so on an ARM Mac, where Steam runs emulated); a notification says it is on its way.
- **Where you were:** after a restart, an update or a crash Games opens on the same view, game and scroll. Closed by you, or by a game that started, it opens on the same view, its first game picked.
- **A running game** says so under its cover, and the Launcher and `nightdrive games launch` switch to it too. Games knows its window by the `StartupWMClass` in its `.desktop` file, or by having started it.
- **Game Mode** goes on when a game starts and off when it ends, and its switch at the top right says Active meanwhile. It uses more power and battery. Settings has the same choice and Always ([Game Mode](../../docs/desktop.md#games)). No switch: this computer has no performance profile (tuned-ppd).
- **Steam's "Grab a controller"** no longer holds a start: once a controller is connected and Steam isn't running, Nightdrive ticks Steam's own "Don't show this on future games". When Steam shows another notice before a game, A goes on and B cancels. Its licences and conflicts of saves are answered in Steam.
- **The Xbox button** works after the controller reconnects too. While a Steam game runs, a press is Steam's; while Games shows, the controller moves only in it, and a game behind it doesn't see the presses. With [Controllers](../controllers/README.md) installed, an Xbox controller works the whole desktop: its Xbox button opens Games here too, the left stick picks (the d-pad is the volume), and the other buttons are as above. Pairing a controller: [Bluetooth](../../docs/top-bar.md#bluetooth).
- **A cover of your own** for a game that isn't Steam's: in its `.desktop` file (`~/.local/share/applications`), `X-Nightdrive-Cover=/path/cover.png`, a 2:3 picture such as 600×900, and if you like `X-Nightdrive-Hero=/path/backdrop.png`, a wide one shown behind the covers (without it, the cover is). Without them the card shows the game's icon.
- **The Launcher** has the same games without the covers: Launcher › Games, and searching finds Steam's games by name. Without this app, the Xbox button opens that page instead.
- **Commands:** `nightdrive games` lists the games (`--json`; `games list --all` adds the ones you own in Steam but haven't installed) and `nightdrive games launch ID` starts one, or opens Steam's install dialog. `games` opens the window, `games quit` closes it. `nightdrive games check` says which work here. Claude can list them and, once you allow it, start or install one.
- **Rules:** whether a game runs is on the signal bus as the state `game.running` (`on`, `game`, `id`; [docs/signals.md](../../docs/signals.md)).

Needs: nothing to set up; a controller for the Xbox button
