"""When printing tells the user something (Dashboard #3685): the rules, apart from D-Bus and notifications (notify.py)
so they can be tested. nightdrive-printers.service (service.py) feeds it CUPS's D-Bus events and the printers it reads.

What it tells, each once (the rest is noise in an office where a printer runs out of paper weekly):
- A job printed: a quiet card (no sound), gone from the list after an hour.
- A job that couldn't print (aborted by CUPS or the printer, canceled at the printer). A job canceled here says nothing.
  CUPS calls some such jobs completed, so notify.py asks the printer (outcome.py) before it shows "Printed".
- A problem while a job waits for it: out of paper, a jam, a door open, out of toner or ink, a full tray. Told when it
  starts; taken away when it clears (paper loaded: printing goes on, the card goes). The same problem again within
  REPEAT_GAP during the same job isn't told again (a printer that flickers between reasons).
- The printer isn't answering: the job has been connecting for GRACE seconds, or CUPS says it timed out or is offline.
- Toner or ink low: once per printer, remembered across restarts (memory), until a read of the printer shows its supplies
  no longer low (a new cartridge); not with every job.

CUPS's D-Bus signals (org.cups.cupsd.Notifier, tried with a held job on 26.11.2026): every one carries
(text, printer-uri, printer-name, printer-state, printer-state-reasons as "a,b-error", accepting); a job's also
(job-id, job-state, job-state-reasons, job-name, impressions-completed). Members: JobCreated, JobState, JobStopped,
JobCompleted, JobProgress, PrinterStateChanged…; the job's state says more than the member, so that is what counts.
"""
from dataclasses import dataclass, field

import cups  # reasons() and its texts (cups.py)

GRACE = 60          # seconds a job may be connecting to its printer before it "isn't answering"
REPEAT_GAP = 600    # seconds before the same problem of the same printer is told again
# A card about a job held up: cancel it, or see the queue in Settings › Printers › Jobs (notify.py, #3686)
JOB_ACTIONS = [("cancel", "Cancel job"), ("queue", "Open queue")]
JOB_PRINTING, JOB_STOPPED, JOB_CANCELED, JOB_ABORTED, JOB_COMPLETED = 5, 6, 7, 8, 9

# Reasons that hold a job up until someone does something, with what to do
PROBLEMS = {
    "media-empty": "Load paper: printing goes on by itself.",
    "media-needed": "Load paper: printing goes on by itself.",
    "media-jam": "Clear the jam: printing goes on by itself.",
    "input-tray-missing": "Put the paper tray back.",
    "output-area-full": "Empty the output tray.",
    "door-open": "Close it to go on printing.",
    "cover-open": "Close it to go on printing.",
    "interlock-open": "Close it to go on printing.",
    "toner-empty": "Replace the toner cartridge.",
    "marker-supply-empty": "Replace the ink cartridge.",
    "marker-waste-full": "Replace the waste ink box.",
    "spool-area-full": "The printer's memory is full: try fewer pages at a time.",
}
NOT_ANSWERING = {"offline", "timed-out", "shutdown"}
CONNECTING = "connecting-to-device"
LOW = {"toner-low", "marker-supply-low", "marker-waste-almost-full"}
NOT_ANSWERING_HINT = "Is it on, and on this network? The job waits for it."


@dataclass
class Notice:
    key: str                  # its stack tag: a newer card with the same key takes its place
    title: str
    body: str
    kind: str                 # done | problem | low
    job: int | None = None    # the job its Cancel button cancels
    actions: list = field(default_factory=list)  # [(id, label)]


def label(name):
    """A queue name as a person reads it: HP_LaserJet_M209dw_545CDE → HP LaserJet M209dw 545CDE."""
    return (name or "The printer").replace("_", " ")


def parse(args):
    """A signal's arguments as a dict; job fields only on a job's signal."""
    a = list(args) + [None] * 11
    reasons = {r["reason"] for r in cups.reasons((a[4] or "none").split(","))}
    ev = {"printer": a[2], "printer_state": a[3], "reasons": reasons}
    if a[6] is not None:
        ev.update(job=a[6], job_state=a[7], job_reasons=set((a[8] or "").split(",")) - {"", "none"},
                  title=a[9] or "A document", pages=a[10])
    return ev


