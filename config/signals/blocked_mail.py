"""Mail's signals as Claude may see them (signals_recent, Dashboard #3756): without the mail that Settings › Claude ›
Access › Mail keeps from Claude (its blocked senders, domains and tags, #1789). The signal of a blocked message would
tell Claude what the block hides: who wrote, the subject.

The tool names mail in options_from, so its command gets Mail's choices in NIGHTDRIVE_MCP_OPTIONS_FROM, and Mail says
which of its signals are of blocked mail (`nightmail blocked-signals`: by the message in notmuch, tags too). As with
`nightdrive notifications` (hypr/scripts/notifications), what can't be told hides: a list that can't be read, or no
answer from Mail, leaves every mail signal out.
"""
import json
import os
import subprocess

HERE = os.path.dirname(os.path.realpath(__file__))
NIGHTMAIL = os.path.join(HERE, "../../plugins/mail/bin/nightmail")
TIMEOUT = 20   # seconds: notmuch on a big database, once per call


def env_json(key):
    try:
        value = json.loads(os.environ.get(key) or "{}")
    except ValueError:
        value = None
    return value if isinstance(value, dict) else None


def is_mail(msg):
    return msg.get("t", "").startswith("mail.") and isinstance(msg.get("data"), dict)


def verdicts(mails, options):
    """Mail's answer for each signal, True for blocked; None when it can't say."""
    try:
        cmd = [NIGHTMAIL if os.path.exists(NIGHTMAIL) else "nightmail", "blocked-signals"]
        p = subprocess.run(cmd, input=json.dumps(mails, ensure_ascii=False), capture_output=True, text=True,
                           timeout=TIMEOUT,
                           env={**os.environ, "NIGHTDRIVE_MCP": "1", "NIGHTDRIVE_MCP_OPTIONS": json.dumps(options)})
        out = json.loads(p.stdout) if p.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return None
    return out if isinstance(out, list) and len(out) == len(mails) else None


def keep(signals):
    """The signals without those of blocked mail."""
    mails = [m for m in signals if is_mail(m)]
    if not mails:
        return signals
    others = env_json("NIGHTDRIVE_MCP_OPTIONS_FROM")
    options = (others or {}).get("mail") or {}
    if others is not None and not options.get("blocked"):
        return signals
    said = verdicts(mails, options) if others is not None else None
    gone = {id(m) for m, v in zip(mails, said or [True] * len(mails)) if v is not False}
    return [m for m in signals if id(m) not in gone]
