#!/usr/bin/env python3
"""Writing side of Nightdrive Mail: reply templates, sending and drafts.

    compose.py accounts                the accounts as JSON: {"accounts": [{id, name, address, maildir, signature}]}
    compose.py reply MSGID [all]       a reply's fields as JSON: to, cc, subject, in_reply_to, references, body
    compose.py forward MSGID           a forward's fields as JSON: subject, body and the message's attachments
    compose.py resume MSGID            a saved draft's fields as JSON, to write on (draft_id is the draft)
    compose.py send [JSON]             send the message, then file a copy in Sent (JSON from stdin when not given)
    compose.py draft [JSON]            file the message in Drafts (JSON from stdin when not given)
    compose.py suggest MSGID [HINT]    Claude's reply to the thread up to MSGID, as {"text": ..., "read": messages read}
    compose.py write TEXT [ACCOUNT]    Claude writes out TEXT (the selection) as a reply, reading nothing else: {"text"}

reply, forward and resume say which account the message came to ("account": the one whose folder under ~/Mail it is
in), and send and draft use the account the JSON names. JSON holds account, to, cc, bcc, subject, body, attachments (file
paths) and, for a reply, in_reply_to and references (calendar: an invitation's answer, an iTIP REPLY); draft_id is
the copy saved in Drafts before, which a new save or sending removes, with copies, those a save may have left (filing.py;
new_id: the id a new one is to have). A forward's or a draft's attachments are copied
out of the message into ~/.cache/nightmail/parts/ first, so a message is always built from files. Every command prints one JSON object;
failures are {"error": "..."}, so the window can show them.

The accounts are read from ~/.config/nightmail/account.conf, one section each ([account] alone for one account):

    [account example]
    name = Your Name
    address = you@example.com
    smtp = mail.example.com:465
    user = login@example.com
    password-cmd = secret-tool lookup service example user login@example.com
    sent = example/Sent
    drafts = example/Drafts
    maildir = example                 (optional: the account's folder under ~/Mail; by default the one sent is in)
    all-mail = yes                    (optional: Archive is Gmail's All Mail, which move.py only copies out of)
    signature = Your Name             (optional: added to new messages and replies after a "-- " line; more lines indented)
      Example Ltd
    suggest-model = sonnet            (optional: the Claude model that writes suggested replies)
"""

import configparser
import email
import email.policy
import hashlib
import json
import mimetypes
import os
import re
import shlex
import smtplib
import ssl
import subprocess
import sys
import tempfile
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid, parseaddr, parsedate_to_datetime

import blanks
import filing
import ids
import newfile
import recipients
import textparts

