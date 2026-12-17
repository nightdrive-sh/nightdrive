#!/usr/bin/env python3
"""Desktop notifications for new mail, run after each `notmuch new` (the post-new hook `nightmail install` adds).

    notify.py            notify of new unread mail in the inbox, then tag it notified
    notify.py wait ID    show one message's notification and act on the button pressed (run detached by the above)

A notification has Reply, Reply with Claude, Archive and Delete buttons, and a click opens the message in Mail. More than MAX_EACH new messages at
once get one notification that counts them. Messages are tagged `notified` so each is announced once; mail older
than RECENT (an inbox synced for the first time) is tagged without a notification.

On Nightdrive's signal bus (#3777) each message announced one by one is a mail.inbox signal (inbox_data), and the
bus shows its notification: the catalogue's default rule (../signals.json), the same text and buttons, which the user
can mute or replace. `wait` shows it here only when no bus took the signal. Many at once are no signal of their own:
their notification is Mail's, and follows the mute of default:mail.inbox. mail.new is another signal: every arrival,
before Mail's rules file it (signal_emit.py).
"""

import email.utils
import json
import os
import shutil
import subprocess
import sys

import ids
import signal_emit

NEW = "folder:/INBOX$/ and tag:inbox and tag:unread and not tag:notified"
# Mail sent from one of your accounts to another: its Message-ID is the Sent copy's, so notmuch adds the received file
# to that message and gives it no new.tags. Tags belong to the message, not the file, so the inbox tag goes on by the
# file's folder: a file just delivered to an inbox (new/), and once only: notify tags it notified, and the file stays
# in new/ until it is read.
# The other account's Inbox and Sent are path terms (folderQuery in app/shell.qml), so its Sent shows it as before.
SELF_SENT = r"tag:sent and not tag:inbox and not tag:notified and path:/\/INBOX\/new$/"
RECENT = "date:2d.."
MAX_EACH = 3
APP = "Mail"
ICON = "nightmail"
GLYPH = "--hint=string:x-nightdrive-glyph:mail"     # what a quick task made with the card's Later shows (#4518)
NIGHTMAIL = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin", "nightmail")


def notmuch(*args):
    return subprocess.run(["notmuch", *args], capture_output=True, text=True, check=True).stdout


