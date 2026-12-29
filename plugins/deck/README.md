# Deck

A fast, clean Spotify player for whole albums. Keep the ones you love on a shelf, and let Claude recommend new ones, each with the reason it suits you. Kick back and go back to the 80s.

## The Launcher and the top bar

- Launcher › Music: your albums, Curated and Spotify search. `Enter` plays; a song plays its album from that song. Settings › Launcher › Include Deck artists, albums and songs brings them into the Launcher's own search too.
- While music plays, a player row sits on top of the Launcher, and Ctrl+Space plays or pauses.
- The music icon in the top bar opens the player: the cover, the controls, the like and the speaker to play on.
- Hyper M opens Deck's window. ⌘W closes it and the music keeps playing; ⌘Q quits Deck, the music too.

## The window

| Keys | |
| --- | --- |
| `?` | Deck's keys |
| `1`–`6`, ⌘1–6 or Ctrl+↑ Ctrl+↓ | Shelf, Curated, Radio, Search, Queue, History |
| ↑ ↓ or `j` `k` | Move in the list; `gg` ⇧G or Home End to the first or last row |
| `/` | Search Spotify |
| `Enter` | Open an artist or an album, play a song; in the Queue, play that track now (the ones before it leave the queue); in a playing radio, play from that track, the station going on after it (Deck 0.3.2 or newer) |
| `l` | Open an artist, an album or a genre (never plays) |
| `Esc` or ⌫ | Back |
| Mouse back, two fingers to the right | Back to the view before, within a section |
| `h` | Back; at a section's own list, to the sidebar, where `j` `k` move and `l` or `Enter` come back |
| `Tab` | To the sidebar, and back |
| `Space` | Play or pause |
| ← → | Previous or next track |
| `,` `.` | 10 seconds back or ahead |
| `p` | Play the album (or the song) |
| `e` | Queue the album or the song |
| `a` | Put the album on your shelf, or take it off |
| `d`, `Delete` or ⌘⌫ | Remove from the queue; in Curated, Not for me |
| `r` | Pick for me |
| ⌘L or Ctrl+L | Like what plays |
| `n` | Open what plays |
| `f` | A genre to your favourites, or off them |
| `o` | Where the sound plays |
| ⌘B | Hide or show the sidebar |
| ⌘J | Claude beside the music, or hide it |

- **Curated** is a list of albums for you, made by Claude Code from your listening (`deck curate`, a few minutes on your Claude plan). New list makes a new one when you want; Not for me teaches the next. A run that makes no list keeps the previous one and says why under Curated's title until the next run. It shows each album's rough genre, and which you have listened to and how far.
- **Claude** beside the music (⌘J, the robot at the top right) keeps your taste: paste or tell the bands and albums you love, and it writes them to `~/.config/deck/taste.md`, which Curated reads. It makes a new Curated list or a themed one on request ("90s shoegaze"), and adds to the queue ("more like what's queued"); it doesn't empty the queue or start the music unless you ask. A list it makes shows as a card in the conversation, a click opening Curated. A picture goes with your message too (⌘V or a drop: a festival poster, a shelf of records). Each change has Undo in its notification. Needs Deck 0.3.0 or newer.
- **Pick for me** starts an album from your shelf or Curated that you haven't played in a while, drawn as from a hat: one comes again only once the others have played.
- **Radio** plays Deck's genres, your favourites first, and your own (`deck genre add`).
- **History** lists the albums you played in the last 30 days.
- **Christmas** shows up from 15 November to 6 January (`7`, ⌘7): about 200 Christmas songs picked by Claude, mostly American and British, evergreens and less-heard ones. Play shuffles them; `Enter` plays from that song, then the rest in a shuffle. Needs Deck 0.2.0 or newer.
- **Where you were:** after a restart, an update or a crash Deck's window opens on the same section, artist, album or search, scrolled as it was. Closed by you it opens on the same section, its list at the top.
- The music plays in `deck serve`, Deck without its screen; the window only talks to it. `deck tui` gives you Deck's own screen in a terminal.
- The first start signs in to Spotify in your browser. Until you have, the window says it waits for it, and Sign in to Spotify there opens the page again (`deck-window signin`).
- Started at login (Settings › Apps › Startup), Deck waits up to 5 minutes for the network. If you are still offline then, opening Deck later starts it.

## Setting up

Deck comes as the `deck` package from Nightdrive's COPR (aarch64 and x86_64), and `nightdrive update` updates it; where there is no package (another architecture, the COPR unreachable), the Deck release pinned in `install.sh` is built from source, after a warning. It needs the Client ID of your own free Spotify developer app: Deck's README shows how.

Curated needs that Spotify app too, and something to go on: your taste in `~/.config/deck/taste.md`, which Claude in the window (⌘J) keeps from what you tell it, your shelf and what you play in Deck (Deck's README › Setting up Curated). Deck no longer uses Last.fm, whose API now needs a paid plan: `lastfm_` lines left in its config are ignored.

Your shelf, Curated, genres and history are in `~/.local/share/deck`, the same on all your computers with [Hub](../../docs/hub.md#deck) (Deck moves them there from `~/.config/deck` when it starts). Its keys and settings stay on each computer.

Deck's first start offers Set up with Claude: Claude Code goes through your Spotify app with you a step at a time; your taste is then told to Claude in the window (⌘J), which the offer opens once the app is there. `deck-window setup`, Curated's button and Welcome to Nightdrive (Launcher › System › Set up Nightdrive) do the same. Sign-ins happen only in your browser.

## Claude

With Nightdrive's tools for Claude on (Settings › Claude › Access › Deck), Claude can tell what plays, search Spotify, play or queue an album or a song, play a genre radio, pause and skip, like a track and Pick for me, read and write your taste (`taste.md`) and make a Curated list. Each change shows a notification with Undo, which goes back to what played before. The tools need Deck 0.1.2 or newer: an older one asks you to update.

On the signal bus ([docs/signals.md](../../docs/signals.md)) Deck sends `deck.track` (artist, album, title), `deck.state` (playing, paused, stopped), `deck.liked` and `deck.queue.ended` when the music runs out, so a rule can act on them. They follow the player started from Nightdrive (the window, the Launcher, Hyper M), not `deck tui`.

## In a terminal

| Command | What it does |
| --- | --- |
| `deck` | Opens the window |
| `deck tui` | Deck's own screen in the terminal, when no other Deck runs |
| `deck ctl pick` | Pick for me |
| `deck curate` | A new Curated list |
| `deck status --json` | What plays, the queue and the like, as JSON |
| `deck-window quit` | Closes the window and stops the music |
| `deck-window restart`, `log` | After a change to the window (`app/`), and its errors |

Homepage: https://github.com/nightdrive-sh/deck
Needs: Spotify Premium
Keys: Hyper M
