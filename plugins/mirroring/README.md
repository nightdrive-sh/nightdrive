# Screen Mirroring

Mirror your screen to an Apple TV or an AirPlay TV, with sound, as a Mac does. It uses doubletake, an open-source AirPlay sender.

![Screen Mirroring in the top bar's display menu](mirroring.jpg)

- Pick the device in the top bar's display menu (or search "airplay" in the Launcher, or Settings › Displays › Other displays), then the whole screen or one window. A click on the device again stops it.
- The first time, the TV shows a code: type it in the Launcher (in Settings, when you picked the device there), and the pairing is remembered.
- On an Apple Silicon Mac the picture is encoded in software: up to 1080p, with a short delay. Fine for slides and videos, less so for games.
- Google Cast works from Chromium without this plugin (⋮ › Cast…).
- Mirroring is on the signal bus as the state `mirroring.active` (`on`, `receiver`; [docs/signals.md](../../docs/signals.md)).

## Troubleshooting

- **`mirroring.active` stays on after the TV ended it:** doubletake doesn't tell, so it stays on until the next stop or connect.

Homepage: https://github.com/omarroth/doubletake
Needs: an Apple TV or an AirPlay 2 TV on the same network