CONFIG = os.path.join(os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config")), "nightmail", "account.conf")
PARTS = os.path.join(os.environ.get("XDG_CACHE_HOME", os.path.expanduser("~/.cache")), "nightmail", "parts")
SMTP_TIMEOUT = 30  # seconds
EX_TEMPFAIL = 75   # notmuch new: a file was renamed while it scanned (mbsync syncing), the rest is indexed


def accounts():
    """The accounts in the order of the file, as {id: section}. An account's id is its section's NAME, or its folder."""
    cp = configparser.ConfigParser(interpolation=None)
    if not cp.read(CONFIG):
        raise SystemExit(json.dumps({"error": f"No account: {CONFIG} is missing"}))
    out = {}
    for sec in cp.sections():
        if sec == "account" or sec.startswith("account "):
            acc = cp[sec]
            if not acc.get("maildir"):
                sent = acc.get("sent", "")
                acc["maildir"] = sent.split("/")[0] if "/" in sent else ""
            out[sec.partition(" ")[2].strip() or acc["maildir"] or "account"] = acc
    if not out:
        raise SystemExit(json.dumps({"error": f"No [account] in {CONFIG}"}))
    return out


def account(name=None):
    """The named account, or the first one."""
    accs = accounts()
    return accs.get(name) or next(iter(accs.values()))


def account_id(msgid):
    """The account a message belongs to: the one whose folder under ~/Mail holds its file."""
    root = subprocess.run(["notmuch", "config", "get", "database.path"], capture_output=True, text=True).stdout.strip()
    files = subprocess.run(["notmuch", "search", "--output=files", "--exclude=false", "--query=sexp", ids.message(msgid)],
                           capture_output=True, text=True, check=True).stdout.split("\n")
    accs = accounts()
    for path in filter(None, files):
        top = os.path.relpath(path, root).split(os.sep)[0]
        for name, acc in accs.items():
            if acc["maildir"] == top:
                return name
    return next(iter(accs))


def signature(acc):
    """The signature as Mail signs with it: the "-- " separator line, then the account's text (signature.py's: one
    already in the file isn't doubled), so mail programs know it and leave it out of a reply's quote."""
    lines = acc.get("signature", "").strip().split("\n")
    if lines[0].rstrip() == "--":
        lines = lines[1:]
    sig = "\n".join(lines).strip()
    return "-- \n" + sig if sig else ""


def plain_text(parts):
    """The message's text from notmuch's JSON body: every text part, as the read view shows it (textparts.py)."""
    return textparts.text(parts)


def reply(msgid, to_all):
    aid = account_id(msgid)
    acc = account(aid)
    out = subprocess.run(["notmuch", "reply", "--format=json", "--reply-to=" + ("all" if to_all else "sender"),
                          "--query=sexp", ids.message(msgid)], capture_output=True, text=True, check=True).stdout
    data = json.loads(out)
    h, orig = data["reply-headers"], data["original"]
    when = parsedate_to_datetime(orig["headers"]["Date"]).strftime("%a %d %b %Y, %H:%M") if orig["headers"].get("Date") else ""
    name, addr = parseaddr(orig["headers"].get("From", ""))
    # The text is read from the file, as notmuch reply leaves an HTML part's text out, and a message's text may be
    # several parts, plain and HTML in turn (#4923). Its blank lines are tidied as the read view shows them
    # (blanks.py): no long runs of ">" lines from a newsletter's padding.
    quoted = "\n".join(">" + line if line.startswith(">") else "> " + line if line else ">" for line in blanks.tidy(body_text(parsed(msgid))).split("\n"))
    return {
        "to": h.get("To", ""),
        "cc": h.get("Cc", ""),
        "subject": h.get("Subject", ""),
        "in_reply_to": h.get("In-reply-to", ""),
        "references": h.get("References", ""),
        "body": f"\n\n{signed(acc)}On {when}, {name or addr} wrote:\n{quoted}\n",
        "account": aid,
    }


def signed(acc):
    """The signature and the gap after it, above a quote or a forwarded message."""
    sig = signature(acc)
    return sig + "\n\n" if sig else ""


def parsed(msgid):
    """The message as an email.message.EmailMessage, read from its file."""
    files = subprocess.run(["notmuch", "search", "--output=files", "--exclude=false", "--query=sexp", ids.message(msgid)],
                           capture_output=True, text=True, check=True).stdout.split("\n")
    with open(next(p for p in files if p and os.path.exists(p)), "rb") as fh:
        return email.message_from_binary_file(fh, policy=email.policy.default)


def part_bytes(part):
    """An attachment's bytes. A message attached (message/rfc822, .eml) has no payload to decode, only the message
    inside: its own bytes as they came, so it opens as it was sent rather than as an empty file."""
    data = part.get_payload(decode=True)
    if data is not None:
        return data
    raw = part.as_bytes(policy=part.policy.clone(refold_source="none", max_line_length=0))
    for gap in (b"\r\n\r\n", b"\n\n"):
        if gap in raw:
            return raw.split(gap, 1)[1]
    return b""


def attachments(msgid, msg):
    """Copies the message's attachments to files of their own and returns their paths: clean names (newfile.py's: no
    path, at most 200 bytes), and two of the same name as "name" and "name (2)", so neither replaces the other."""
    folder = os.path.join(PARTS, hashlib.sha1(msgid.encode()).hexdigest()[:12])
    paths, taken = [], set()
    for part in msg.iter_attachments():
        ext = mimetypes.guess_extension(part.get_content_type()) or ""
        name = newfile.clean_name(part.get_filename() or "", "attachment" + ext)
        stem, dot = os.path.splitext(name)
        n = 1
        while name in taken:
            n += 1
            name = f"{stem} ({n}){dot}"
        taken.add(name)
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, name)
        with open(path, "wb") as fh:
            fh.write(part_bytes(part))
        paths.append(path)
    return paths


