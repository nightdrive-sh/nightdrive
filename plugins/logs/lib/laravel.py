"""Laravel's log format as a source of Logs (entry.py), through filelog.py: Monolog's

  [2026-12-05 10:00:00] local.ERROR: Message {"userId":1,"exception":"[object] (E(code: 0): Message at /a.php:12)
  [stacktrace]
  #0 /app/b.php(34): …
  #1 {main}
  "}

a header line, then lines until the next header. The context's JSON (its strings may hold real line breaks) goes to
data, its exception's text to the trace; a context that isn't JSON leaves every line after the header as the trace.
"""
import json
import re

import entry

HEADER = re.compile(r"^\[(\d{4}-\d\d-\d\d[ T]\d\d:\d\d:\d\d(?:\.\d+)?(?:Z|[+-]\d\d:?\d\d)?)\] "
                    r"([\w.-]+)\.([A-Za-z]+): ?(.*)$")


def is_laravel(text):
    """Whether a file's first lines are Laravel's"""
    return any(HEADER.match(line) for line in text.splitlines()[:5])


def split_context(head, lines):
    """(message, context dict or None, the lines left over) for a header's message part and the lines after it"""
    if not lines and head.rstrip().endswith(" [] []"):
        head = head.rstrip()[:-6]     # Monolog 1's empty context and extra
    whole = "\n".join([head] + lines).rstrip()
    if whole.endswith(" []"):
        whole = whole[:-3].rstrip()   # Monolog 1's empty extra
    at = head.find(" {")
    while at != -1:
        try:
            ctx = json.loads(whole[at + 1:], strict=False)
        except ValueError:
            ctx = None
        if isinstance(ctx, dict):
            return head[:at], ctx, []
        at = head.find(" {", at + 1)
    return head, None, lines


def to_entry(source, ts_text, env, level, head, lines):
    message, ctx, rest = split_context(head, lines)
    data, trace = {"env": env}, "\n".join(rest).strip("\n") or None
    if ctx is not None:
        exc = ctx.pop("exception", None)
        if isinstance(exc, str):
            trace = exc.strip()
        elif exc is not None:
            data["exception"] = exc
        if ctx:
            data["context"] = ctx
    try:
        ts = entry.to_epoch(ts_text)
    except ValueError:
        ts = None
    return entry.make(source, message.strip(), ts=ts, level=entry.level_name(level) or "info", trace=trace,
                      data=data)


class Parser:
    """Laravel's lines → entries: push(line) → the rows a new header finished, flush() → the one still open"""

    def __init__(self, source):
        self.source, self.open = source, None

    def push(self, line):
        line = line.rstrip("\r\n")
        m = HEADER.match(line)
        if not m:
            if self.open:
                self.open[4].append(line)
            return []   # lines before the first header (a cut tail's middle) say nothing on their own
        out = self.flush()
        self.open = (m.group(1), m.group(2), m.group(3), m.group(4), [])
        return out

    def flush(self):
        if not self.open:
            return []
        ts, env, level, head, lines = self.open
        self.open = None
        while lines and not lines[-1].strip():
            lines.pop()
        return [to_entry(self.source, ts, env, level, head, lines)]
