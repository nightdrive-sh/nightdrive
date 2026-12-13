#!/usr/bin/env python3
"""Drafts without Mail's window: written, thrown away and sent from a terminal, a script or Claude's tools (mcp.json).

    drafts.py draft                 a new draft in Drafts, from JSON on stdin: {to, cc, subject, body, account}, or a
                                    reply: {reply_to: message id, reply_all, body} (to, cc and subject then come from
                                    the message, unless given); either with attachments: [absolute paths] (attach.py
                                    says which files may go). Prints the draft as `show` does. With draft: ID, a
                                    new version of that draft: body is the text above its signature and quote, which
                                    stay; to, cc, subject and attachments stay unless given (redraft.py). A reply to
                                    a message that already has a draft is refused, naming it
    drafts.py show ID               a draft as it would be sent: {id, account, from, to, cc, subject, body, attachments}
    drafts.py discard ID            throws a draft away (only a draft: a message in an account's Drafts folder)
    drafts.py undo ID               mail_draft's undo: throws the draft away, and if it was a new version of
                                    another, brings that one back from Trash
    drafts.py card ID               mail_send's rows on Nightdrive's card: what goes out that Claude saw hidden
                                    (unseen.py), or an error when it mustn't go from Claude's tools at all
    drafts.py send ID [--check]     sends a draft through the account's SMTP server (compose.py), files it in Sent and
                                    takes it out of Drafts

send --check reads on stdin what the user was shown ({from, to, cc, subject, body, attachments}: Claude's confirmation
card) and sends only if the draft says exactly that, so what goes out is what was allowed, even if the draft was
changed in between: it is sent from the very copy that was compared. An ID (a draft's, reply_to) must be one message's
id, exactly (ids.py): never a query. A new draft gets the account's signature, a reply also the quote, as Mail's own do.
Failures go to stderr with exit status 1.
"""

import json
import os
import smtplib
import ssl
import subprocess
import sys

import attach
import blocked
import compose
import filing
import ids
import recipients
import redraft
import unseen


def notmuch(*args):
    return subprocess.run(["notmuch", *args], capture_output=True, text=True, check=True).stdout


def addresses(value):
    """To or Cc as a list of "Name <address>", from a list or a comma-separated string."""
    return recipients.listed(value)


def is_draft(msgid, written=False):
    """Every file of the message is in an account's Drafts folder: discard and send touch nothing else.
    written: the draft Claude has just written itself, which it is shown whoever it goes to (it knows what it wrote)."""
    try:
        query = ids.one(msgid, threads=False)
        # For Claude, a draft to someone Access › Mail keeps from it (a reply to them) isn't there: not shown,
        # rewritten, sent or thrown away (blocked.py)
        if not written:
            blocked.visible(msgid, query, blocked.query(blocked.entries()), "message")
    except LookupError:
        raise LookupError(f"No draft {msgid} (it may have been sent or thrown away)") from None
    root = notmuch("config", "get", "database.path").strip()
    drafts = {os.path.normpath(a["drafts"]) for a in compose.accounts().values() if a.get("drafts")}
    paths = [p for p in notmuch("search", "--output=files", "--exclude=false", "--query=sexp", query).split("\n") if p]
    if not paths:
        raise LookupError(f"No draft {msgid} (it may have been sent or thrown away)")
    for p in paths:
        folder = os.path.relpath(os.path.dirname(os.path.dirname(p)), root)   # account/Drafts of …/cur/<file>
        if os.path.normpath(folder) not in drafts:
            raise LookupError(f"{msgid} isn't a draft (it is in {folder}): only drafts are sent or thrown away")


def show(msgid):
    return read(msgid)[0]


def read(msgid, written=False):
    """The draft as show gives it, and the message it was read from (send sends that one). written: is_draft's."""
    is_draft(msgid, written)
    msg = compose.parsed(msgid)
    aid = compose.account_id(msgid)
    acc = compose.account(aid)
    return {"id": msgid, "account": aid,
            # What sending puts in From: the account's name and address (compose.build), whatever the file says
            "from": recipients.shown(acc.get("name", ""), acc["address"]),
            "to": addresses(str(msg.get("To", ""))), "cc": addresses(str(msg.get("Cc", ""))),
            "subject": str(msg.get("Subject", "")), "body": compose.body_text(msg, forwards=False),
            "attachments": [os.path.basename(p.get_filename() or "") for p in msg.iter_attachments()]}, msg


