"""How the last run ended when the record can't tell: a rebuild has none to write to, and an upload may stop before it opens it
(no rclone). What the window started has nobody at its stderr, so this is where its row finds why nothing came of it.

  ~/.local/state/nightdrive/photos/ended-CLOUD.json    {"what": "rebuild", "kind": "unreachable", "text": …}; none when all is well"""
import contextlib
import json

from . import Stop, conf

QUIET = ("busy", "held", "mismatch")        # nothing was wrong with the run; a mismatch is on record, by its photos


def _file(cloud):
    return conf.states() / f"ended-{cloud}.json"


def read(cloud):
    try:
        got = json.loads(_file(cloud).read_text())
        return {k: str(got[k]) for k in ("what", "kind", "text")}
    except (OSError, ValueError, KeyError, TypeError):
        return None


def note(cloud, what, stop):
    """stop: the Stop that ended an upload, verify or rebuild, or None"""
    with contextlib.suppress(OSError):          # it is only told
        if stop and stop.kind not in QUIET:
            conf.write(_file(cloud), {"what": what, "kind": stop.kind, "text": str(stop)})
        elif not stop or stop.kind == "mismatch":
            # What couldn't be read back is so until the same run reads it, however well the others go
            if (had := read(cloud)) and (had["what"] == what or had["kind"] != "unread"):
                _file(cloud).unlink()


@contextlib.contextmanager
def noted(cloud, what):
    """A run that raises its Stop, as what is outside the record does"""
    try:
        yield
    except Stop as e:
        note(cloud, what, e)
        raise
