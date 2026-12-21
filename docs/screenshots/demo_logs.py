"""Logs' part of demo-home.py's made-up home (#5599): a Laravel shop's log under ~/Projects, and stand-ins for the
journal, systemd and the container engines in ~/.local/bin, so the window shows none of this computer's own logs,
units or containers.

The README picture (testwin at 1200x780, scale 2, then resized to 1600x1040):
  testwin --keep --fill HOME -- qs -p plugins/logs/app, then `testwin ipc NAME call logs openSource
  file:~/Projects/shop/storage/logs/laravel.log ""`, then the failed job's
  trace opened (`testwin keys NAME G k k k k k k o`)

testwin puts a --fill home's own ~/.local/bin first in PATH and keeps its made-up commands there, so Logs' journalctl,
systemctl, podman and docker are these. The stand-in journal is written as seconds ago and dated when it is read,
so a picture taken any time later still looks current; following (-f) gives nothing more.
"""
import datetime as dt
import json
from pathlib import Path

LARAVEL = "Projects/shop/storage/logs/laravel.log"

# seconds ago, level, message, context or trace
SHOP = [
    (5200, "INFO", "Deploy 2027.01.3 finished in 41 s", ""),
    (4900, "INFO", "Queue worker started: default, mail", ""),
    (4400, "INFO", "Order 10481 placed", '{"total":"42.00","items":2}'),
    (3400, "INFO", "Order 10482 placed", '{"total":"64.90","items":3}'),
    (3100, "INFO", "Payment captured for order 10482", '{"provider":"example-pay"}'),
    (2700, "DEBUG", "Cache warmed: catalogue, 412 products", ""),
    (2300, "WARNING", "Stock for SKU WS-0211 is below 5", '{"sku":"WS-0211","left":3}'),
    (1900, "INFO", "Order 10483 placed", '{"total":"129.00","items":1}'),
    (1500, "INFO", "Newsletter queued for 1 204 subscribers", ""),
    (1100, "ERROR", "Connection refused while sending the receipt for order 10483", None),
    (900, "INFO", "Retrying job SendReceipt (attempt 2 of 3)", '{"order":10483}'),
    (700, "INFO", "Receipt for order 10483 sent", ""),
    (420, "WARNING", "Slow query: 1.8 s on orders", '{"sql":"select * from orders where status = ?"}'),
    (200, "INFO", "Order 10484 placed", '{"total":"18.50","items":2}'),
    (90, "DEBUG", "Scheduler ran: prune-carts, 37 carts removed", ""),
]
TRACE = """{"exception":"[object] (Symfony\\\\Component\\\\Mailer\\\\Exception\\\\TransportException(code: 0): \
Connection refused at /home/alex/Projects/shop/vendor/symfony/mailer/Transport/Smtp/Stream/SocketStream.php:154)
[stacktrace]
#0 /home/alex/Projects/shop/vendor/symfony/mailer/Transport/Smtp/SmtpTransport.php(260): SocketStream->initialize()
#1 /home/alex/Projects/shop/vendor/symfony/mailer/Transport/Smtp/SmtpTransport.php(197): SmtpTransport->start()
#2 /home/alex/Projects/shop/vendor/laravel/framework/src/Illuminate/Mail/Mailer.php(584): SmtpTransport->send()
#3 /home/alex/Projects/shop/app/Jobs/SendReceipt.php(38): Illuminate\\\\Mail\\\\Mailer->send()
#4 /home/alex/Projects/shop/vendor/laravel/framework/src/Illuminate/Queue/CallQueuedHandler.php(127): \
App\\\\Jobs\\\\SendReceipt->handle()
#5 /home/alex/Projects/shop/vendor/laravel/framework/src/Illuminate/Queue/Worker.php(442): CallQueuedHandler->call()
#6 /home/alex/Projects/shop/artisan(35): Illuminate\\\\Foundation\\\\Console\\\\Kernel->handle()
#7 {main}
"}"""

# a user unit, seconds ago, journald's priority, message (the system journal is empty)
JOURNAL = [
    ("nightdrive-mail-sync.service", 3300, 6, "Synced 12 messages in 2 folders"),
    ("nightdrive-hub.service", 3000, 6, "Hub: 3 devices connected"),
    ("pipewire.service", 2600, 4, "Device 'USB Audio' has no default route"),
    ("nightdrive-backup.service", 2100, 6, "Backup finished: 1 240 files changed"),
    ("nightdrive-mail-sync.service", 1500, 6, "Synced 4 messages in 1 folder"),
    ("syncthing.service", 900, 6, "Folder Photos is up to date"),
    ("nightdrive-mail-sync.service", 300, 3, "IMAP: connection reset, retrying in 30 s"),
    ("nightdrive-mail-sync.service", 240, 6, "Synced 2 messages in 1 folder"),
]
UNITS = sorted({u for u, *_ in JOURNAL} | {"nightdrive-backup.timer"})

JOURNALCTL = """#!/usr/bin/env python3
# A stand-in journalctl for demo pictures (docs/screenshots/demo_logs.py): the made-up journal beside it, dated now
import json, os, sys, time
a = sys.argv[1:]
n = int(a[a.index("-n") + 1]) if "-n" in a else 10
unit = a[a.index("-u") + 1] if "-u" in a else None
now = time.time()
rows = json.load(open(os.path.join(os.path.dirname(os.path.realpath(__file__)), "demo-journal.json")))
rows = [r for r in rows if "--user" in a and unit in (None, r["unit"])][-n:]
for i, r in enumerate(rows):
    print(json.dumps({"__REALTIME_TIMESTAMP": str(int((now - r["ago"]) * 1e6)), "PRIORITY": str(r["prio"]),
                      "_SYSTEMD_USER_UNIT": r["unit"], "_PID": "1000", "MESSAGE": r["msg"], "__CURSOR": f"demo{i}"}))
sys.stdout.flush()
if "-f" in a:
    time.sleep(1e9)
"""

SYSTEMCTL = """#!/bin/sh
# A stand-in systemctl for demo pictures (docs/screenshots/demo_logs.py): the made-up units, and nothing else
case " $* " in *" list-units "*|*" list-unit-files "*) ;; *) exit 1 ;; esac
case " $* " in *" --user "*) ;; *) exit 0 ;; esac
cat <<'EOF'
{units}
EOF
"""

NO_ENGINE = """#!/bin/sh
# A stand-in container engine for demo pictures (docs/screenshots/demo_logs.py): no containers
exit 125
"""


def logs(home, now=None):
    home, now = Path(home), now or dt.datetime.now()
    log = home / LARAVEL
    log.parent.mkdir(parents=True, exist_ok=True)
    lines = []
    for ago, level, msg, ctx in SHOP:
        at = (now - dt.timedelta(seconds=ago)).strftime("%Y-%m-%d %H:%M:%S")
        lines.append(f"[{at}] production.{level}: {msg} {TRACE if ctx is None else ctx} ")
    log.write_text("\n".join(lines) + "\n")
    bin_ = home / ".local/bin"
    bin_.mkdir(parents=True, exist_ok=True)
    (bin_ / "demo-journal.json").write_text(json.dumps(
        [{"unit": u, "ago": ago, "prio": p, "msg": m} for u, ago, p, m in JOURNAL]))
    for name, body in (("journalctl", JOURNALCTL), ("systemctl", SYSTEMCTL.replace("{units}", "\n".join(UNITS))),
                       ("podman", NO_ENGINE), ("docker", NO_ENGINE)):
        (bin_ / name).write_text(body)
        (bin_ / name).chmod(0o755)