def detached(*args):
    """Runs this script again outside the caller: the mail sync's service would end a waiting child with itself.
    systemd-run is waited for (it returns once the unit is there): left running as a child, it could be killed with the
    oneshot service before it got there, and the notification was lost (#3326, as Tasks' were)."""
    cmd = [sys.executable, os.path.abspath(__file__), *args]
    quiet = dict(stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if shutil.which("systemd-run") and os.environ.get("XDG_RUNTIME_DIR"):
        # It starts from the user manager's environment: carry over which notmuch database this is.
        env = [f"--setenv={k}={os.environ[k]}" for k in ("NOTMUCH_CONFIG", "NOTMUCH_PROFILE", "XDG_CONFIG_HOME", "XDG_CACHE_HOME")
               if k in os.environ]
        try:
            if subprocess.run(["systemd-run", "--user", "--quiet", "--collect", *env, "--"] + cmd, timeout=20,
                              **quiet).returncode == 0:
                return
        except subprocess.TimeoutExpired:
            return   # started, probably: a second one would show it twice
        except OSError:
            pass
    subprocess.Popen(cmd, start_new_session=True, **quiet)


def name(sender):
    s = sender.split("<")[0].strip().strip('"')
    return s or sender.strip("<> ")


def announce():
    if notmuch("count", SELF_SENT).strip() != "0":
        notmuch("tag", "+inbox", "+unread", "--", SELF_SENT)
    new = json.loads(notmuch("search", "--format=json", "--output=summary", "--sort=oldest-first",
                             f"({NEW}) and {RECENT}") or "[]")
    if len(new) > MAX_EACH:
        if not signal_emit.muted("mail.inbox"):
            detached("many", str(len(new)))
    else:
        for thread in new:
            # The thread's newest unread message in the inbox: the one that is new.
            msg = notmuch("search", "--output=messages", "--sort=newest-first", "--limit=1",
                          f"thread:{thread['thread']} and ({NEW})").split()
            if msg and not tell(msg[0].removeprefix("id:")):
                detached("wait", msg[0].removeprefix("id:"))
    # Everything new is announced now, older mail stays quiet.
    if notmuch("count", NEW).strip() != "0":
        notmuch("tag", "+notified", "--", NEW)


def headers(msgid):
    # A stranger's Message-ID may hold a quote: quoted, it stays one message's id (ids.py)
    m = json.loads(notmuch("show", "--format=json", "--body=false", "--query=sexp", ids.message(msgid)))
    while isinstance(m, list):
        m = m[0]
    return m["headers"]


def inbox_data(msgid, h, thread=""):
    """mail.inbox's data: what the notification shows (the sender's name, the subject) and its buttons need (the id)"""
    return {"name": signal_emit.clean(name(h.get("From", ""))),
            "from": signal_emit.clean(email.utils.parseaddr(h.get("From", ""))[1] or h.get("From", "")),
            "subject": signal_emit.clean(h.get("Subject", "") or "(no subject)"), "id": msgid, "thread": thread}


def thread_of(msgid):
    """Its thread's id (thread:…), as mail.sent has it; "" when notmuch knows none"""
    thread = notmuch("search", "--output=threads", "--query=sexp", ids.message(msgid)).split()
    return thread[0] if thread else ""


def tell(msgid):
    """The message as mail.inbox, for the bus to show its notification; False when no bus took it"""
    return signal_emit.send("mail.inbox", inbox_data(msgid, headers(msgid), thread_of(msgid)), key=msgid)


def wait(msgid):
    h = headers(msgid)
    summary = name(h.get("From", ""))
    body = h.get("Subject", "") or "(no subject)"
    # What the card's Later keeps (#4490), as the bus's notification has it (config/signals/actions.py)
    later = ["--hint=string:x-nightdrive-open:" + json.dumps(["nightmail", "show", msgid]), GLYPH]
    # and what clears it: your reply in its thread (#4492), the template's "clear" in ../signals.json
    thread = thread_of(msgid)
    if thread:
        later.append("--hint=string:x-nightdrive-clear:"
                     + json.dumps({"topic": "mail.sent", "match": {"thread": thread}}))
    out = subprocess.run(["notify-send", "--app-name=" + APP, "--icon=" + ICON, "--hint=string:desktop-entry:nightmail",
                          *later,
                          "--action=default=Open", "--action=reply=Reply", "--action=claude=Reply with Claude",
                          "--action=archive=Archive", "--action=delete=Delete",
                          summary, body], capture_output=True, text=True).stdout.strip()
    if out == "default":
        subprocess.run([NIGHTMAIL, "show", msgid])
    elif out == "reply":
        subprocess.run([NIGHTMAIL, "reply", msgid])
    elif out == "claude":
        subprocess.run([NIGHTMAIL, "claude", msgid])
    elif out in ("archive", "delete"):
        p = subprocess.run([NIGHTMAIL, out, msgid], capture_output=True, text=True)
        if p.returncode:
            # A button's failure would show nowhere (#4713): say it where the button was
            why = (p.stderr.strip().splitlines() or [f"exit status {p.returncode}"])[-1]
            subprocess.run(["notify-send", "--app-name=" + APP, "--icon=" + ICON, GLYPH,
                            f"Couldn't {out} the message", why])


def many(n):
    out = subprocess.run(["notify-send", "--app-name=" + APP, "--icon=" + ICON, "--hint=string:desktop-entry:nightmail",
                          GLYPH, "--action=default=Open", f"{n} new messages", "In the inbox"],
                         capture_output=True, text=True).stdout.strip()
    if out == "default":
        subprocess.run([NIGHTMAIL])


def main():
    if len(sys.argv) > 2 and sys.argv[1] == "wait":
        wait(sys.argv[2])
    elif len(sys.argv) > 2 and sys.argv[1] == "many":
        many(sys.argv[2])
    else:
        announce()


if __name__ == "__main__":
    try:
        main()
    except (subprocess.CalledProcessError, OSError, ValueError) as e:
        print(f"notify.py: {e}", file=sys.stderr)