def content(part):
    """A text part's text; one in a charset Python doesn't know (x-unknown) as UTF-8 with what doesn't fit replaced,
    as unsubscribe.body reads it, rather than no reply or forward at all."""
    try:
        return part.get_content()
    except LookupError:
        return (part.get_payload(decode=True) or b"").decode("utf-8", "replace")


def body_text(msg, forwards=True):
    """The text of a message read from its file: all its text parts, not only the first (#4923). forwards=False for a
    draft: a message it attaches is a file the user added, not its text, or each save and resume would add it again."""
    return textparts.text([textparts.tree(msg, content, forwards)])


def forward(msgid):
    aid = account_id(msgid)
    msg = parsed(msgid)
    subject = str(msg.get("Subject", ""))
    header = "\n".join(f"{k}: {msg[k]}" for k in ("From", "Date", "Subject", "To", "Cc") if msg.get(k))
    return {
        "subject": subject if subject.lower().startswith(("fwd:", "fw:")) else "Fwd: " + subject,
        "body": f"\n\n{signed(account(aid))}---------- Forwarded message ----------\n{header}\n\n{body_text(msg).rstrip()}\n",
        "attachments": attachments(msgid, msg),
        "account": aid,
    }


def resume(msgid, msg=None):
    """msg: the draft already read (drafts.py sends the copy it compared), else it is read from its file."""
    msg = parsed(msgid) if msg is None else msg
    return {
        "to": str(msg.get("To", "")),
        "cc": str(msg.get("Cc", "")),
        "bcc": str(msg.get("Bcc", "")),     # another app's draft may have it: the window shows it then (#4711)
        "subject": str(msg.get("Subject", "")),
        "in_reply_to": str(msg.get("In-Reply-To", "")),
        "references": str(msg.get("References", "")),
        "body": body_text(msg, forwards=False),
        "attachments": attachments(msgid, msg),
        "draft_id": msgid,
        "account": account_id(msgid),
    }


def one_line(value):
    """A header's text on one line: a line break in it (a pasted subject, an address) is a space, as the email
    package refuses a header with one (ValueError), and the message would neither go nor be saved."""
    return re.sub(r"\s*[\r\n]+\s*", " ", str(value or "")).strip()


def readable(path):
    return os.path.isfile(path) and os.access(path, os.R_OK)


def name_of(path):
    return os.path.basename(path.rstrip("/")) or path


def earlier(msgid):
    """The attachments in the draft's earlier copy, as {name: bytes}: none when it is gone."""
    try:
        return {p.get_filename(): part_bytes(p) for p in parsed(msgid).iter_attachments()} if msgid else {}
    except (StopIteration, OSError, subprocess.CalledProcessError):
        return {}


def build(acc, f, lost=None):
    """The message. lost: a list for a draft, which is saved even when an attached file can't be read (deleted since,
    a folder): it is taken from the draft's earlier copy, or else left out and its name put in lost. Without the list
    (sending) such a file is an error."""
    msg = EmailMessage()
    msg["From"] = formataddr((one_line(acc.get("name", "")), acc["address"]))
    msg["To"] = one_line(f.get("to"))
    if one_line(f.get("cc")):
        msg["Cc"] = one_line(f["cc"])
    if one_line(f.get("bcc")):      # for the copies in Drafts and Sent: smtplib leaves it out of what it sends
        msg["Bcc"] = one_line(f["bcc"])
    msg["Subject"] = one_line(f.get("subject"))
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(domain=acc["address"].split("@")[-1])
    if one_line(f.get("in_reply_to")):
        msg["In-Reply-To"] = one_line(f["in_reply_to"])
        msg["References"] = one_line(f.get("references")) or one_line(f["in_reply_to"])
    msg["User-Agent"] = "Nightdrive Mail"
    msg.set_content(f.get("body", ""))
    if f.get("calendar"):
        # An invitation's answer (invitation_reply.py): the iTIP REPLY beside the text, as calendars look for it
        msg.add_alternative(f["calendar"], subtype="calendar", params={"method": "REPLY"})
    before = None
    for path in f.get("attachments") or []:
        if lost is not None and not readable(path):
            if before is None:
                before = {name: data for one in filing.copies(f) for name, data in earlier(one).items()}
            data = before.get(name_of(path))
            if data is None:
                lost.append(name_of(path))
                continue
        else:
            with open(path, "rb") as fh:
                data = fh.read()
        kind = mimetypes.guess_type(path)[0] or "application/octet-stream"
        msg.add_attachment(data, *kind.split("/", 1), filename=name_of(path))
    return msg


