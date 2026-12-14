#!/usr/bin/env python3
"""nightdrive-hub-chat (#5164): Chat's part on the Hub's machine, a user service beside the Hub (install.py puts it
there). It runs soju, unmodified, as its child, and the notifier (notifier.py) beside it.

- soju listens on a Unix socket in BASE/soju (the notifier's way in) and on a loopback port, which `tailscale serve
  --tls-terminated-tcp` gives the tailnet with the machine's certificate: every computer's Chat connects there.
- Its one account (soju_service.USER) has the password in BASE/password, which install.py wrote and every computer
  has in hub.json: set again at each start, so a password changed there is the one that works.
- soju stopping stops the service, and systemd starts it again (Restart=on-failure).

Usage: service.py --base DIR --data HUB_DATA [--port N]
"""

import argparse
import os
import signal
import subprocess
import sys
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "backend"))
import notifier  # noqa: E402
import soju_service  # noqa: E402

PORT = 46697          # soju's plain port on loopback, behind tailscale serve's TLS on hubconf.PORT


def account(soju, password):
    ctl = [soju_service.find("sojuctl"), "-config", soju.conf, "user"]
    r = subprocess.run(ctl + ["create", "-username", soju_service.USER, "-password", password], capture_output=True,
                       timeout=20)
    if r.returncode != 0:
        subprocess.run(ctl + ["update", soju_service.USER, "-password", password], check=True, capture_output=True,
                       timeout=20)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--base", required=True)
    ap.add_argument("--data", required=True, help="the Hub's data folder, read only")
    ap.add_argument("--port", type=int, default=PORT)
    a = ap.parse_args(argv)
    with open(os.path.join(a.base, "password")) as f:
        password = f.read().strip()
    soju = soju_service.Soju(a.base, listen=[f"irc+insecure://127.0.0.1:{a.port}"])
    os.makedirs(soju.dir, mode=0o700, exist_ok=True)
    soju._write_config()
    proc = subprocess.Popen([soju_service.find("soju"), "-config", soju.conf], cwd=soju.dir, stdin=subprocess.DEVNULL)
    signal.signal(signal.SIGTERM, lambda *_: (proc.terminate(), sys.exit(0)))
    soju._wait(lambda: soju.answering() and soju.answering(soju.admin), "soju")
    account(soju, password)
    stop = threading.Event()
    n = notifier.Notifier(soju.addr, soju_service.USER, password, a.data, a.base)
    threading.Thread(target=n.run, kwargs={"stop": stop}, daemon=True).start()
    code = proc.wait()
    stop.set()
    print(f"soju stopped ({code})", flush=True)
    return code or 1


if __name__ == "__main__":
    sys.exit(main())
