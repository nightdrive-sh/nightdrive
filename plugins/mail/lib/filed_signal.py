"""mail.filed on Nightdrive's signal bus (docs/signals.md, Dashboard #3774): a new message your sorting rules
(rules.py, #3733) moved from the inbox into one of your folders, without a notification. classify.py calls it once a
move went through; the catalogue entry is in ../signals.json.

One datagram per message through signal_emit.send, which never waits; with no bus nothing is sent and nothing else
changes. At most signal_emit.EACH_MAX a run, as mail.new: more is an inbox synced anew, not news.
"""
import email.utils

import signal_emit


def data(account, folder, mid, sender, subject):
    name, addr = email.utils.parseaddr(sender or "")
    return {"from": signal_emit.clean(addr or sender), "name": signal_emit.clean(name), "subject":
            signal_emit.clean(subject), "folder": folder, "account": account, "id": mid}


def send(filed):
    """filed: [(account, folder, message id, From header, Subject)], the order they were moved in."""
    for entry in filed[:signal_emit.EACH_MAX]:
        signal_emit.send("mail.filed", data(*entry))
