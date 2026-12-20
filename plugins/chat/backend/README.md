# Chat's connection

Chat speaks to one thing only: a [soju](https://codeberg.org/emersion/soju) bouncer, on this computer (later the Hub
too), which stays on the networks and keeps the history and the read markers. #5148 tried it; #5149 put the window on
it.

- `chatd.py`: what the window runs (`app/IrcChat.qml`). JSON lines both ways: commands on stdin (`start`, `join`,
  `part`, `send`, `seen`, `talk`, `close`, `older`, `search`, `around`, `server`, `unserver`, `directory`, `reserve`, `code`, `dismiss`, `password`, `rename`, `about`, `who`), events on
  stdout (`hello`, `status`, `joined`, `parted`, `topic`, `names`, `member`, `away`, `here`, `msg`, `history`,
  `older`, `found`, `around`, `marker`, `conversation`, `failed`, `directory`, `networks`, `server`, `unserver`, `reserve`, `account`, `password`, `nick`,
  `renamed`, `about`, `realnames`). It
  keeps the nickname and the conversations closed (`state.json`) and the search's list (`directory.json`, fetched
  straight from the networks with `list_direct`, at most once a day) in `~/.local/share/nightdrive/chat`.
- `directory.py`: the search's list, a part of chatd: every network's channels with `list_direct`, at most once a day,
  and at once for a server just added or a network `networks.json` gained since the list was kept (#5221).
- `network.py`: one thread per network, a Session bound to it; every line read tells the window what changed. It
  also tells what the network calls one (`nick`: a name taken there) and takes another (`rename`).
- `history.py`: a conversation's history a page at a time (#5234): the latest 100 on opening, back to the read marker
  when it is older (at most 1000), and the page before the oldest line shown when the window scrolls to the top.
- `search.py`: a conversation's messages searched (#5534) with soju's own search (`soju.im/search`, all it keeps, newest
  first, no index of Chat's), and `around`: a hit older than the window's lines with every line up to them (BETWEEN), so
  the window's history stays whole. Also `chat search TARGET WORDS [--json]` from a terminal.
- `reserve.py`: a nickname reserved through NickServ for the user (#5158), as `networks.json`'s `reserve` says the
  network does it (a mailed code, a link, a web page, none). soju keeps the REGISTER's password as the network's SASL
  login by itself; NickServ's lines never reach the window.
- `soju_service.py`: soju in Chat's folder, started as the transient user unit `nightdrive-chat-soju` (without systemd,
  in a session of its own), and the account Chat logs in with.
- `hubconf.py`: what every computer shares through the Hub (#5164), `~/.local/share/nightdrive/chat-hub`, the Hub's
  collection `chat` (config/hub/lib/chat_rule.py): `hub.json` (the Hub's soju: with it chatd connects there over TLS
  instead of starting its own), `settings.json` (muted), `about.json` (one's description, #5222), `servers.json` (one's own servers: `servers.py`, #5200), `push/<host>.json` (Companion's key and the phones'
  subscriptions, for the Hub's notifier).
- `move.py`: this computer's own soju moved to the Hub's once (networks, SASL logins from `names.json`, channels,
  read markers), then stopped and marked `soju/moved`; `hub setup … chat on` copies the database whole instead.
- `ops.py`: a channel's operators (#5202), from NAMES's marks and MODE +o / -o, as `names`'s `ops` for the
  people panel's Ops.
- `realname.py`: one's short description and others' (#5220), IRC's realname: what is hidden as saying nothing, one's own
  cleaned, the lines that carry them (SETNAME, WHO) and the commands (who, about) for network.py and chatd.py.
- `mention.py`: what notifies (a line naming you, one person's line), for chatd's signals and the Hub's notifier.
- `watch.py`: the top bar's Chat icon and menu (#5280), with the window closed too: a client of soju of its own (the
  unit `nightdrive-chat-watch`, `chat watch`) that reads each conversation's read marker and the lines after it, follows
  the markers as any device moves them, and writes `~/.local/state/nightdrive/chat/unseen.json`, refreshing the bar's
  module as its dot changes. It never starts soju: with this computer's stopped it says "off" and keeps what it had.
- `unseen.py`: its rule, mention.py's lines after the read marker or one's own last line (`unseen_test.py`).
- `networks.json`: the networks Chat knows, what others see of the computer there, the first start's places.
- `ircclient.py`: the client. `Bouncer` lists and adds networks; `Session` is bound to one network (channels,
  history, the people one has talked with, send, read markers, search, the network's LIST); `list_direct` asks a
  network for its channels without soju. A CLI for trying it by hand: `ircclient.py --help`.
- `testnet.py`: two Ergo test networks and a soju in a temporary folder, all on loopback; alone it starts them and
  waits. TestA verifies a reserved name by mail, to `testmail.py`'s sink (with `--keep DIR`, also `DIR/mail/`). The window on it: `CHAT_ADDR=unix:<its socket> CHAT_USER=tester CHAT_PASSWORD=testpass
  CHAT_NETWORKS=<a networks.json of its ports> CHAT_HOME=<a folder> qs -p ../app` (in `nightdrive testwin`).
- `watch_test.py`: the watcher on testnet's soju (unseen before and after it starts, cleared from another client).
- `search_test.py`: an old line the window never loaded found and reached, and `chat search --json`, on testnet's soju.
- `ircclient_test.py`, `chatd_test.py`, `hubchat_test.py` (two computers on a TLS soju, the move), `kept_test.py` (the
  channels soju keeps with Chat closed): the client and chatd against it. They skip themselves without the programs (CI).
- `build-poc.sh`: builds soju and Ergo from pinned tags into `~/.cache/nightdrive/chat/bin` (Go ≥ 1.26 and gcc).

## Testing

A test on a real network shows up to real people (#5221's test user joined QuakeNet's #pulina). So:
- Test against `testnet.py`'s Ergo and soju wherever a real network isn't the point.
- On a real network, join only a made-up channel no one is on (`#nd-test-<random>`), checked empty first (`LIST` or
  `NAMES` for it), and part it at the end. Use a throwaway nick, and send nothing to a real channel or person.
- To check that the search finds a real channel, its `LIST` result is enough: don't join it.

## What a client has to know

- soju has no mode that carries several networks over one connection. One connection lists them
  (`BOUNCER LISTNETWORKS`); chatting on one takes a connection bound to it (`BOUNCER BIND id` before `CAP END`).
  Chat keeps one per network it has channels on.
- soju keeps the channels it joins again by itself (BouncerServ's `channel status`; on a connection bound to a network,
  only that network's) from a client's JOIN, and drops one only on a client's PART: closing or killing Chat leaves them.
  A channel the network put one on (Ergo's multiclient, a second login of the account) isn't kept: JOIN it all the same.
- One's own message comes back (echo-message) a moment before soju has stored it, so `CHATHISTORY` right after a
  send may not have it yet: show the echo, don't reread.
- soju 0.11's `SEARCH` wants `in=<target>`: searching everything is a loop over `CHATHISTORY TARGETS`.
- `CHATHISTORY TARGETS` gives the channels and people with messages, newest first: the sidebar's private
  conversations come from there.
- A message to a nickname nobody has gets `401` back, passed on by soju: nothing is kept for later.
- soju reads one's own `PRIVMSG NickServ :REGISTER <password> <email>` (and IDENTIFY) and saves it as the network's
  SASL PLAIN login, so the next connection logs in by itself. Its echo carries the password: never show it.
- A network without SASL (OFTC) never uses that login: `network update <name> -connect-command "PRIVMSG NickServ
  :IDENTIFY …"` makes soju identify on each connection instead (it reconnects the network once).
- A name taken upstream gets a `_` from soju; a `NICK` from a bound client changes it upstream and in soju's network.
- One's realname (#5220): a bound client's `SETNAME` is stored as the network's and passed on where the network has
  `setname` (else soju connects there again to give it). soju 0.11 stores it but keeps the old one in memory:
  `LISTNETWORKS` says the old until soju restarts, and a BouncerServ `network update` (OFTC's connect-command) puts the
  old back, as does soju's next connection to the network. The SETNAME soju sends a bound client then has the one in
  use; Chat gives its own again (once) where they differ.
- soju answers a channel's `WHO` from its cache once it has one; `extended-join` and `setname` keep others' realnames
  current after that, so Chat asks `WHO` once per channel or person a connection, when the window shows them.
- soju sends Web Push only to public addresses (it refuses loopback and private ones), so a receiver on this computer
  can't take them.
