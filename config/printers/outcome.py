"""Whether a job CUPS calls completed did print, by the printer's own record of it (notify.py asks before "Printed").

CUPS's word isn't enough: its ipp backend ends well whatever the printer made of the document. Nor is the printer's job
state always: a Samsung C43x that can't decode a URF prints an error page and says job-completed-successfully (#5082). But
it also says how much of the document it read (job-k-octets), and after a failure that is less than CUPS sent."""
import getpass

import cups

JOB_TEST = "job.test"                  # ipptool request: one job of the local CUPS
PRINTER_JOBS_TEST = "printer-jobs.test"  # ipptool request: the jobs a printer has finished
TIMEOUT = 15        # seconds the printer may take: a Samsung C43x lists its last 40 jobs in 4
RECENT = 300        # seconds since the printer finished a job for it to be the one CUPS just called completed
CANCELED, ABORTED = 7, 8


def failure(queue, job, title):
    """Why the job failed, as a sentence for the person, or None when it printed or the printer doesn't tell."""
    uri = next((d["uri"] for d in cups.destinations() if d["name"] == queue), None)
    uri = cups.ipp_uri(uri)
    if not uri or not uri.startswith(("ipp://", "ipps://")):
        return None
    theirs = latest(cups.ipp(uri, PRINTER_JOBS_TEST, timeout=TIMEOUT, user=getpass.getuser()), title)
    if not theirs:
        return None
    ours = cups.ipp(f"{cups.CUPS_URI}jobs/{job}", JOB_TEST, user=getpass.getuser())
    return judge(theirs, ours[0] if ours else {})


def latest(jobs, title):
    """The printer's record of the job of this name it finished last, None when that was long ago: the printer numbers
    jobs its own way, and prints one at a time. Its times are seconds of its own clock (job-printer-up-time)."""
    found = [j for j in jobs or [] if j.get("job-name") == title and isinstance(j.get("time-at-completed"), int)]
    if not found:
        return None
    last = max(found, key=lambda j: (j["time-at-completed"], j.get("job-id") or 0))
    now = last.get("job-printer-up-time")
    return last if isinstance(now, int) and now - last["time-at-completed"] <= RECENT else None


def judge(theirs, ours):
    """The reason from the printer's record (theirs) and CUPS's (ours) of the same job, or None."""
    state = theirs.get("job-state")
    reasons = set(cups.as_list(theirs.get("job-state-reasons")))
    if state == CANCELED:
        return "Canceled at the printer."
    if state == ABORTED:
        if reasons & {"document-format-error", "document-unprintable-error"}:
            return "It couldn't read the document."
        told = sorted(r for r in reasons if r not in ("none", "aborted-by-system", "job-completed-with-errors"))
        return f"The printer gave up on it ({', '.join(told)})." if told else "The printer gave up on it."
    # A URF goes to the printer as it is (urf.py), so the sizes are of the same bytes; another format went through
    # CUPS's filters. CUPS rounds its KiB up and the printer its own down. 0: a printer that doesn't count.
    got, sent = theirs.get("job-k-octets"), ours.get("job-k-octets")
    if ours.get("document-format") == "image/urf" and isinstance(got, int) and isinstance(sent, int) \
            and 0 < got < sent - 1:
        return f"It stopped reading the document at {got} of {sent} KB. The paper may say why."
    return None
