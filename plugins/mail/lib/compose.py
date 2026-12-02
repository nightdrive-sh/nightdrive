#!/usr/bin/env python3
"""Writing side of Nightdrive Mail: reply templates, sending and drafts.

    compose.py accounts                the accounts as JSON: {"accounts": [{id, name, address, maildir, signature}]}
    compose.py reply MSGID [all]       a reply's fields as JSON: to, cc, subject, in_reply_to, references, body
    compose.py forward MSGID           a forward's fields as JSON: subject, body and the message's attachments
    compose.py resume MSGID            a saved draft's fields as JSON, to write on (draft_id is the draft)
    compose.py send JSON               send the message, then file a copy in Sent
    compose.py draft JSON              file the message in Drafts
    compose.py suggest MSGID [HINT]    Claude's reply to the thread up to MSGID, as {"text": ..., "read": messages read}
    compose.py write TEXT [ACCOUNT]    Claude writes out TEXT (the selection) as a reply, reading nothing else: {"text"}

reply, forward and resume say which account the message came to ("account": the one whose folder under ~/Mail it is
in), and send and draft use the account the JSON names. JSON holds account, to, cc, subject, body, attachments (file
paths) and, for a reply, in_reply_to and references (calendar: an invitation's answer, an iTIP REPLY); draft_id is
the copy saved in Drafts before, which a new save or sending removes. A forward's or a draft's attachments are copied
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
import html
import json
import mimetypes
import os
import re
import shlex
import shutil
import smtplib
import ssl
import subprocess
import sys
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid, parseaddr, parsedate_to_datetime

import blanks
import ids
import recipients

CONFIG = os.path.join(os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config")), "nightmail", "account.conf")
PARTS = os.path.join(os.environ.get("XDG_CACHE_HOME", os.path.expanduser("~/.cache")), "nightmail", "parts")
SMTP_TIMEOUT = 30  # seconds
SUGGEST_TIMEOUT = 120  # seconds for Claude to write a reply
# Claude Code's installer puts `claude` in ~/.local/bin, which the desktop shell's PATH lacks: the Claude writes card
# runs the reply from there (nightmail claude-draft), as claude-write does
CLAUDE = shutil.which("claude") or os.path.expanduser("~/.local/bin/claude")
SIGNIN = os.path.expanduser("~/.config/hypr/scripts/claude-signin")   # the sign-in warning's notification
SUGGEST_PROMPT = """You write email replies for {name} <{address}>. You get an email thread, oldest message first.
Write {first}'s reply to the last message. Use the language of the last message. Sound like a person: short, warm, to
the point, no filler, no subject line, no quote of the thread, no placeholders unless a fact is truly missing (then
[like this]). End with the sign-off "{first}" on its own line. Output only the reply's text."""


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


def html_text(h):
    """Enough of an HTML-only message as text to quote it or give it to Claude (as Notmuch.qml's htmlToText)."""
    h = re.sub(r"(?is)<(style|script|head)\b.*?</\1>", "", h)
    h = re.sub(r"(?i)<br\s*/?>", "\n", h)
    h = re.sub(r"(?i)</(p|div|tr|h\d|li)>", "\n\n", h)
    h = html.unescape(re.sub(r"<[^>]+>", "", h)).replace("\xa0", " ")
    h = "\n".join(line.strip() for line in h.split("\n"))
    return re.sub(r"\n{3,}", "\n\n", h).strip()


def plain_entities(t):
    """A plain part with HTML's entities in it ("Hei&nbsp;Jari") read as text (as Notmuch.qml's plainText): only when
    it has one that only HTML writes, since a plain &amp; or &lt; may quote HTML on purpose."""
    if not re.search(r"(?i)&(nbsp|[a-z]+(uml|acute|grave|ring|circ|tilde|cedil|slash)|#x?[0-9a-f]+);", t):
        return t
    return html.unescape(t).replace("\xa0", " ")


def plain_text(parts, kind="text/plain"):
    """The message's first text part; an HTML-only message's HTML as text."""
    for part in parts:
        if part.get("content-disposition") == "attachment":
            continue
        content = part.get("content")
        if isinstance(content, list):
            text = plain_text(content, kind)
            if text:
                return text
        elif part.get("content-type", "").lower() == kind and content:
            return plain_entities(content) if kind == "text/plain" else html_text(content)
    return plain_text(parts, "text/html") if kind == "text/plain" else ""


