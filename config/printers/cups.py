"""What CUPS knows, read for `nightdrive printers` (cli.py): the printers here, their state and supplies, the default
and the jobs. Only CUPS's own commands (lpstat, ipptool), never pycups: they are in every install with CUPS, and the
tests stand them in with fakes on PATH (cups_test.py).

The printers are the ones `lpstat -e` lists: driverless printers CUPS sees on this network now (mDNS), plus any queue
added for good. Their state comes from the printer itself over IPP (ipptool, printer.test), as CUPS's temporary queue
for a network printer doesn't exist until something prints to it."""
import concurrent.futures
import getpass
import json
import os
import re
import subprocess
from urllib.parse import unquote, urlsplit

HERE = os.path.dirname(os.path.realpath(__file__))
CUPS_URI = "ipp://localhost/"  # the local scheduler (cups.socket starts it), for Get-Jobs
IPP_TIMEOUT = 5                # seconds a printer has to answer before it counts as unreachable
PARALLEL = 8                   # printers asked at once: each answer takes ~1 s

PRINTER_STATES = {3: "idle", 4: "printing", 5: "stopped"}
JOB_STATES = {3: "pending", 4: "held", 5: "printing", 6: "stopped", 7: "canceled", 8: "aborted", 9: "completed"}
# printer-state-reasons (RFC 8011, PWG 5100.9) a person needs to hear about, as words; the rest keep their keyword
REASON_TEXT = {
    "media-empty": "Out of paper", "media-needed": "Load paper", "media-low": "Paper low",
    "media-jam": "Paper jam", "input-tray-missing": "Paper tray missing", "output-area-full": "Output tray full",
    "toner-low": "Toner low", "toner-empty": "Out of toner",
    "marker-supply-low": "Ink low", "marker-supply-empty": "Out of ink",
    "marker-waste-almost-full": "Waste ink almost full", "marker-waste-full": "Waste ink full",
    "door-open": "A door is open", "cover-open": "The cover is open", "interlock-open": "A cover is open",
    "offline": "Offline", "shutdown": "Turned off", "paused": "Paused", "stopped-partly": "Partly stopped",
    "connecting-to-device": "Connecting", "timed-out": "Not answering", "spool-area-full": "Printer memory full",
}


class CupsError(RuntimeError):
    """A CUPS command failed or isn't there; the message is for the person."""


def run(args, timeout=30, check=True):
    """Runs a CUPS command in the C locale (its messages are parsed) and returns its stdout."""
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL,
                           env=dict(os.environ, LC_ALL="C"))
    except FileNotFoundError:
        raise CupsError(f"{args[0]} isn't installed: CUPS comes with Nightdrive (nightdrive update installs it)")
    except subprocess.TimeoutExpired:
        raise CupsError(f"{args[0]} didn't answer in {timeout} s")
    if check and r.returncode:
        lines = [ln.strip() for ln in (r.stderr or r.stdout).splitlines() if ln.strip()]
        raise CupsError(lines[-1] if lines else f"{args[0]} failed (exit {r.returncode})")
    return r.stdout


def destinations():
    """[{name, uri}] from `lpstat -l -e`: each line is NAME TYPE DRIVER URI (TYPE network, permanent…)."""
    out = []
    for line in run(["lpstat", "-l", "-e"]).splitlines():
        f = line.split()
        if f:
            out.append({"name": f[0], "uri": f[-1] if len(f) > 1 and "://" in f[-1] else None})
    return out


def dnssd_name(uri):
    """The printer's mDNS name from a DNS-SD URI (ipps://HP%20LaserJet%20M209dw%20(545CDE)._ipps._tcp.local/),
    the name it announces on the network; None for a URI by address."""
    host = unquote(urlsplit(uri or "").netloc)
    for kind in ("._ipps._tcp", "._ipp._tcp", "._printer._tcp", "._pdl-datastream._tcp"):
        if kind in host:
            return host.split(kind)[0]
    return None


