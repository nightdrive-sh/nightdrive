"""A session's change heard on the signal bus (session.status: the bar's look, every few seconds), so that the snapshot
on the Hub (snapshot.py) has it within seconds with no page open: a lid close leaves no time to write one (#6081).
Looking oftener would cost ~0.3 s of CPU each time; this costs a look only when something changed. With no bus the look
once a minute (state.py) remains.
"""
import os
import sys
import threading

sys.path.append(os.path.join(os.path.dirname(os.path.realpath(__file__)), "../../signals"))
import follow  # noqa: E402

TOPIC = "session.status"    # passes for a new session and an ended one too


def start(changed):
    """changed(): called at each change, and when the bus is back, as one may have been missed; in a thread of its own"""
    threading.Thread(target=follow.follow, args=([TOPIC], changed, changed), daemon=True, name="session-signals").start()
