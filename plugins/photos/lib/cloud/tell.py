"""photos.cloud.full, .error and .mismatch on the signal bus (../../signals.json), whose default rules are the only notifications
Photos Cloud shows: what goes well is seen in the window alone."""
import sys
import time
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[4] / "config/signals"))

DAY = 86400
RUNS = 4        # so many failed runs too: a computer that slept for a day after one has tried only that once


def emit(topic, data):
    import rules_defaults
    rules_defaults.emit_or_notify(topic, data, src="photos")


def _iso(t):
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(t))


def failing(remote, f, failed, stop, now):
    """What is told of runs that don't go well (auto.after's f), as a list of what was told: each only once until one does"""
    data = {"remote": remote, "since": _iso(f["since"]), "count": len(failed)}
    if stop and stop.kind == "full":
        if "full" in f["told"]:
            return []
        emit("photos.cloud.full", {**data, "text": str(stop)})
        return ["full"]
    if "error" in f["told"] or f["runs"] < RUNS or now - f["since"] < DAY:
        return []
    many = "1 photo hasn't" if len(failed) == 1 else f"{len(failed)} photos haven't"
    emit("photos.cloud.error", {**data, "text": str(stop) if stop else f"{many} been uploaded. {failed[0]['file']}: {failed[0]['why']}"})
    return ["error"]


def mismatch(remote, got):
    """What verify, or a look before an original is removed, found otherwise than it was sent"""
    n, lost = got["mismatched"], got["lost"]
    if n:
        emit("photos.cloud.mismatch", {"remote": remote, "count": n, "lost": lost, "text":
             f"{n} of the files in the cloud {'is' if n == 1 else 'are'} missing or damaged. " + (
                 f"{lost} of them {'is' if lost == 1 else 'are'} only there." if lost else
                 f"{'It is' if n == 1 else 'They are'} on this computer, and {'it is' if n == 1 else 'they are'} uploaded again next time.")})