def ipp_uri(uri):
    """The URI ipptool can ask the printer at. CUPS lists a printer it found over mDNS as
    dnssd://NAME._ipp._tcp.local/?uuid=…, which ipptool refuses ("URI required before test file": it takes only
    ipp, ipps, http and https), so that one would always look unreachable. ipptool resolves the same service name
    itself under ipp:// (ipps:// for _ipps), so only the scheme changes and the query goes. Any other URI as it is;
    None for a dnssd:// service that doesn't speak IPP (LPD, raw port 9100)."""
    parts = urlsplit(uri or "")
    if parts.scheme != "dnssd":
        return uri
    host = unquote(parts.netloc)
    scheme = "ipps" if "._ipps._tcp" in host else "ipp" if "._ipp._tcp" in host else None
    return f"{scheme}://{parts.netloc}/" if scheme else None


def default_name():
    """The default printer's queue name (lpoptions -d, or the system's), or None."""
    out = run(["lpstat", "-d"], check=False).strip()
    return out.split(":", 1)[1].strip() if out.startswith("system default destination:") else None


def ipp(uri, test, timeout=IPP_TIMEOUT, **variables):
    """ipptool's JSON answer to one of our .test files, without the operation group: a list of attribute dicts, one
    per printer or job. None when the printer doesn't answer."""
    args = ["ipptool", "-T", str(timeout), "-j"]
    for k, v in variables.items():
        args += ["-d", f"{k}={v}"]
    try:
        text = run(args + [uri, os.path.join(HERE, test)], timeout=timeout * 3 + 5, check=False)
        groups = parse_ipptool_json(text) if text.strip() else None
    except (CupsError, ValueError):
        return None
    if not isinstance(groups, list):
        return None
    return [g for g in groups if isinstance(g, dict) and g.get("group-tag") != "operation-attributes-tag"]


# ipptool -j (CUPS 2.4) writes two groups of the same tag in a row, as Get-Jobs answers two jobs, as one object with
# no comma where the second begins: `"job-impressions-completed": 0\n        "job-printer-uri": ...`. Valid JSON
# always has a comma after a value that another key follows, so a line ending in a value with the next line opening a
# key is exactly where ipptool left the group separator out.
_MISSING_GROUP = re.compile(r'(?<=["\d\]}el])[ \t]*\n([ \t]*)(?=")')


def parse_ipptool_json(text):
    """ipptool -j's answer as a list of groups. Its own JSON as such when it is valid; otherwise each place where it
    ran two groups together is closed and a new group opened, which takes the previous group's tag."""
    try:
        return json.loads(text)
    except ValueError:
        pass
    groups = json.loads(_MISSING_GROUP.sub(r"\n\1}, {\n\1", text))  # still broken: ValueError, as before
    tag = None
    for g in groups if isinstance(groups, list) else []:
        if isinstance(g, dict):
            tag = g.setdefault("group-tag", tag)
    return groups


def as_list(value):
    """ipptool -j writes one value as itself and several as a list."""
    return [] if value is None else value if isinstance(value, list) else [value]


def reasons(values):
    """printer-state-reasons as [{reason, severity, text}]: the suffix (-error, -warning, -report) is the severity."""
    out = []
    for raw in as_list(values):
        if raw == "none":
            continue
        reason, severity = raw, "error"  # RFC 8011: a reason without a suffix is an error
        for suffix in ("error", "warning", "report"):
            if raw.endswith("-" + suffix):
                reason, severity = raw[:-len(suffix) - 1], suffix
        out.append({"reason": reason, "severity": severity,
                    "text": REASON_TEXT.get(reason, reason.replace("-", " ").capitalize())})
    return out


def supplies(a):
    """Toner and ink from the marker-* attributes: [{name, type, color, level, low}], level a percentage, or None
    where the printer doesn't say (-1, -2), or only that some is left (-3)."""
    names = as_list(a.get("marker-names"))
    cols = {k: as_list(a.get("marker-" + k)) for k in ("levels", "low-levels", "high-levels", "types", "colors")}
    out = []
    for i, name in enumerate(names):
        def at(k, fallback=None):
            return cols[k][i] if i < len(cols[k]) else fallback
        level, low, high = at("levels"), at("low-levels"), at("high-levels", 100)
        if isinstance(level, int) and level >= 0 and isinstance(high, int) and high > 0:
            pct = round(level * 100 / high)
        else:
            pct = None
        out.append({"name": name, "type": at("types"), "color": at("colors"), "level": pct,
                    "low": pct is not None and isinstance(low, int) and level <= low})
    return out