def file_in(folder, msg, tags):
    # From a file, not a pipe: this process killed while insert waits for the database, insert would take the part of the
    # message it got for all of it, and file that
    with tempfile.TemporaryFile() as whole:
        whole.write(msg.as_bytes())
        whole.seek(0)
        subprocess.run(["notmuch", "insert", "--folder=" + folder, "--create-folder", "-inbox", "-unread"] + tags,
                       stdin=whole, check=True, pass_fds=filing.held())


def failure(e, doing="Sending"):
    """A sending error's text, as the window and mail_send show it; None for an error that isn't sending's. doing:
    what failed, for an OSError ("Saving" a draft); None for one in a step that isn't sending or saving itself."""
    if isinstance(e, subprocess.CalledProcessError):
        return f"{e.cmd[0]} failed: {(e.stderr or '').strip() or e.returncode}"
    if isinstance(e, ssl.SSLCertVerificationError):
        return f"Not sent: the mail server's certificate is not valid ({e.verify_message})"
    if isinstance(e, smtplib.SMTPException):
        return f"Sending failed: {e}"
    if isinstance(e, OSError):
        return f"{doing} failed: {e}" if doing else str(e)
    return None


def send(f):
    """Sends and files the message; a failure is mail.send.failed on the signal bus (#3799) and raised on, so the
    window (main) and mail_send (drafts.py) each say it their own way. Once the server has taken it, nothing is a
    failure to send: it went, and "Not sent" would have Try again send it twice. What went wrong after (no copy in
    Sent, the draft left, some recipients refused) is the answer's warning."""
    gone = []
    try:
        return sending(f, gone)
    except Exception as e:
        if gone:
            return {"ok": True, "id": gone[0], "warning": f"Sent, but then: {failure(e, None) or e}"}
        error = failure(e)
        if error:
            import signal_emit
            signal_emit.send_failed(f, f.get("account") or next(iter(accounts()), ""), error)
        raise


def refused(rejected):
    """send_message's answer: the recipients the server refused while it took the message for the others."""
    return "Not delivered to " + ", ".join(
        f"{a} ({code} {(text.decode(errors='replace') if isinstance(text, bytes) else str(text)).strip()})"
        for a, (code, text) in rejected.items())


def closed(server):
    """QUIT, whose answer doesn't matter once the message has gone (a 421, a dropped line): only the socket closes."""
    try:
        server.quit()
    except (smtplib.SMTPException, OSError):
        server.close()