class Alerts:
    """Feed it with event() and printers(); each returns (notices to show, keys to take away). memory is
    {printer: [low reasons told]}, kept by the caller; changed says it needs saving."""

    def __init__(self, memory=None, labels=None):
        self.memory = {k: list(v) for k, v in (memory or {}).items()}
        self.changed = False
        self.labels = labels if labels is not None else {}  # {queue name: the name print dialogs show}
        self.active = {}      # {printer: {problem reason}} shown now
        self.told = {}        # {(printer, reason): when}, for REPEAT_GAP
        self.connecting = {}  # {printer: {since, job, told}}
        self.jobs_told = set()

    def name(self, printer):
        return self.labels.get(printer) or label(printer)

    def event(self, member, args, now):
        ev = parse(args)
        printer = ev["printer"]
        show, gone = [], []
        if "job" in ev:
            show += self._job(ev, now, gone)
        show += self._problems(printer, ev, now, gone)
        show += self._low(printer, ev["reasons"])
        return show, gone

    def _job(self, ev, now, gone):
        job, state, printer, title = ev["job"], ev["job_state"], ev["printer"], ev["title"]
        if state == JOB_PRINTING and CONNECTING in ev["reasons"]:
            self.connecting.setdefault(printer, {"since": now, "job": job, "told": False})
        elif printer in self.connecting and (state != JOB_PRINTING or CONNECTING not in ev["reasons"]):
            self.connecting.pop(printer)
            gone.append(f"{printer}:answering")
        if state < JOB_CANCELED or job in self.jobs_told:
            return []
        self.jobs_told.add(job)
        # The job is over: what held it up has nothing left to hold, and the next job's problems are news again
        gone += [f"{printer}:{r}" for r in sorted(self.active.pop(printer, set()))]
        self.told = {k: v for k, v in self.told.items() if k[0] != printer}
        if state == JOB_COMPLETED:
            pages = ev["pages"]
            body = self.name(printer) + (f" · {pages} page{'s' if pages != 1 else ''}" if pages else "")
            return [Notice(f"job-{job}", f"Printed {title}", body, "done")]
        if state == JOB_CANCELED and "job-canceled-at-device" not in ev["job_reasons"]:
            return []  # canceled here, by the user: they know
        return [self._failed(ev, "Canceled at the printer." if state == JOB_CANCELED else self._why(ev))]

    def _failed(self, ev, why):
        return Notice(f"job-{ev['job']}", f"Couldn't print {ev['title']}", f"{self.name(ev['printer'])}: {why}",
                      "problem")

    def failed(self, args, why):
        """The notice for a job CUPS called completed and the printer's own record says failed (outcome.py), in place
        of event()'s "Printed" one."""
        return self._failed(parse(args), why)

    def _why(self, ev):
        for r in sorted(ev["reasons"] & set(PROBLEMS)):
            return cups.REASON_TEXT.get(r, r)
        reasons = ev["job_reasons"] - {"job-printing", "processing-to-stop-point"}
        if "document-format-error" in reasons or "document-unprintable-error" in reasons:
            return "It couldn't read the document."
        return "The printer refused the job." if reasons else "CUPS gave up on it."

    def _problems(self, printer, ev, now, gone):
        now_problems = ev["reasons"] & (set(PROBLEMS) | NOT_ANSWERING)
        before = self.active.get(printer, set())
        gone += [f"{printer}:{r}" for r in sorted(before - now_problems)]
        self.active[printer] = now_problems
        show = []
        for r in sorted(now_problems - before):
            if now - self.told.get((printer, r), -REPEAT_GAP) < REPEAT_GAP:
                continue
            self.told[(printer, r)] = now
            job = ev.get("job")
            if r in NOT_ANSWERING:
                title, hint = f"{self.name(printer)} isn't answering", NOT_ANSWERING_HINT
            else:
                title, hint = f"{self.name(printer)}: {cups.REASON_TEXT.get(r, r)}", PROBLEMS[r]
            show.append(Notice(f"{printer}:{r}", title, hint, "problem", job,
                               JOB_ACTIONS if job else []))
        return show

    def _low(self, printer, reasons, supplies=()):
        told = self.memory.get(printer, [])
        new = sorted((reasons & LOW) - set(told))
        if not new:
            return []
        self.memory[printer] = told + new
        self.changed = True
        # The HP says 0 % while it still prints well ("very low" mode), so 0 reads as almost empty, not empty
        left = [f"{s['name']}: {s['level']}% left. " if s["level"] > 0 else f"{s['name']}: almost empty. "
                for s in supplies if s.get("low") and s.get("level") is not None]
        words = " and ".join(cups.REASON_TEXT.get(r, r) for r in new)
        body = "".join(left) + "It prints on until it runs out: have a new one ready."
        return [Notice(f"{printer}:low", f"{self.name(printer)}: {words}", body, "low")]

    def check(self, now):
        """A job connecting for GRACE seconds: its printer isn't answering. Call it at next_check()."""
        show = []
        for printer, c in self.connecting.items():
            key = (printer, "answering")
            if c["told"] or now - c["since"] < GRACE:
                continue
            c["told"] = True
            if now - self.told.get(key, -REPEAT_GAP) >= REPEAT_GAP:
                self.told[key] = now
                show.append(Notice(f"{printer}:answering", f"{self.name(printer)} isn't answering",
                                   NOT_ANSWERING_HINT, "problem", c["job"], JOB_ACTIONS))
        return show

    def next_check(self, now):
        """Seconds until check() may have something to say, or None."""
        waits = [c["since"] + GRACE - now for c in self.connecting.values() if not c["told"]]
        return max(0, min(waits)) if waits else None

    def printers(self, printers):
        """A read of the printers (cups.printers): low toner or ink is told once; a printer that answers with no
        supply low is forgotten, so the next cartridge running low is told again."""
        show = []
        for p in printers:
            if p.get("dnssd_name"):
                self.labels[p["name"]] = p["dnssd_name"]
            if p.get("state") == "unreachable":
                continue
            reasons = {r["reason"] for r in p.get("reasons", [])}
            if any(s.get("low") for s in p.get("supplies", [])) and not reasons & LOW:
                ink = any("ink" in (s.get("type") or "") for s in p["supplies"])
                reasons.add("marker-supply-low" if ink else "toner-low")
            if reasons & LOW:
                show += self._low(p["name"], reasons, p.get("supplies", []))
            elif p.get("supplies") and p["name"] in self.memory:
                del self.memory[p["name"]]
                self.changed = True
        return show, []