def printer(dest, default=None):
    """One printer of destinations(), with what it says about itself. An unreachable one (gone from the network,
    asleep too deeply to answer) keeps its name and state "unreachable"."""
    uri = ipp_uri(dest.get("uri"))
    got = ipp(uri, "printer.test") if uri else None
    a = got[0] if got else {}
    uuid = a.get("printer-uuid") or None
    sides = as_list(a.get("sides-supported"))
    return {
        "name": dest["name"],
        "dnssd_name": a.get("printer-dns-sd-name") or dnssd_name(dest.get("uri")),
        "uuid": uuid[len("urn:uuid:"):] if uuid and uuid.startswith("urn:uuid:") else uuid,
        "model": a.get("printer-make-and-model") or None,
        "info": a.get("printer-info") or None,
        "uri": dest.get("uri"),
        "state": PRINTER_STATES.get(a.get("printer-state"), "unknown") if got else "unreachable",
        "accepting": a.get("printer-is-accepting-jobs") if got else None,
        "reasons": reasons(a.get("printer-state-reasons")),
        "message": a.get("printer-state-message") or None,
        "supplies": supplies(a),
        "duplex": any(s.startswith("two-sided") for s in sides) if sides else None,
        "color": a.get("color-supported"),
        "default": dest["name"] == default,
    }


def printers():
    """Every printer here, each asked in parallel: one that doesn't answer costs IPP_TIMEOUT, not the sum."""
    dests, default = destinations(), default_name()
    with concurrent.futures.ThreadPoolExecutor(max_workers=PARALLEL) as pool:
        return list(pool.map(lambda d: printer(d, default), dests))


def find(name):
    """A printer's queue name from what a person or Claude calls it: the queue name, its mDNS name (as print dialogs
    show it) or its UUID, any case. CupsError naming the printers here when none matches."""
    dests = destinations()
    want = name.strip().casefold()
    for d in dests:
        if d["name"] == name:
            return d["name"]
    for d in dests:
        if want in (d["name"].casefold(), (dnssd_name(d["uri"]) or "").casefold()):
            return d["name"]
    # A UUID only the printers themselves know; so does the mDNS name, once CUPS has made the queue: lpstat then
    # gives the address it resolved (ipps://NPI545CDE.local:631/ipp/print), not the name
    if len(want) >= 8:
        bare = want.removeprefix("urn:uuid:")
        for p in printers():
            if bare in ((p["uuid"] or "").casefold(), (p["dnssd_name"] or "").casefold()):
                return p["name"]
    here = ", ".join(d["name"] for d in dests) or "none on this network"
    raise CupsError(f"No printer {name!r} here (printers: {here})")


def queue_of(uri):
    """The queue name in CUPS's job-printer-uri (ipp://localhost/printers/NAME)."""
    path = urlsplit(uri or "").path
    return unquote(path.rsplit("/", 1)[-1]) if "/printers/" in path or "/classes/" in path else None


def jobs(which="not-completed"):
    """This user's and others' jobs in CUPS, oldest first: [{id, printer, title, user, state, reasons, created,
    pages}]. which: not-completed (waiting or printing) or completed (done, canceled, aborted)."""
    got = ipp(CUPS_URI, "jobs.test", timeout=10, user=getpass.getuser(), which=which)
    if got is None:
        # lpstat -r says why: "scheduler is not running" (exit 0), or run() that CUPS isn't installed
        why = run(["lpstat", "-r"], check=False).strip()
        raise CupsError(f"CUPS didn't answer ({why})" if why else "CUPS didn't answer")
    out = []
    for j in got:
        if "job-id" not in j:
            continue
        out.append({
            "id": j["job-id"],
            "printer": queue_of(j.get("job-printer-uri")),
            "title": j.get("job-name") or None,
            "user": j.get("job-originating-user-name") or None,
            "state": JOB_STATES.get(j.get("job-state"), "unknown"),
            "reasons": [r for r in as_list(j.get("job-state-reasons")) if r != "none"],
            "created": j.get("time-at-creation"),
            "completed": j.get("time-at-completed") or None,
            "pages": j.get("job-impressions-completed"),
        })
    return sorted(out, key=lambda j: j["id"])