def sending(f, gone):
    acc = account(f.get("account"))
    bad = [name_of(p) for p in f.get("attachments") or [] if not readable(p)]
    if bad:
        return {"error": f"Can't attach {', '.join(bad)}: not a file that can be read (moved or deleted?)"}
    msg = build(acc, f)
    try:
        rcpts = recipients.checked([f.get("to", ""), f.get("cc", ""), f.get("bcc", "")])
    except ValueError as e:
        return {"error": str(e)}
    if not rcpts:
        return {"error": "No recipient"}
    host, _, port = acc["smtp"].partition(":")
    password = subprocess.run(shlex.split(acc["password-cmd"]), capture_output=True, text=True, check=True).stdout.strip()
    port = int(port or 465)
    # smtplib's default doesn't verify the server's certificate, which would give the password to anyone in the middle
    tls = ssl.create_default_context()
    if port == 465:
        server = smtplib.SMTP_SSL(host, port, timeout=SMTP_TIMEOUT, context=tls)
    else:
        server = smtplib.SMTP(host, port, timeout=SMTP_TIMEOUT)
        server.starttls(context=tls)
    sent_id = msg["Message-ID"].strip("<>")
    try:
        server.login(acc.get("user", acc["address"]), password)
        rejected = server.send_message(msg, to_addrs=rcpts)
        gone.append(sent_id)
    finally:
        closed(server)
    # From here on it has gone: each step after is tried on its own, and what fails is told, not raised
    warnings = [refused(rejected)] if rejected else []
    try:
        file_in(acc["sent"], msg, ["+sent"])
    except Exception as e:
        warnings.append(f"no copy was kept in Sent ({failure(e, None) or e})")
    try:
        with filing.alone() as sure:
            drop_copies(f)
        if f.get("copies") and not sure:
            warnings.append("a copy of it may still come to Drafts: saving it there hadn't ended")
    except Exception as e:
        warnings.append(f"its draft is still in Drafts ({failure(e, None) or e})")
    import signal_emit   # mail.sent on the signal bus (#3756); only here, the window's other commands don't need it
    signal_emit.sent(msg, f.get("account") or next(iter(accounts())), sent_id)
    out = {"ok": True, "id": sent_id}
    if warnings:
        out["warning"] = "Sent, but " + "; ".join(warnings)
        if rejected:
            out["refused"] = sorted(rejected)
    return out


def listed(msgid):
    """The message's files as notmuch knows them, some perhaps renamed since (by a sync)."""
    out = subprocess.run(["notmuch", "search", "--output=files", "--exclude=false", "--query=sexp", ids.message(msgid)],
                         capture_output=True, text=True, check=True).stdout.split("\n")
    return [p for p in out if p]


def files_of(msgid):
    return [p for p in listed(msgid) if os.path.exists(p)]


def notmuch_new():
    """notmuch new, which ends with 75 when a sync renamed a file while it scanned: the rest is indexed then, and the
    renamed file is found on the next run, so that is no failure."""
    done = subprocess.run(["notmuch", "new", "--quiet", "--no-hooks"], capture_output=True, text=True)
    if done.returncode not in (0, EX_TEMPFAIL):
        raise subprocess.CalledProcessError(done.returncode, done.args, done.stdout, done.stderr)


def reindexed(msgid):
    """The message's files after notmuch has looked again: a sync may have renamed them (mbsync's flags)."""
    notmuch_new()
    return files_of(msgid)


def drop(msgid):
    """Removes an earlier saved draft (replaced by a newer save, or sent). A file a sync renamed (mbsync's ,U=7) is
    looked for again under its new name, and one gone meanwhile is gone already."""
    if not msgid:
        return
    paths = listed(msgid)
    if not paths:
        return
    if any(not os.path.exists(p) for p in paths):
        notmuch_new()
        paths = listed(msgid)
    for path in paths:
        try:
            os.remove(path)
        except FileNotFoundError:
            pass
    notmuch_new()


def drop_copies(f, but=""):
    """Every copy of the message there may be in Drafts, except but; an error once all have been tried."""
    failed = None
    for one in filing.copies(f):
        try:
            drop(one if one != but else "")
        except Exception as e:
            failed = e
    if failed:
        raise failed


def drafted(paths):
    return [p for p in paths if re.search(r"/Drafts/(cur|new|tmp)/", p)]


def left_drafts(f):
    """Whether the message had a copy in Drafts and has none now. One whose save was cut off may never have been made:
    then nothing has left."""
    known = filing.copies(f)
    return bool(f.get("draft_id") or any(files_of(one) for one in known)) \
        and not any(drafted(files_of(one)) for one in known) and not any(drafted(reindexed(one)) for one in known)


def draft(f):
    """Files the message in Drafts, in place of the copies saved before (draft_id, copies)."""
    with filing.alone() as sure:
        out = drafting(f)
    if f.get("copies") and not sure and out.get("ok"):
        out["unsure"] = True        # the window keeps their ids, for the next save to look again
        out["warning"] = "; ".join(filter(None, [out.get("warning"),
                                   "Saved, but an earlier copy may still come to Drafts: saving it hadn't ended"]))
    return out


