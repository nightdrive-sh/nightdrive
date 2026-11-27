# Signals

Nightdrive's events go into one stream, the signal bus: the computer is about to sleep, mail came, a session waits for
you, a download finished. You can follow it in a terminal, your scripts can send to it, and rules and Claude will act
on it ("before I put the computer to sleep, remind me to…"). For now the bus and its commands are here, and nothing
sends to it yet but you: the desktop's own signals come in the next steps.

```sh
nightdrive signals watch                 # every signal from now on, as it comes (Ctrl+C stops)
nightdrive signals watch 'mail.*'        # only these: a * stands for a word, the last one for the rest
nightdrive signals emit user.hello name=Matti count:=3
```

## Commands

| Command | |
| --- | --- |
| `signals watch [PATTERN…] [--json]` | Every signal from now on: its time, topic, data and sender. `?` before a topic marks one that isn't in the catalogue (a typo, or a script's own). Waits for the bus if it isn't running. `--json`: each signal as a JSON line, for `jq` |
| `signals emit TOPIC [KEY=VALUE…]` | Sends one. `KEY=VALUE` is text, `KEY:=JSON` a number, `true` or a list; `--json '{…}'` gives the data whole. `--state` makes it a state (below), `--src NAME` says who sent it (`cli`), `-q` stays quiet when the bus isn't running. Never waits: with no bus it fails at once (exit 1) |
| `signals recent [-n N] [PATTERN…] [--json]` | The last N (50) the bus remembers |
| `signals state [PATTERN…] [--json]` | Each state's latest value |
| `signals list [PATTERN…] [--json]` | The catalogue: every signal Nightdrive sends, what it means and its data |

Your own scripts use `user.*` topics: `user.backup-done`, `user.build.failed`. A topic is lower case words joined by
dots (letters, digits, `-` and `_`).

## What a signal is

One JSON line: `{"v":1,"t":"mail.new","kind":"event","id":"a1b2c3d4","ts":1764246662.12,"src":"mail","data":{…}}`.
`kind` is one of

- **event**: something happened (`wake`, `mail.new`).
- **state**: a value that holds until the next one (`power.ac`, `dnd`, `place.current`). The bus keeps each one's
  latest, so `signals state` tells how things stand without waiting for a change.
- **request**: an action asked for that a rule may hold or cancel before it happens (`sleep.request`). `signals emit
  sleep.request` prints the answer, `go` (exit 0) or `cancel` (exit 1), and only asks: it doesn't sleep. With no
  bus, or no answer in 300 ms, the answer is go, so the bus can never keep a button from working. Until rules come,
  every request goes at once.

## Limits and privacy

The bus is one small process (`nightdrive-signals.service`, in the session) and nothing it does makes a sender wait:
sending a signal takes under 10 ms as a command. It remembers the last 1000 signals and the latest of each state, in
memory only: nothing is written to disk, and a restart or logging out forgets them. Each topic passes at most 20 a
second; a flood beyond that is dropped and told in its log (`journalctl --user -u nightdrive-signals`). Its sockets
in `$XDG_RUNTIME_DIR/nightdrive/` are yours only.

## For plugins and scripts

A plugin describes the signals it sends in `signals.json` beside its `mcp.json`, and they join the catalogue (core:
`config/signals/core.json`):

```json
{"signals": [{"name": "localsend.received", "kind": "event", "area": "apps-files",
              "summary": "A file came over LocalSend.", "data": {"path": "the file"},
              "examples": ["when the photos arrive from my phone"], "source": "LocalSend's receiver"}]}
```

`area` is the Access area (Settings › Claude › Access) that may read it, or `signals` for the desktop's own;
`examples` are what a person would say, so Claude can pick the signal. `nightdrive plugin check` checks the file.

A sender inside Nightdrive calls `~/.config/hypr/scripts/signals emit …`, or sends a datagram itself to
`$XDG_RUNTIME_DIR/nightdrive/emit.sock` (one JSON signal; missing fields are filled in). The stream socket
`signals.sock` takes one JSON command a line, `{"op": "emit" | "watch" | "recent" | "state" | "request", …}`
(`config/signals/broker.py` has the details).