def reply(msgid, to_all):
    aid = account_id(msgid)
    acc = account(aid)
    out = subprocess.run(["notmuch", "reply", "--format=json", "--reply-to=" + ("all" if to_all else "sender"),
                          "--query=sexp", ids.message(msgid)], capture_output=True, text=True, check=True).stdout
    data = json.loads(out)
    h, orig = data["reply-headers"], data["original"]
    when = parsedate_to_datetime(orig["headers"]["Date"]).strftime("%a %d %b %Y, %H:%M") if orig["headers"].get("Date") else ""
    name, addr = parseaddr(orig["headers"].get("From", ""))
    # notmuch reply leaves an HTML part's text out: an HTML-only message is read from its file. Its blank lines are
    # tidied as the read view shows them (blanks.py): no long runs of ">" lines from a newsletter's padding.
    quoted = "\n".join(">" + line if line.startswith(">") else "> " + line if line else ">" for line in blanks.tidy(plain_text(orig.get("body", [])) or body_text(parsed(msgid))).split("\n"))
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


def attachments(msgid, msg):
    """Copies the message's attachments to files of their own and returns their paths."""
    folder = os.path.join(PARTS, hashlib.sha1(msgid.encode()).hexdigest()[:12])
    paths = []
    for part in msg.iter_attachments():
        name = os.path.basename(part.get_filename() or "") or "attachment" + (mimetypes.guess_extension(part.get_content_type()) or "")
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, name)
        with open(path, "wb") as fh:
            fh.write(part.get_payload(decode=True) or b"")
        paths.append(path)
    return paths


def body_text(msg):
    part = msg.get_body(preferencelist=("plain",))
    if part:
        return part.get_content()
    part = msg.get_body(preferencelist=("html",))
    return html_text(part.get_content()) if part else ""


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
        "subject": str(msg.get("Subject", "")),
        "in_reply_to": str(msg.get("In-Reply-To", "")),
        "references": str(msg.get("References", "")),
        "body": body_text(msg),
        "attachments": attachments(msgid, msg),
        "draft_id": msgid,
        "account": account_id(msgid),
    }


def build(acc, f):
    msg = EmailMessage()
    msg["From"] = formataddr((acc.get("name", ""), acc["address"]))
    msg["To"] = f.get("to", "")
    if f.get("cc"):
        msg["Cc"] = f["cc"]
    msg["Subject"] = f.get("subject", "")
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(domain=acc["address"].split("@")[-1])
    if f.get("in_reply_to"):
        msg["In-Reply-To"] = f["in_reply_to"]
        msg["References"] = f.get("references") or f["in_reply_to"]
    msg["User-Agent"] = "Nightdrive Mail"
    msg.set_content(f.get("body", ""))
    if f.get("calendar"):
        # An invitation's answer (invitation_reply.py): the iTIP REPLY beside the text, as calendars look for it
        msg.add_alternative(f["calendar"], subtype="calendar", params={"method": "REPLY"})
    for path in f.get("attachments") or []:
        kind = mimetypes.guess_type(path)[0] or "application/octet-stream"
        with open(path, "rb") as fh:
            msg.add_attachment(fh.read(), *kind.split("/", 1), filename=os.path.basename(path))
    return msg


def file_in(folder, msg, tags):
    subprocess.run(["notmuch", "insert", "--folder=" + folder, "--create-folder", "-inbox", "-unread"] + tags,
                   input=msg.as_bytes(), check=True)


def failure(e):
    """A sending error's text, as the window and mail_send show it; None for an error that isn't sending's."""
    if isinstance(e, subprocess.CalledProcessError):
        return f"{e.cmd[0]} failed: {(e.stderr or '').strip() or e.returncode}"
    if isinstance(e, ssl.SSLCertVerificationError):
        return f"Not sent: the mail server's certificate is not valid ({e.verify_message})"
    if isinstance(e, (smtplib.SMTPException, OSError)):
        return f"Sending failed: {e}"
    return None


