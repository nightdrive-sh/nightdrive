"""A message's whole text as plain text, for a reply's quote, a forward, a resumed draft and Claude's tools (#4923).

The same parts as the read view shows (app/parts.js): every text part the sender meant to be read, in order (Apple
Mail sends text, a picture, then more text in one multipart/mixed), and a message forwarded as an attachment below it
under the lines compose.forward writes. Taking only the first text part (EmailMessage.get_body) cut a forward short.

It reads notmuch's JSON body (`notmuch show --format=json`: a list of parts, each a dict with content-type and content,
a string or a list of parts) or an EmailMessage turned into the same shape by tree().
"""

import base64
import binascii
import email
import html
import quopri
import re

FORWARDED = "---------- Forwarded message ----------"
HEADERS = ("From", "Date", "Subject", "To", "Cc")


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


def text(body):
    """The message's text from notmuch's JSON body (a list of parts): plain where the sender gave it, else its HTML as
    text."""
    plain, h = sequence(body or [], {"texts": 0})
    return plain or (html_text(h) if h else "")


def node(part, out):
    """(plain, html) of one part, as parts.js's node: either may be empty."""
    kind = (part.get("content-type") or "").lower()
    content = part.get("content")
    if kind == "message/rfc822" and isinstance(content, list):
        return forwarded(content, out)
    if isinstance(content, list):
        return alternative(content, out) if kind == "multipart/alternative" else sequence(content, out)
    attached = part.get("content-disposition") == "attachment"
    is_text = kind in ("text/plain", "text/html")
    # A text part with a file name is the message's text only when it is the first: after that it is a file sent inline
    if attached or not is_text or part.get("filename") and out["texts"] > 0:
        return "", ""
    out["texts"] += 1
    content = content if isinstance(content, str) else ""
    return (plain_entities(content), "") if kind == "text/plain" else ("", content)


def alternative(parts, out):
    """The same text in two forms: plain from the first that has it, HTML from the last (the sender's preferred)."""
    plain = h = ""
    for p in parts:
        tp, th = node(p, out)
        plain = plain or tp
        h = th or h
    return plain, h


def sequence(parts, out):
    """Parts one after another (mixed, related and any other): each one's text, joined in order. A piece that came
    only as HTML is read as text, so the joined text is plain."""
    texts = [t for t in (node(p, out) for p in parts) if t[0] or t[1]]
    if len(texts) <= 1:
        return texts[0] if texts else ("", "")
    pieces = [(tp or html_text(th)).rstrip() for tp, th in texts]
    return "\n\n".join(p for p in pieces if p.strip()), ""


def forwarded(content, out):
    """A message forwarded as an attachment: its text under the lines compose.forward writes."""
    m = content[0] if content else {}
    headers = m.get("headers") or {}
    lines = [FORWARDED] + [f"{k}: {' '.join(str(headers[k]).split())}" for k in HEADERS if headers.get(k)]
    out["texts"] += 1
    tp, th = sequence(m.get("body") or [], {"texts": 0})
    return "\n".join(lines) + "\n\n" + (tp or (html_text(th) if th else "")), ""


def tree(part, read, forwards=True):
    """An EmailMessage (or one of its parts) in notmuch's JSON shape. read(part) gives a text part's text. forwards:
    a message attached inside is text to show; without it (a draft's own text), only a file it attaches."""
    kind = part.get_content_type()
    if kind == "message/rfc822":
        inner = attached_message(part) if forwards else None
        if inner is None:
            return {"content-type": kind, "content-disposition": "attachment"}
        return {"content-type": kind, "content": [{"headers": {k: str(inner[k]) for k in HEADERS if inner.get(k)},
                                                   "body": [tree(inner, read, forwards)]}]}
    if part.is_multipart():
        return {"content-type": kind, "content": [tree(p, read, forwards) for p in part.get_payload()]}
    out = {"content-type": kind, "content-disposition": part.get_content_disposition(), "filename": part.get_filename()}
    if kind in ("text/plain", "text/html"):
        out["content"] = read(part)
    return out


def attached_message(part):
    """The message inside a message/rfc822 part. Sent base64 or quoted-printable (as EmailMessage.add_attachment
    writes an .eml, so Mail's own sent copies), Python's parser leaves it encoded, a message of no headers whose
    text is the code: it is decoded and read again."""
    inner = part.get_payload()
    inner = inner[0] if isinstance(inner, list) and inner else None
    if inner is None:
        return None
    cte = (part.get("Content-Transfer-Encoding") or "").strip().lower()
    if cte not in ("base64", "quoted-printable"):
        return inner
    raw = inner.as_bytes()
    try:
        raw = base64.b64decode(raw) if cte == "base64" else quopri.decodestring(raw)
    except (binascii.Error, ValueError):
        return None
    return email.message_from_bytes(raw, policy=part.policy)
