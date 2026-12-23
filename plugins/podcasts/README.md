# Podcasts

Your podcasts, in step on every device: subscriptions, new episodes, Up Next, and how far you are in each.

This is its first part, a command. The window, the phone's side in Companion and Claude's tools come next.

- **Finding one:** `podcasts search` looks in Apple's podcast directory (your words and country go there, no account). Any podcast's feed address works too, and so does its Apple Podcasts address.
- **With a [Hub](../../docs/hub.md#podcasts):** it fetches the feeds about once an hour, also while your computers are off, and carries everything between your devices. An episode goes on from where you last listened.
- **Without one:** this computer fetches them every hour.
- **When a new episode comes:** nothing pops up. A [rule](../../docs/signals.md) can act on it: `podcast.episode`.

## Commands

```sh
podcasts search night baker          # --country FI, --limit N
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
```

EPISODE is the code at the start of its line. Each takes `--json`. `--feed ADDRESS` names an episode of a podcast you
don't subscribe to.

## Limits

- A podcast's 300 newest episodes show, with the first 1000 characters of their notes.
- A feed that needs a user name and password isn't taken; a private address with a code in it is. It is kept in files only you can read, on each device and on the Hub.
- The Hub fetches from the public web only: with one, a feed on your local network comes with `podcasts fetch`.

Your data is in `~/.local/share/nightdrive/podcasts`.

Needs: python3