def drafting(f):
    # A save while writing (autosave, #3660) whose copy has left Drafts elsewhere (sent, thrown away, or replaced by
    # Claude's mail_draft) is refused: it would bring the message back as a second draft. The window says so, and ⌘S
    # still saves it as a new one.
    # Only a copy in Drafts counts: one thrown away in Mail, or replaced by Claude (redraft.py), waits in Trash.
    if f.get("autosave") and left_drafts(f):
        import redraft   # only here: compose.py is the window's, redraft.py Claude's
        if any(redraft.replaced_by(one) for one in filing.copies(f)):
            return {"error": "Not saved: Claude wrote a new version of this draft, in Drafts. ⌘S keeps this one too",
                    "gone": True}
        return {"error": "Not saved: its draft was sent or changed elsewhere. ⌘S saves it again",
                "gone": True}
    acc = account(f.get("account"))
    lost = []
    msg = build(acc, f, lost)
    if ids.MESSAGE.fullmatch(f.get("new_id") or ""):
        del msg["Message-ID"]
        msg["Message-ID"] = f"<{f['new_id']}>"
    if f.get("job"):
        # It was only in the outbox until now, open in the writing window (#5047): from here on it is in Drafts alone
        import outgoing     # only here: it imports this
        with outgoing.saving(f["job"]):
            file_in(acc["drafts"], msg, ["+draft"])
            try:
                outgoing.remove(f["job"])
            except OSError:
                pass        # the window removes it too
    else:
        file_in(acc["drafts"], msg, ["+draft"])
    out = {"ok": True, "id": msg["Message-ID"].strip("<>")}
    if lost:
        out["warning"] = f"Saved in Drafts without {', '.join(lost)}: not a file that can be read (moved or deleted?)"
    # The new copy is kept: an error removing the old one is no failed save, which would leave the window writing on
    # a copy that is gone (and stop its autosave)
    try:
        drop_copies(f, but=out["id"])
    except Exception as e:
        out["warning"] = "; ".join(filter(None, [out.get("warning"),
                                   f"Saved, but the earlier copy is still in Drafts ({failure(e, None) or e})"]))
    return out


def fields(args):
    """send's and draft's JSON: from stdin ("-" or none), as a long message is past what one argument may be (the
    kernel's 32 pages), or from the argument, as before."""
    return json.loads(sys.stdin.read() if not args or args[0] == "-" else args[0])


def answered(fn, doing=None):
    """fn's answer, or what went wrong as {"error": …}: the window shows it (main), and outgoing.py keeps it. doing:
    "Sending" or "Saving", which an error reading or writing a file is said to have failed (failure)."""
    try:
        return fn()
    except SystemExit as e:     # accounts(): {"error": …} as JSON
        return json.loads(e.code)
    except StopIteration:
        return {"error": "The message's file is missing: sync, then try again"}
    except subprocess.TimeoutExpired:
        return {"error": "Claude took too long"}
    except (subprocess.CalledProcessError, smtplib.SMTPException, OSError) as e:
        return {"error": failure(e, doing)}
    except Exception as e:   # anything else said in the window, not lost in a traceback ("No answer from compose.py")
        return {"error": f"{type(e).__name__}: {e}"}


def command(cmd, args):
    if cmd == "accounts":
        return {"accounts": [{"id": k, "name": a.get("name", ""), "address": a["address"], "maildir": a["maildir"],
                              "signature": signature(a)} for k, a in accounts().items()]}
    if cmd == "reply":
        return reply(args[0], len(args) > 1 and args[1] == "all")
    if cmd == "forward":
        return forward(args[0])
    if cmd == "resume":
        return resume(args[0])
    if cmd == "send":
        return send(fields(args))
    if cmd == "draft":
        f = fields(args)
        filing.apart()
        return draft(f)
    if cmd in ("suggest", "write"):
        import suggest   # Claude's side, only for these two
        return suggest.suggest(args[0], " ".join(args[1:])) if cmd == "suggest" \
            else suggest.write(args[0], args[1] if len(args) > 1 else None)
    return {"error": "Unknown command " + cmd}


if __name__ == "__main__":
    print(json.dumps(answered(lambda: command(sys.argv[1], sys.argv[2:]),
                              {"send": "Sending", "draft": "Saving"}.get(sys.argv[1]))))
