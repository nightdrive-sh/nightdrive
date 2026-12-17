# Chat on the Hub's machine

`nightdrive hub setup USER@HOST|here chat on|off` (docs/hub.md › Chat on the Hub, #5164) puts Chat's soju beside the
Hub, so every computer's Chat shares one connection that stays up while they are off.

- `hubsetup.py`: the command, Ask's way (config/hub/ask/install.py): a look first, a yes, then soju built here
  (`build-soju.sh`) and copied with this checkout's code to `~/.local/share/nightdrive/hub-chat`, this computer's own
  soju's database moved there when the Hub's has none, the user unit `nightdrive-hub-chat`, `tailscale serve
  --tls-terminated-tcp=6697` (sudo), and `hub.json` in Chat's shared folder (`../backend/hubconf.py`).
- `hubupdate.py`: `chat update`, and `nightdrive update`'s step: hub.json says which commit the Hub's soju was built
  from and where `chat on` reached it; when build-poc.sh's pin is a newer tag (never back), soju is built again here, renamed over the old
  pair there and restarted (ssh in BatchMode from update; a failure is listed with the command, #5188).
- `build-soju.sh`: soju from its pinned tag, pure Go (`-tags moderncsqlite`, no cgo), for the Hub's architecture,
  with its `LICENSE` and a `SOURCE` that says where its source is. Unmodified (AGPL-3.0, #5148 § 7).
- `service.py`: the unit's program: soju as its child (a Unix socket, and a loopback port behind the serve), the
  account's password from `password`, and the notifier.
- `notifier.py`: one Session per network; a mention or a private line waits a minute and goes to the phone through
  Companion's relay with the key of the computer whose subscription it is (`push/<host>.json`, read from the Hub's
  data folder), unless a device read it meanwhile or it is muted; each line once (`notified.json`).
- Tests: `hubsetup_test.py` (a fake machine; `chat update` too), `notifier_test.py` (subscriptions; against testnet.py's soju).
