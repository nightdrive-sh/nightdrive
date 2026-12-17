"""Web servers' log lines (filelog.py, containers.py): Apache's and nginx's error logs, their access logs, PHP's error
log and PHP-FPM's. parse(line) → (ts or None, level, message, data, cont) or None for a line in none of these formats.
cont: the line goes under the row above (PHP's "PHP Stack trace:" and "PHP   1. …" lines, each with its own stamp).

  Apache   [Sun Dec 06 22:31:00.123456 2026] [proxy_fcgi:error] [pid 12:tid 34] [client 1.2.3.4:5] AH01071: …
  nginx    2026/12/06 22:31:00 [error] 1234#1234: *5 open() "/x" failed (2: No such file), client: 1.2.3.4, …
  access   1.2.3.4 - - [06/Dec/2026:22:31:00 +0200] "GET / HTTP/1.1" 500 1234 "referer" "agent"  (Apache's, nginx's)
  PHP      [06-Dec-2026 22:31:00 UTC] PHP Fatal error:  Uncaught Exception: … in /x.php:3
  PHP-FPM  [06-Dec-2026 22:31:00] WARNING: [pool www] child 123 said into stderr: "…"
"""
import datetime
import re

try:
    import zoneinfo
except ImportError:     # pragma: no cover - Python < 3.9
    zoneinfo = None

APACHE = re.compile(r"^\[(\w{3} \w{3} [ \d]\d \d\d:\d\d:\d\d(?:\.\d+)? \d{4})\] \[(?:[\w-]+:)?(\w+)\] "
                    r"(?:\[pid (\d+)(?::tid \d+)?\] )?(?:\[client ([^\]]+)\] )?(.*)$")
NGINX = re.compile(r"^(\d{4}/\d\d/\d\d \d\d:\d\d:\d\d) \[(\w+)\] (\d+)#\d+: (?:\*\d+ )?(.*)$")
ACCESS = re.compile(r'^(\S+) \S+ (\S+) \[(\d\d/\w{3}/\d{4}:\d\d:\d\d:\d\d [+-]\d{4})\] "([^"]*)" (\d{3}) (\S+)'
                    r'(?: "([^"]*)" "([^"]*)")?')
PHP = re.compile(r"^\[(\d\d-\w{3}-\d{4} \d\d:\d\d:\d\d(?:\.\d+)?)(?: ([A-Za-z_]+(?:/[A-Za-z_+-]+)*))?\] (.*)$")
FPM_LEVEL = re.compile(r"^(DEBUG|NOTICE|WARNING|ERROR|ALERT): ")
PHP_LEVEL = re.compile(r"^PHP (Fatal error|Parse error|Recoverable fatal error|Warning|Notice|Deprecated|"
                       r"Strict Standards|Catchable fatal error):")
PHP_TRACE = re.compile(r"^PHP (Stack trace:|\s+\d+\. )")

# Each server's level words → Logs' (entry.LEVELS)
LEVELS = {"emerg": "critical", "alert": "critical", "crit": "critical", "error": "error", "warn": "warning",
          "warning": "warning", "notice": "notice", "info": "info", "debug": "debug"}
PHP_LEVELS = {"Fatal error": "error", "Parse error": "error", "Recoverable fatal error": "error",
              "Catchable fatal error": "error", "Warning": "warning", "Notice": "notice", "Deprecated": "notice",
              "Strict Standards": "notice"}


def local(d):
    return d.astimezone().timestamp()


def level_of(word):
    w = word.lower()
    return "debug" if w.startswith("trace") else LEVELS.get(w, "info")


def apache(m):
    stamp, level, pid, client, message = m.groups()
    fmt = "%a %b %d %H:%M:%S.%f %Y" if "." in stamp else "%a %b %d %H:%M:%S %Y"
    ts = local(datetime.datetime.strptime(stamp, fmt))
    data = {k: v for k, v in (("pid", pid), ("client", client)) if v}
    return ts, level_of(level), message, data, False


def nginx(m):
    stamp, level, pid, message = m.groups()
    return local(datetime.datetime.strptime(stamp, "%Y/%m/%d %H:%M:%S")), level_of(level), message, {"pid": pid}, False


def access(m):
    client, user, stamp, request, status, size, referer, agent = m.groups()
    ts = datetime.datetime.strptime(stamp, "%d/%b/%Y:%H:%M:%S %z").timestamp()
    code = int(status)
    level = "error" if code >= 500 else "warning" if code >= 400 else "info"
    data = {"client": client, "status": code}
    if user != "-":
        data["user"] = user
    if size != "-":
        data["bytes"] = size
    if referer and referer != "-":
        data["referer"] = referer
    if agent and agent != "-":
        data["agent"] = agent
    return ts, level, f"{status} {request}", data, False


def php_time(stamp, zone):
    fmt = "%d-%b-%Y %H:%M:%S.%f" if "." in stamp else "%d-%b-%Y %H:%M:%S"
    d = datetime.datetime.strptime(stamp, fmt)
    if zone and zoneinfo is not None:
        try:
            return d.replace(tzinfo=zoneinfo.ZoneInfo(zone)).timestamp()
        except (zoneinfo.ZoneInfoNotFoundError, ValueError):
            pass
    return local(d)


def php(m):
    stamp, zone, rest = m.groups()
    ts = php_time(stamp, zone)
    if PHP_TRACE.match(rest):
        return ts, "info", rest[len("PHP "):], {}, True
    fpm = FPM_LEVEL.match(rest)
    if fpm:
        return ts, level_of(fpm.group(1)), rest, {}, False
    p = PHP_LEVEL.match(rest)
    return ts, PHP_LEVELS[p.group(1)] if p else "info", rest, {}, False


def parse(line):
    """A web server's or PHP's log line → (ts, level, message, data, cont), or None"""
    if not line or line[0].isspace():
        return None
    for pattern, read in ((APACHE, apache), (PHP, php), (NGINX, nginx), (ACCESS, access)):
        m = pattern.match(line)
        if m:
            try:
                return read(m)
            except ValueError:      # a date that only looked like one
                return None
    return None
