"""OpenSCAD's command line (#4586, #4626): a template's .scad and its fields' values to an STL.

Forge's own templates run as they are. One of the user's (their folder: Claude wrote it, or it came from somewhere) is
code from outside, and OpenSCAD's include, import and surface read files: it runs in bubblewrap, where there is no
network and no home, only the system's programs and fonts and that one file, with limits to the memory and the time it
takes. Without bubblewrap it isn't run at all.
"""
import os
import re
import resource
import shutil
import subprocess

TIMEOUT = 60                # seconds; the slowest of Forge's own takes one
MEMORY = 4 << 30            # bytes, of one that runs apart
LARGEST = 256 << 20         # and of the STL it writes
INSIDE = "/template.scad"   # what the file is there
SYSTEM = ("/etc/fonts", "/var/cache/fontconfig", "/etc/ld.so.cache", "/etc/alternatives")


class TemplateError(Exception):
    """Its text is for the user."""


def command():
    """openscad's path, or None. FORGE_OPENSCAD: one that isn't installed."""
    return os.environ.get("FORGE_OPENSCAD") or shutil.which("openscad")


def literal(value):
    """A value in OpenSCAD's language. -D takes code, so what the user typed must not be able to end the string: every
    letter but the plainest is written as its number."""
    if isinstance(value, str):
        return '"%s"' % "".join(c if c.isascii() and c.isalnum() else "\\U%06x" % ord(c) for c in value)
    return "%g" % value


def apart(exe, path, folder):
    """bwrap's command line up to the program: it sees the template at INSIDE and writes to /out, which is `folder`."""
    bwrap = shutil.which("bwrap")
    if not bwrap:
        raise TemplateError("bubblewrap, which keeps your own templates away from your files, isn't installed: sudo dnf install bubblewrap")
    args = [bwrap, "--unshare-all", "--die-with-parent", "--new-session", "--clearenv", "--setenv", "PATH", "/usr/bin",
            "--setenv", "HOME", "/tmp", "--setenv", "LANG", "C.UTF-8", "--setenv", "QT_QPA_PLATFORM", "offscreen",
            "--ro-bind", "/usr", "/usr", "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp"]
    for name in ("bin", "lib", "lib64"):
        args += ["--symlink", "usr/" + name, "/" + name]
    for p in SYSTEM:
        args += ["--ro-bind-try", p, p]
    exe = os.path.realpath(exe)
    if not exe.startswith("/usr/"):         # FORGE_OPENSCAD
        args += ["--ro-bind", exe, exe]
    return [*args, "--ro-bind", path, INSIDE, "--bind", folder, "/out", "--chdir", "/out"]


def limits():
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY, MEMORY))
    resource.setrlimit(resource.RLIMIT_FSIZE, (LARGEST, LARGEST))
    # Out of memory it aborts, which is a template's fault and no crash to report. 1, as 0 doesn't hold back a core that is
    # piped to a program (systemd-coredump): core(5), and fs/coredump.c
    resource.setrlimit(resource.RLIMIT_CORE, (1, 1))


def make(path, vals, out, own=False, timeout=TIMEOUT):
    """The STL at `out`. Returns OpenSCAD's warnings, which it goes on from. `own`: a template of the user's."""
    exe = command()
    if not exe:
        raise TemplateError("OpenSCAD, which makes the models, isn't installed: sudo dnf install openscad")
    given = [x for name, v in vals.items() for x in ("-D", "%s=%s" % (name, literal(v)))]
    if own:
        argv = [*apart(exe, path, os.path.dirname(out)), os.path.realpath(exe), "--export-format", "binstl",
                "-o", "/out/" + os.path.basename(out), *given, INSIDE]
    else:
        argv = [exe, "--export-format", "binstl", "-o", out, *given, path]
    try:
        # No window of its own, whatever the session: it only writes the file
        r = subprocess.run(argv, capture_output=True, text=True, errors="replace", stdin=subprocess.DEVNULL, timeout=timeout,
                           env={**os.environ, "QT_QPA_PLATFORM": "offscreen"}, preexec_fn=limits if own else None)
    except subprocess.TimeoutExpired:
        raise TemplateError("making the model took over %s and was stopped" % ("a minute" if timeout == 60 else "%d seconds" % timeout)) from None
    except OSError as e:
        raise TemplateError("OpenSCAD didn't start: %s" % e.strerror) from None
    lines = [line.strip() for line in r.stderr.replace(INSIDE, os.path.basename(path)).splitlines() if line.strip()]
    if r.returncode or not os.path.exists(out) or not os.path.getsize(out):
        wrong = [line for line in lines if re.match(r"ERROR|bwrap:", line)] or [line for line in lines if re.match("WARNING|Current top level object", line)]
        killed = "it took too much memory or made too big a file" if own and r.returncode not in (0, 1) else "OpenSCAD gave no reason"
        raise TemplateError("the model can't be made with these: %s" % (" ".join(wrong[:2]) or killed))
    return [line for line in lines if re.match("ERROR|WARNING|DEPRECATED", line)]
