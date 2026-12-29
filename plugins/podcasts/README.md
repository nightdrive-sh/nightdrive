# Podcasts

Your podcasts, in step on every device: subscriptions, new episodes, Up Next, and how far you are in each.

![Podcasts: New episodes by day with their covers, the podcasts at the left, the player along the foot](podcasts.jpg)

Install it from Launcher › System › Install or with `nightdrive apps install podcasts`; it opens from the launcher or with `podcasts`. On the phone it is in [Companion](../../docs/companion.md#more-views)'s app, which plays the episodes itself.

## The window

- **New episodes:** what came in the last two weeks and you haven't heard, by day. A click opens an episode, ▷ plays it.
- **Up Next** plays by itself after the one that plays, from the top. Drag a row by its grip to move it.
- **Search** finds a podcast by its name, maker or topic, or takes a feed's address. Its page shows the episodes before you subscribe.
- **For you:** write what you like (*games and their history*), and [Claude](#with-claude) picks up to four podcasts, each with why and its newest episode. `p` plays that before you subscribe.
- **The player** is at the window's foot; its cover opens Now playing. Closing the window stops it, and how far you are is kept.
- **Where you were:** after a restart, an update or a crash the window opens on the same page, row and scroll, paused. Closed by you it opens on the same row of the sidebar.
- **The media keys** reach it while the window is open: F8 plays and pauses, F7 and F9 skip back and on, and so do a headset's buttons. Dictation pauses it.
- **On another device:** what plays there shows here too (*On iPhone*), and Space goes on from there. Started there while it plays here, it stops here.

| Keys | |
| --- | --- |
| `Space` | Play, pause |
| `←` `→` | Skip back 15 s, skip forward 30 s |
| `p` | Play the episode; in For you, the card's newest |
| `n` | Now playing, and back |
| `q` `⇧Q` | Add to Up Next or take away; play next |
| `⇧J` `⇧K` | Move it in Up Next |
| `d` | Remove from Up Next; in the sidebar, unsubscribe |
| `e` | Mark as played, or not |
| `w` | Download, or remove the download |
| `m`, `⇧F10` | The episode's menu |
| `⌘K` | Go to a podcast |
| `⌘R` | Fetch new episodes |
| `⌘Z` | Undo |
| Mouse back, or two fingers to the left on the touchpad | Back to the page before, or out of the player |

The rest are [every app's](../../docs/app-keys.md).

**Settings** (`⌘,`): how far ← and → skip, and whether everything in Up Next is downloaded automatically while the window is open. The same on every device.

**Downloads** play without a network. One goes once you have heard it. They stay on this computer, in `~/.cache/nightdrive/podcasts`.

## Where it comes from

- **Finding one:** `podcasts search` looks in Apple's podcast directory (your words and country go there, no account). Any podcast's feed address works too, and so does its Apple Podcasts address.
- **With a [Hub](../../docs/hub.md#podcasts):** it fetches the feeds about once an hour, also while your computers are off, and carries everything between your devices. An episode goes on from where you last listened.
- **Without one:** this computer fetches them every hour.
- **When a new episode comes:** nothing pops up. A [rule](../../docs/signals.md) can act on it: `podcast.episode`.

## With Claude

- **For you** asks Claude Code on this computer, with your account (`podcasts suggest` in a terminal). Your words, your country and the names of the podcasts you follow go to it, never a feed's address. With Podcasts › Read off in Access, the names stay here too.
- **Every podcast shown is a real one:** what Claude names is looked up in Apple's directory, and what isn't there is left out.
- **In any conversation** Claude can search, subscribe, unsubscribe, put an episode in Up Next or play it, each with Undo. Settings › Claude › Access › Podcasts says which.
- **With the computer off,** [Ask Claude on the Hub](../../docs/hub.md) does the same but for playing and unsubscribing.

## Commands

```sh
podcasts search night baker          # --country FI, --limit N
podcasts suggest calm science        # Claude's picks for what you like; --country FI
podcasts show ADDRESS                # a podcast and its episodes, without subscribing
podcasts subscribe ADDRESS           # a feed's or Apple Podcasts address, or the number search shows
podcasts unsubscribe NAME            # what you have heard stays, if you subscribe again
podcasts list                        # the subscriptions, and why a feed fails
podcasts new                         # the last two weeks' episodes you haven't heard; --days N
podcasts queue                       # Up Next; queue add EPISODE [--first], remove, move EPISODE 1, clear
podcasts place EPISODE 12:30         # how far you are; without a time, tells it
podcasts played EPISODE              # heard: out of Up Next. unplayed: not heard
podcasts now EPISODE                 # this one plays now; a half-heard one before it goes first in Up Next
podcasts fetch                       # the feeds now
podcasts download EPISODE            # onto this computer; --remove takes it away. downloads lists them
podcasts play                        # the window: go on with what played last; pause, toggle
```

EPISODE is the code at the start of its line. Each takes `--json`. `--feed ADDRESS` names an episode of a podcast you
don't subscribe to.

## Limits

- A podcast's 300 newest episodes show, with the first 1000 characters of their notes.
- A feed that needs a user name and password isn't taken; a private address with a code in it is. It is kept in files only you can read, on each device and on the Hub.
- The Hub fetches from the public web only: with one, a feed on your local network comes with `podcasts fetch`, run on each computer that is to play it.

Your data is in `~/.local/share/nightdrive/podcasts`.

Needs: python3, python3-gobject, ffmpeg, jq; Claude Code for For you