def draft(f):
    accs = compose.accounts()
    if f.get("account") and f["account"] not in accs:
        raise LookupError(f"No account {f['account']!r}: the accounts are {', '.join(accs)}")
    text = str(f.get("body", "")).rstrip()
    files = attach.files(f.get("attachments"))   # all checked before anything is written
    # The reply quotes it: mail Access › Mail keeps from Claude isn't answered by Claude either (blocked.py), nor in a
    # new version of a draft (draft: ID). The id is quoted, so a malformed one just isn't found here
    if f.get("reply_to") and blocked.among([str(f["reply_to"])], blocked.query(blocked.entries())):
        raise LookupError(f"No message {f['reply_to']} (it may have been deleted, or not synced yet)")
    if f.get("draft"):
        return again(f, text, files, accs)
    if f.get("reply_to"):
        ids.one(f["reply_to"], threads=False)
        # One reply, one draft (#3624): a second one looked like the user's own unfinished reply and went out too
        there = redraft.answering(f["reply_to"])
        if there:
            raise LookupError(f"Not written: a draft already answers this message ({', '.join(there)}). Write a new "
                              f"version of it with draft: its id. Read it first (mail_thread, or nightmail draft-show "
                              f"ID): the user may have changed it, and the new version keeps their changes.")
        r = compose.reply(f["reply_to"], bool(f.get("reply_all")))
        fields = {k: r[k] for k in ("to", "cc", "subject", "in_reply_to", "references")}
        fields["account"] = f.get("account") or r["account"]
        fields["body"] = text + r["body"]                     # the signature and the quote, below the text
    else:
        sig = compose.signature(compose.account(f.get("account")))
        fields = {"account": f.get("account") or next(iter(accs)), "body": text + ("\n\n" + sig if sig else "") + "\n"}
    for key in ("to", "cc", "subject"):
        if key in f:
            fields[key] = ", ".join(addresses(f[key])) if key != "subject" else str(f[key])
    fields["attachments"] = files
    saved = compose.draft(fields)
    if saved.get("error"):
        raise RuntimeError(saved["error"])
    # Not checked against Access › Mail: a new draft to a blocked address is saved, and said so, rather than answered
    # as missing (Claude would write it again); once written, it is out of Claude's sight like the rest of their mail
    return read(saved["id"], written=True)[0]


def again(f, text, files, accs):
    """A new version of the draft f["draft"], in its place: the one replaced goes to Trash (redraft.py)."""
    old_id = f["draft"]
    old, msg = read(old_id)
    if f.get("reply_to"):
        answers = str(msg.get("In-Reply-To", "")).strip().strip("<>")
        if answers and answers != f["reply_to"]:
            raise LookupError(f"Not written: draft {old_id} answers another message ({answers}), not {f['reply_to']}")
    fields = compose.resume(old_id, msg)                  # its In-Reply-To, References and attachments
    fields["account"] = f.get("account") or old["account"]
    fields["body"] = redraft.rewritten(text, old["body"], compose.signature(compose.account(old["account"])))
    for key in ("to", "cc", "subject"):
        if key in f:
            fields[key] = ", ".join(addresses(f[key])) if key != "subject" else str(f[key])
    if "attachments" in f:
        fields["attachments"] = files
    fields.pop("draft_id")                                # kept in Trash below, not deleted
    saved = compose.draft(fields)
    if saved.get("error"):
        raise RuntimeError(saved["error"])
    redraft.trash(old_id, compose.account(old["account"])["drafts"])
    redraft.remember(saved["id"], old_id)
    return dict(read(saved["id"], written=True)[0], replaced=old_id)


def discard(msgid):
    with filing.alone():        # a save cut off may still be filing it (#5049)
        is_draft(msgid)
        compose.drop(msgid)
    return {"discarded": msgid}


def undo(msgid):
    """mail_draft undone: a new version (draft: ID) gives way to the one it replaced, a new draft just goes."""
    out = discard(msgid)
    back = redraft.restore(msgid)
    return dict(out, restored=back) if back else out


# Claude gets a draft with its secrets hidden (config/mcp/mask.py: a code or a login link in the mail a reply quotes,
# #1861), and gives that copy back to send: the card then shows "[code hidden]" where the draft has the code, and the
# draft goes out whole. The card says so on a line of its own (card, unseen.py: #1878)
def masked(text):
    return unseen.masked(text)


