# Games

The games on this computer with their covers, in a window that floats in the middle of the screen. The controller's
Xbox button opens it, the d-pad or the left stick picks a game, and A plays it: the window closes, and the game has the
screen and the controller.

![Games: five covers in a row, the picked one's picture behind them](games.jpg)

## Using it

| Keys | Controller | |
| --- | --- | --- |
| ← → ↑ ↓ | d-pad, left stick | Pick a game |
| `Enter` | A | Play it, or install one not installed |
| `Tab`, `⇧Tab` | LB, RB | Installed · Library |
| `M` | Y (PlayStation: triangle) | Game Mode while playing, on or off |
| `Esc` | B, or the Xbox button again | Close |

- **The games** are the apps whose category is Game (one of your own, a Flatpak game) and the games Steam has installed. A game Steam is still downloading shows how far; A opens it in Steam, which goes on downloading.
- **Installed · Library:** the window opens in Installed. Library has every game you own in Steam too (not those you hid in Steam, nor its tools, demos and soundtracks), the ones not installed marked so; A on one opens Steam's install dialog and the window closes, and the game then shows in Installed as it downloads. Each view keeps its own picked game.
- **A game that is running** says so under its cover, and A switches to its window instead of starting it again (from the Launcher and `nightdrive games launch` too). Games knows a window by the class in the game's `.desktop` file (`StartupWMClass`) or by having started it.
- **Game Mode while playing**, the switch at the top right, disables CPU power saving while a game runs, so it stutters less; it uses more power and battery. It goes on when a game starts and off when it ends, and the switch says Active meanwhile. Settings has the same choice and Always ([Game Mode](../../docs/desktop.md#games)). No switch: this computer has no performance profile (tuned-ppd).
- **Steam games** start through Steam, which may take a while, more so on an ARM Mac, where Steam runs emulated. A notification says it is on its way.
- **The Xbox button** works with any controller that has one (Xbox, PlayStation), over Bluetooth or a cable, also after it reconnects. While a Steam game runs, the button is Steam's. While Games shows, the controller moves only in it: a game behind it doesn't see the presses.
- **A cover of your own** for a game that isn't Steam's: in its `.desktop` file (`~/.local/share/applications`), `X-Nightdrive-Cover=/path/cover.png`, a 2:3 picture such as 600×900, and if you like `X-Nightdrive-Hero=/path/backdrop.png`, a wide one shown behind the covers (without it, the cover is). Without them the card shows the game's icon.
- The Launcher has the same games without the covers: Launcher › Games, and searching finds Steam's games by name. Without this app, the Xbox button opens that page instead.
- `nightdrive games` lists the games (`--json`) and `nightdrive games launch ID` starts one. `games list --all` adds every game you own in Steam but haven't installed (not those you hid in Steam, nor its tools, demos and soundtracks), and launching one of those opens Steam's install dialog. Claude can list them, the uninstalled ones too, and, once you allow it, start or install one. `games` opens the window, `games quit` closes it.
- **A controller that does nothing** though Bluetooth shows it connected was paired without its key kept, often after moving it from another computer: the Bluetooth menu says **pair again** on it; click it with the controller in pairing mode (its pair button held until the light flashes fast).
- **Rules:** whether a game runs is on the signal bus as the state `game.running` (`on`, `game`, `id`; [docs/signals.md](../../docs/signals.md)): "when a game starts, turn Do Not Disturb on".

Needs: nothing to set up; a controller for the Xbox button