def send(f):
    """Sends and files the message; a failure is mail.send.failed on the signal bus (#3799) and raised on, so the
    window (main) and mail_send (drafts.py) each say it their own way. Once the server has taken it, an error filing
    the Sent copy is no failure to send: it went."""
    gone = []
    try:
        return sending(f, gone)
    except Exception as e:
        error = None if gone else failure(e)
        if error:
            import signal_emit
            signal_emit.send_failed(f, f.get("account") or next(iter(accounts()), ""), error)
        raise


def sending(f, gone):
    acc = account(f.get("account"))
    msg = build(acc, f)
    rcpts = recipients.addresses([f.get("to", ""), f.get("cc", "")])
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
    with server:
        server.login(acc.get("user", acc["address"]), password)
        server.send_message(msg, to_addrs=rcpts)
        gone.append(True)
    file_in(acc["sent"], msg, ["+sent"])
    drop(f.get("draft_id"))
    sent_id = msg["Message-ID"].strip("<>")
    import signal_emit   # mail.sent on the signal bus (#3756); only here, the window's other commands don't need it
    signal_emit.sent(msg, f.get("account") or next(iter(accounts())), sent_id)
    return {"ok": True, "id": sent_id}


def files_of(msgid):
    out = subprocess.run(["notmuch", "search", "--output=files", "--exclude=false", "--query=sexp", ids.message(msgid)],
                         capture_output=True, text=True, check=True).stdout.split("\n")
    return [p for p in out if p and os.path.exists(p)]


def reindexed(msgid):
    """The message's files after notmuch has looked again: a sync may have renamed them (mbsync's flags)."""
    subprocess.run(["notmuch", "new", "--quiet", "--no-hooks"], check=True)
    return files_of(msgid)


def drop(msgid):
    """Removes an earlier saved draft (replaced by a newer save, or sent)."""
    if not msgid:
        return
    for path in files_of(msgid):
        os.remove(path)
    subprocess.run(["notmuch", "new", "--quiet", "--no-hooks"], check=True)


def drafted(paths):
    return [p for p in paths if re.search(r"/Drafts/(cur|new|tmp)/", p)]


def draft(f):
    """Files the message in Drafts, in place of the copy saved before (draft_id)."""
    # A save while writing (autosave, #3660) whose copy has left Drafts elsewhere (sent, thrown away, or replaced by
    # Claude's mail_draft) is refused: it would bring the message back as a second draft. The window says so, and ⌘S
    # still saves it as a new one.
    # Only a copy in Drafts counts: one thrown away in Mail, or replaced by Claude (redraft.py), waits in Trash.
    if f.get("autosave") and f.get("draft_id") and not drafted(files_of(f["draft_id"])) \
            and not drafted(reindexed(f["draft_id"])):
        import redraft   # only here: compose.py is the window's, redraft.py Claude's
        if redraft.replaced_by(f["draft_id"]):
            return {"error": "Not saved: Claude wrote a new version of this draft, in Drafts. ⌘S keeps this one too",
                    "gone": True}
        return {"error": "Not saved: its draft was sent or changed elsewhere. ⌘S saves it again",
                "gone": True}
    acc = account(f.get("account"))
    msg = build(acc, f)
    file_in(acc["drafts"], msg, ["+draft"])
    drop(f.get("draft_id"))
    return {"ok": True, "id": msg["Message-ID"].strip("<>")}


def thread_text(msgid):
    out = subprocess.run(["notmuch", "show", "--format=json", "--entire-thread=true", "--query=sexp", ids.message(msgid)],
                         capture_output=True, text=True, check=True).stdout
    msgs = []

    def walk(node):
        for n in node:
            if isinstance(n, list) and len(n) == 2 and isinstance(n[0], dict) and "headers" in n[0]:
                msgs.append(n[0])
                walk(n[1])
            elif isinstance(n, list):
                walk(n)
    walk(json.loads(out))
    parts = []
    for m in msgs:
        h = m["headers"]
        # Quoted lines repeat earlier messages, which are in the thread already.
        body = "\n".join(l for l in plain_text(m.get("body", [])).split("\n") if not l.startswith(">")).strip()
        parts.append(f"From: {h.get('From', '')}\nDate: {h.get('Date', '')}\nSubject: {h.get('Subject', '')}\n\n{body}")
        if m["id"] == msgid:
            break
    return "\n\n---\n\n".join(parts), len(parts)


