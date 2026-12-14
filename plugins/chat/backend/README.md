# Chat's connection (a trial)

Chat speaks to one thing only: a [soju](https://codeberg.org/emersion/soju) bouncer, on this computer or the Hub,
which stays on the networks, keeps the history and the read markers. This folder is the trial of that (#5148), for
the task that connects the window to it (#5149). Nothing here runs on its own or ships yet.

- `ircclient.py`: the client. `Bouncer` lists and adds networks; `Session` is bound to one network (channels,
  history, the people one has talked with, send, read markers, search, the network's LIST); `list_direct` asks a
  network for its channels without soju. A CLI for trying it by hand: `ircclient.py --help`.
- `testnet.py`: two Ergo test networks and a soju in a temporary folder, all on loopback; alone it starts them and
  waits.
- `ircclient_test.py`: the client against them. It skips itself without the programs (CI).
- `build-poc.sh`: builds soju and Ergo from pinned tags into `~/.cache/nightdrive/chat/bin` (Go ≥ 1.26 and gcc).

## What a client has to know

- soju has no mode that carries several networks over one connection. One connection lists them
  (`BOUNCER LISTNETWORKS`); chatting on one takes a connection bound to it (`BOUNCER BIND id` before `CAP END`).
  Chat keeps one per network it has channels on.
- One's own message comes back (echo-message) a moment before soju has stored it, so `CHATHISTORY` right after a
  send may not have it yet: show the echo, don't reread.
- soju 0.11's `SEARCH` wants `in=<target>`: searching everything is a loop over `CHATHISTORY TARGETS`.
- `CHATHISTORY TARGETS` gives the channels and people with messages, newest first: the sidebar's private
  conversations come from there.
- A message to a nickname nobody has gets `401` back, passed on by soju: nothing is kept for later.
- soju sends Web Push only to public addresses (it refuses loopback and private ones), so a receiver on this computer
  can't take them.
