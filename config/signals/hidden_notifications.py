"""notification.received as Claude may see it (signals_recent, Dashboard #3769): the same notifications
`nightdrive notifications` keeps from Claude (hypr/scripts/notifications' for_claude), so the bus is no way around it.

- Access › Notifications › "Apps whose notifications Claude doesn't see" (#1789): the tool names notifications in
  options_from, and the list comes in NIGHTDRIVE_MCP_OPTIONS_FROM. An app on it is left out by its name, as there.
- Mail's own notifications of mail Access › Mail keeps from Claude: Mail says which (`nightmail
  blocked-notifications`, by the sender's name and the subject it shows).
- What can't be told hides, as in blocked_mail.py: options that can't be read leave every notification out, and no
  answer from Mail every one of Mail's.
"""
import json
import os
import subprocess
from datetime import datetime

import blocked_mail

TOPIC = "notification.received"
MAIL_APP = "mail"   # Nightdrive Mail's notifications (plugins/mail/lib/notify.py's APP), in lower case


def is_notification(msg):
    return msg.get("t") == TOPIC and isinstance(msg.get("data"), dict)


def app(msg):
    return str(msg["data"].get("app") or "").lower()


def mail_verdicts(mails, options):
    """Mail's answer for each of its notifications, True for blocked mail; None when it can't say. Mail reads the
    rows `nightdrive notifications list --json` gives: summary (the sender's name), body (the subject), time."""
    rows = [{"summary": m["data"].get("summary", ""), "body": m["data"].get("body", ""),
             "time": datetime.fromtimestamp(m.get("ts") or 0).astimezone().isoformat(timespec="seconds")}
            for m in mails]
    try:
        cmd = [blocked_mail.NIGHTMAIL if os.path.exists(blocked_mail.NIGHTMAIL) else "nightmail",
               "blocked-notifications"]
        p = subprocess.run(cmd, input=json.dumps(rows, ensure_ascii=False), capture_output=True, text=True,
                           timeout=blocked_mail.TIMEOUT,
                           env={**os.environ, "NIGHTDRIVE_MCP": "1",
                                "NIGHTDRIVE_MCP_OPTIONS": json.dumps(options)})
        out = json.loads(p.stdout) if p.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return None
    return out if isinstance(out, list) and len(out) == len(mails) else None


def keep(signals):
    """The signals without the notifications Access keeps from Claude."""
    notes = [m for m in signals if is_notification(m)]
    if not notes:
        return signals
    others = blocked_mail.env_json("NIGHTDRIVE_MCP_OPTIONS_FROM")
    apps = ((others or {}).get("notifications") or {}).get("apps") or []
    if others is None or not isinstance(apps, list):
        gone = {id(m) for m in notes}
    else:
        hidden = {str(a).lower() for a in apps}
        gone = {id(m) for m in notes if app(m) in hidden}
        mail = others.get("mail") or {}
        mails = [m for m in notes if id(m) not in gone and app(m) == MAIL_APP]
        if mail.get("blocked") and mails:
            said = mail_verdicts(mails, mail)
            gone |= {id(m) for m, v in zip(mails, said or [True] * len(mails)) if v is not False}
    return [m for m in signals if id(m) not in gone]
