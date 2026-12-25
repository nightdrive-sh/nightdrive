"""Signals with who sent them (#5983), which Python's own handlers don't tell: a thread takes them with sigwaitinfo."""
import signal
import threading

import gpu_who


def sender(pid):
    """about() the process that sent one. It may be gone by now (pkill's life is short): then its pid alone. 0: the
    kernel, as when a terminal closes."""
    if not pid:
        return {"pid": 0, "what": "the kernel"}
    a = gpu_who.about(pid)
    return a if a["what"] != "?" else {"pid": pid, "what": "a program gone by now"}


def listen(signals, handle):
    """handle(signal, sender's about()) for each that comes, in a thread. The signals must be blocked already, in the
    main thread before any other starts, or they do what they do by default."""
    def wait():
        # The caller's alarm must interrupt the main thread's wait, not this one
        signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGALRM})
        while True:
            got = signal.sigwaitinfo(signals)
            handle(got.si_signo, sender(got.si_pid))
    threading.Thread(target=wait, name="signals", daemon=True).start()