def ask_claude(acc, system, text):
    # No tools and no saved session: Claude only writes the text. --tools "" leaves out only the built-in tools, so
    # --strict-mcp-config (with no --mcp-config) keeps the user's MCP servers and claude.ai connectors away from a
    # stranger's mail too.
    cmd = [CLAUDE, "-p", "--tools", "", "--strict-mcp-config", "--no-session-persistence", "--system-prompt", system,
           "--model", acc.get("suggest-model", "sonnet")]
    done = subprocess.run(cmd, input=text, capture_output=True, text=True,
                          timeout=SUGGEST_TIMEOUT, cwd=os.path.expanduser("~"))
    signin_warning(done.stderr)
    done.check_returncode()
    return done.stdout.strip()


def signin_warning(stderr):
    """A sign-in about to end says so on stderr: Nightdrive's one notification a day, with a button to sign in (#3664)."""
    if "sign-in" in (stderr or ""):
        try:
            subprocess.run([SIGNIN, "warn"], input=stderr, text=True, capture_output=True, timeout=10)
        except (OSError, subprocess.SubprocessError):
            pass


def prompt(acc):
    name = acc.get("name", "")
    first = name.split()[0] if name else acc["address"].split("@")[0]
    system = SUGGEST_PROMPT.format(name=name, address=acc["address"], first=first)
    if signature(acc):
        # The signature is in the message already, below where the reply goes
        system = system.replace(f'End with the sign-off "{first}" on its own line.',
                                f"Don't sign it: no name or signature at the end, {first}'s signature follows the reply.")
    return system, first


def suggest(msgid, hint):
    """The reply, from the whole thread up to msgid (and the draft, if any)."""
    acc = account(account_id(msgid))
    system, first = prompt(acc)
    if hint:
        system += (f"\n\n{first} has drafted the reply: notes, bullet points or part of it. Write it out as the full reply, "
                   f"keeping everything it says and its tone. The draft:\n\n{hint}")
    thread, read = thread_text(msgid)
    out = ask_claude(acc, system, thread)
    return {"text": out, "read": read} if out else {"error": "Claude wrote nothing"}


def write(text, aid=None):
    """The reply from the selected text alone: the thread stays on this computer."""
    acc = account(aid)
    system, first = prompt(acc)
    # The thread part of the prompt doesn't apply: there is only the selection.
    system = system.replace("You get an email thread, oldest message first.", "").replace("the last message", "the text")
    system += (f"\n\nYou don't get the thread, only what {first} selected: notes, a draft or a part of the email. Write it "
               "out as the finished reply, keeping everything it says and its tone; if it is a message to answer, answer it.")
    out = ask_claude(acc, system, text)
    return {"text": out} if out else {"error": "Claude wrote nothing"}


def main():
    cmd, args = sys.argv[1], sys.argv[2:]
    try:
        if cmd == "accounts":
            result = {"accounts": [{"id": k, "name": a.get("name", ""), "address": a["address"], "maildir": a["maildir"],
                                    "signature": signature(a)} for k, a in accounts().items()]}
        elif cmd == "reply":
            result = reply(args[0], len(args) > 1 and args[1] == "all")
        elif cmd == "forward":
            result = forward(args[0])
        elif cmd == "resume":
            result = resume(args[0])
        elif cmd == "send":
            result = send(json.loads(args[0]))
        elif cmd == "suggest":
            result = suggest(args[0], " ".join(args[1:]))
        elif cmd == "write":
            result = write(args[0], args[1] if len(args) > 1 else None)
        elif cmd == "draft":
            result = draft(json.loads(args[0]))
        else:
            result = {"error": "Unknown command " + cmd}
    except StopIteration:
        result = {"error": "The message's file is missing: sync, then try again"}
    except subprocess.TimeoutExpired:
        result = {"error": "Claude took too long"}
    except (subprocess.CalledProcessError, smtplib.SMTPException, OSError) as e:
        result = {"error": failure(e)}
    print(json.dumps(result))


if __name__ == "__main__":
    main()