def same(have, shown):
    """shown is the draft's text, or Claude's copy of it with the secrets hidden."""
    if lines(have) == lines(shown):
        return True
    return unseen.MASK.exists() and lines(masked(have)) == lines(shown)


def lines(text):
    """A text as compared: line ends and trailing spaces don't count, as the card doesn't show them."""
    return "\n".join(line.rstrip() for line in str(text or "").replace("\r\n", "\n").split("\n")).strip()


def differences(have, shown):
    """The fields where the draft isn't what the user was shown."""
    def pairs(v):
        return [(n, a.lower()) for n, a in recipients.pairs(v)]
    out = []
    for key in ("from", "to", "cc"):
        if pairs(have[key]) != pairs(shown.get(key, [] if key != "from" else "")):
            out.append(key)
    for key in ("subject", "body"):
        if not same(have[key], shown.get(key)):
            out.append(key)
    if sorted(have["attachments"]) != sorted(shown.get("attachments") or []):
        out.append("attachments")
    return out


def send(msgid, shown=None):
    have, msg = read(msgid)
    # A draft from another app may have Bcc. Mail's window shows it and sends to it (#4711), but show and the card
    # don't have it: nothing goes to someone the user wasn't shown (#1866)
    if str(msg.get("Bcc", "")).strip():
        raise LookupError("Not sent: the draft has Bcc recipients, which aren't shown here. Send it from Mail's window, "
                          "which shows them.")
    if shown is not None:
        unseen.check(have, msg)   # what Claude saw hidden doesn't go to someone the mail it quotes wasn't for
        wrong = differences(have, shown)
        if wrong:
            raise LookupError(f"Not sent: the draft isn't what was shown for it ({', '.join(wrong)} differ). Read it "
                              f"again (nightmail draft-show), and send it with exactly what it says.")
    if not have["to"] and not have["cc"]:
        raise LookupError("Not sent: the draft has no recipient")
    # From the copy just compared, not the file read again: a draft synced in between would go out unchecked
    fields = compose.resume(msgid, msg)
    fields["account"] = have["account"]
    result = compose.send(fields)
    if result.get("error"):
        raise RuntimeError(result["error"])
    out = {"sent": result["id"], "from": have["from"], "to": have["to"], "cc": have["cc"], "subject": have["subject"]}
    if result.get("warning"):   # it went: what failed after (refused recipients, no copy in Sent) is said, not raised
        out["warning"] = result["warning"]
    return out


def card(msgid):
    """mail_send's rows on the card (confirm.facts): what the draft sends that Claude saw hidden."""
    have, msg = read(msgid)
    return unseen.check(have, msg)


def main():
    cmd, args = (sys.argv[1], sys.argv[2:]) if len(sys.argv) > 1 else ("", [])
    if cmd == "draft" and not args:
        result = draft(json.loads(sys.stdin.read() or "{}"))
    elif cmd in ("show", "discard", "undo", "card") and len(args) == 1:
        result = {"show": show, "discard": discard, "undo": undo, "card": card}[cmd](args[0])
    elif cmd == "send" and len([a for a in args if a != "--check"]) == 1:
        check = "--check" in args
        result = send(next(a for a in args if a != "--check"), json.loads(sys.stdin.read() or "{}") if check else None)
    else:
        sys.exit("usage: drafts.py draft < JSON | show ID | discard ID | undo ID | card ID | send ID [--check < JSON]")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except SystemExit as e:
        # compose.accounts() exits with {"error": …} as JSON when there's no account
        if isinstance(e.code, str) and e.code.startswith("{"):
            sys.exit(json.loads(e.code).get("error", e.code))
        raise
    except subprocess.CalledProcessError as e:
        sys.exit(f"{e.cmd[0]} failed: {(e.stderr or '').strip() or e.returncode}")
    except StopIteration:
        sys.exit("The message's file is missing: sync, then try again")
    except ssl.SSLCertVerificationError as e:
        sys.exit(f"Not sent: the mail server's certificate is not valid ({e.verify_message})")
    except (smtplib.SMTPException, OSError) as e:
        sys.exit(f"Sending failed: {e}")
    except (LookupError, RuntimeError, ValueError) as e:
        sys.exit(str(e))
