"""Whether a job CUPS calls completed did print, by the printer's own record of it (notify.py asks before "Printed").

CUPS's word isn't enough: its ipp backend ends well whatever the printer made of the document. Nor is the printer's job
state always: a Samsung C43x that can't decode a URF prints an error page and says job-completed-successfully (#5082). But
it also says how much of the document it read (job-k-octets), and after a failure that is less than CUPS sent."""
import getpass
import time

import cups

JOB_TEST = "job.test"                    # ipptool request: one job of the local CUPS
PRINTER_JOBS_TEST = "printer-jobs.test"  # ipptool request: a printer's jobs, finished or not
TIMEOUT = 15        # seconds the printer may take: a Samsung C43x lists its last 40 jobs in 4
EVERY = 5           # seconds between looks at a job the printer hasn't finished
GRACE = 15          # seconds its record may be missing before the printer counts as one that doesn't tell
LIMIT = 3600        # seconds a job may wait at the printer (no paper: CUPS called it completed 230 s too early)
SLACK = 5           # seconds CUPS's clock and the printer's may differ in when the job began
CANCELED, ABORTED = 7, 8
KEYWORD = 15        # the Samsung cuts its reasons to this ("job-completed-s"), so only as much is compared


def failure(queue, job, title, judged):
    """Why the job failed, as a sentence for the person, or None when it printed or the printer doesn't tell. Waits
    until the printer has finished it. judged: the printer's ids of the jobs told of before, a set this adds to; one
    call at a time for a printer, in the order of its jobs (notify.py)."""
    uri = next((d["uri"] for d in cups.destinations() if d["name"] == queue), None)
    uri = cups.ipp_uri(uri)
    if not uri or not uri.startswith(("ipp://", "ipps://")):
        return None
    user = getpass.getuser()
    ours = (cups.ipp(f"{cups.CUPS_URI}jobs/{job}", JOB_TEST, user=user) or [{}])[0]
    age = since(ours, "time-at-creation")
    if age is None:
        return None
    start = seen = time.monotonic()
    while True:
        def listed(which):
            return record(cups.ipp(uri, PRINTER_JOBS_TEST, timeout=TIMEOUT, user=user, which=which), title,
                          age + time.monotonic() - start, judged)
        waiting = listed("not-completed")  # before the finished ones: it may finish between the two
        theirs = listed("completed")
        if theirs:
            judged.add(theirs.get("job-id"))
            return judge(theirs, ours)
        now = time.monotonic()
        if waiting:
            seen = now
        if now - seen >= GRACE:
            return None
        if now - start >= LIMIT:
            return "The printer hasn't finished it: look at the printer."
        time.sleep(EVERY)


def since(job, attribute):
    """Seconds since the job's time-at-…, by the clock of the one who lists it (job-printer-up-time), or None."""
    then, now = job.get(attribute), job.get("job-printer-up-time")
    return now - then if isinstance(then, int) and isinstance(now, int) else None


def record(jobs, title, age, judged):
    """The printer's record of the job of this name that CUPS made age seconds ago, or None. The printer numbers jobs
    its own way, so it is the first one of that name begun since then and not judged yet: an earlier print of the
    same file has a record of its own."""
    found = [j for j in jobs or [] if j.get("job-name") == title and j.get("job-id") not in judged
             and since(j, "time-at-creation") is not None and since(j, "time-at-creation") <= age + SLACK]
    return min(found, key=lambda j: (j["time-at-creation"], j.get("job-id") or 0), default=None)


def judge(theirs, ours):
    """The reason from the printer's record (theirs) and CUPS's (ours) of the same job, or None."""
    state = theirs.get("job-state")
    reasons = {r[:KEYWORD] for r in cups.as_list(theirs.get("job-state-reasons"))}
    if state == CANCELED:
        return "Canceled at the printer."
    if state == ABORTED:
        unreadable = {"document-format-error", "document-unprintable-error"}
        if reasons & {r[:KEYWORD] for r in unreadable}:
            return "It couldn't read the document."
        return "The printer gave up on it."
    # A URF goes to the printer as it is (urf.py), so the sizes are of the same bytes; another format went through
    # CUPS's filters. CUPS rounds its KiB up and the printer its own down. 0: a printer that doesn't count.
    got, sent = theirs.get("job-k-octets"), ours.get("job-k-octets")
    if ours.get("document-format") == "image/urf" and isinstance(got, int) and isinstance(sent, int) \
            and 0 < got < sent - 1:
        return f"It stopped reading the document at {got} of {sent} KB. The paper may say why."
    return None
