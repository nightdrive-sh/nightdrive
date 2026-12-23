"""What a run stopped midway would leave behind: its children still at work and its temporary files. thumbs.py is stopped
with SIGTERM each time the grid moves on to another folder; the default action ended only itself, and its ffmpeg or
pdftoppm went on alone, its folder left in /tmp (#5787).

Whatever is made goes through here, under one lock: stop() takes it for good, so that the other threads can't start
anything new (nor mark a file as failed because its drawing was killed) between the clearing and the end.
"""
import contextlib, os, shutil, signal, subprocess, tempfile, threading

_gate = threading.RLock()    # R: a second signal may come while stop() runs, in the same thread
_children, _paths = set(), set()


def run(cmd, timeout, check=False, capture_output=True):
    """subprocess.run, for a child that stop() ends. In a process group of its own, so that what it started goes too"""
    pipe = subprocess.PIPE if capture_output else None
    with _gate:
        p = subprocess.Popen(cmd, stdout=pipe, stderr=pipe, process_group=0)
        _children.add(p)
    try:
        out, err = p.communicate(timeout=timeout)
    except BaseException:
        _kill(p)
        p.communicate()
        raise
    finally:
        with _gate:
            _children.discard(p)
    if check and p.returncode:
        raise subprocess.CalledProcessError(p.returncode, cmd, out, err)
    return subprocess.CompletedProcess(cmd, p.returncode, out, err)


@contextlib.contextmanager
def folder():
    """A temporary folder, removed at the end or by stop()"""
    with _gate:
        path = tempfile.mkdtemp()
        _paths.add(path)
    try:
        yield path
    finally:
        _remove(path)


@contextlib.contextmanager
def part(folder):
    """An empty file in folder to write and move into its place; removed if it is still there at the end"""
    with _gate:
        fd, path = tempfile.mkstemp(dir=folder, suffix=".part")
        _paths.add(path)
    os.close(fd)
    try:
        yield path
    finally:
        _remove(path)


def _remove(path):
    if os.path.isdir(path):
        shutil.rmtree(path, ignore_errors=True)
    else:
        with contextlib.suppress(OSError):
            os.unlink(path)
    with _gate:
        _paths.discard(path)


def _kill(p):
    if p.returncode is None:     # not waited for yet, so its number is still its own
        with contextlib.suppress(OSError):
            os.killpg(p.pid, signal.SIGKILL)


def stop(code):
    """Ends the process now, with its children and temporary files, not waiting for the threads' work"""
    _gate.acquire()              # never released
    children = list(_children)
    for p in children:
        _kill(p)
    for p in children:           # gone before their folders are, or one could still write there
        with contextlib.suppress(subprocess.TimeoutExpired):
            p.wait(timeout=2)
    for path in list(_paths):
        _remove(path)
    os._exit(code)


def stop_on_signals():
    """Not 0 as the exit code: Thumbs.qml takes 0 as a run that went through"""
    for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(s, lambda number, _: stop(128 + number))
