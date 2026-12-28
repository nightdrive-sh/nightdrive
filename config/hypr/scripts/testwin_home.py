"""testwin's throwaway home (#5044): what a test window's program gets instead of the user's own files and session.

An app's test window ran on the user's real state: Text took a kept unsaved draft into the window and dropped its file,
then was killed with the only copy of it, and Inbox marked the newest message read. So each test window has a folder of
its own, gone once the window is closed:

  home/  its HOME, with every XDG folder at its default place in it. It starts empty but for the look: the theme, the
         shared settings, the region, the fonts' and GTK's settings (LOOK), all copies, and the commands the desk has in
         ~/.local/bin, as this checkout's. `claude` there is a stand-in that refuses, and so is `ssh` with those that use
         it (REFUSED): ssh takes its keys from the user's real home whatever HOME says.
  run/   its XDG_RUNTIME_DIR: no signal bus, session bus, systemd, sound, Hyprland socket or Quickshell of the user's.
         Only Wayland's socket is reached, by its full path (WAYLAND_DISPLAY), and no X server (X11). And alsa.conf, ALSA's whole
         configuration, empty: no sequencer and no sound card (ALSA_CONFIG_PATH). /dev/snd is the same in every
         home, so Studio's engine listed the user's Launchkey and took it out of their own Studio's DAW mode, and a
         program falling back to ALSA without PipeWire's socket would play on the speakers (#5294).

Nothing in it links to the user's data, as an app may follow a link and write there. Fonts and icons are found where
they are, by fontconfig's configuration and XDG_DATA_DIRS, which programs only read.

More comes with --copy PATH (the user's own, copied to the same place) and --fill DIR (made-up data laid out as a home).
What lets a program reach the Hub, Claude or another machine as the user is never copied (NEVER). A
full path inside copied data (a kept draft of /home/me/notes.txt) still leads to the original, which can only be read:
testwin_guard.py keeps the user's home from being written to, and their disks out of reach.
"""
import os
import shutil
import stat
import tempfile
from xml.sax.saxutils import escape

REPO = os.path.normpath(os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "..", ".."))
PREFIX = "nd-testwin-"
MAX_COPY = 1 << 30       # bytes of --copy and --fill: /tmp is in memory
# The XDG folders, and their places in a home when their variable isn't set
XDG = {"XDG_CONFIG_HOME": ".config", "XDG_DATA_HOME": ".local/share", "XDG_STATE_HOME": ".local/state",
       "XDG_CACHE_HOME": ".cache"}
# Copied from the user's home for the look, each when it is there
LOOK = (".cache/nightdrive/theme.json", ".config/nightdrive/settings", ".config/locale.conf", ".config/gtk-3.0",
        ".config/gtk-4.0", ".config/qt6ct", ".config/kdeglobals", ".config/dconf/user")
# Never copied, whatever --copy names: the Hub's address and key, Claude's login and runs, keys to other machines. A
# name ending in * matches any that starts so. The settings' .git is there for its remote (nightdrive sync), and
# .local/bin for the real claude: commands() makes the window's own
NEVER = (".config/nightdrive/hub.json", ".config/nightdrive/settings/.git", ".local/state/nightdrive/hub", ".claude*",
         ".config/anthropic", ".ssh", ".gnupg", ".local/share/keyrings", ".local/bin")
# Nor a file of these names: a run's pid in copied Tasks data is the user's own live one, which Stop would end
NEVER_NAMES = (".pid", ".hold")
# The X server's: a test window opens on Wayland only, where Hyprland always knows its process. A window of X11 says
# itself whose it is, or doesn't, and an old browser hands over to a running one through the X server (#5747)
X11 = ("DISPLAY", "XAUTHORITY")
# A Claude session's and the user's session's, which name no path of theirs (those that do go by their value: inside()).
# CLAUDECODE stays: our commands take it as "not the user's own" and leave their windows alone (#4445)
DROP = (*X11, "HYPRLAND_INSTANCE_SIGNATURE", "SWAYSOCK", "NIGHTDRIVE_TASK", "NIGHTDRIVE_PM", "NIGHTDRIVE_MCP",
        "NIGHTDRIVE_RUNS", "NIGHTDRIVE_CHAT", "NIGHTDRIVE_TASKS_BY", "NIGHTDRIVE_SIGNALS")
DROP_PREFIXES = ("CLAUDE_", "ANTHROPIC_")
DROP_SUFFIXES = ("_TOKEN", "_API_KEY")
REFUSED = ("claude", "ssh", "scp", "sftp", "rsync")     # commands that would act as the user
# libasound's configuration in place of /usr/share/alsa/alsa.conf: defining nothing, it has no "default" or "hw" for a
# program to open, sound card or sequencer (snd_seq_open fails, "Unknown SEQ default")
ALSA_CONF = "# testwin (#5294): no MIDI devices and no sound card for a test window's program\n"
STAND_IN = "#!/bin/sh\necho \"${0##*/} isn't run from a test window (nightdrive testwin)\" >&2\nexit 1\n"


class HomeRefused(Exception):
    """A --copy or --fill that can't be done, said for the one who ran testwin."""


def inside(path, folder):
    """path is folder or in it, by name and not by what links lead to."""
    path, folder = os.path.normpath(path), os.path.normpath(folder)
    return folder != "/" and (path == folder or path.startswith(folder + "/"))


def xdg(env, var):
    """The user's own XDG folder: its variable's, or its default."""
    return env.get(var) or os.path.join(env["HOME"], XDG[var])


def place(path, env):
    """Where in a home the user's path is (".config/deck"), also from an XDG folder they keep elsewhere, or None."""
    for var, default in XDG.items():
        if inside(path, xdg(env, var)):
            return os.path.normpath(os.path.join(default, os.path.relpath(path, xdg(env, var))))
    return os.path.relpath(path, env["HOME"]) if inside(path, env["HOME"]) else None


def source(rel, env):
    """place()'s other way: the user's own file for a place in a home."""
    for var, default in XDG.items():
        if inside(rel, default):
            return os.path.normpath(os.path.join(xdg(env, var), os.path.relpath(rel, default)))
    return os.path.join(env["HOME"], rel)


def never(path, env):
    rel = place(path, env)
    if rel is None:
        return False
    return any(rel.startswith(n[:-1]) if n.endswith("*") else inside(rel, n) for n in NEVER)


class Copier:
    """Files and folders copied as plain ones: a link becomes what it leads to, so nothing in the throwaway home leads
    back. Sockets, pipes and dangling links are left out, and what NEVER and NEVER_NAMES name; with made_up (--fill,
    which may itself lie in a folder of those) only where a link leads there."""
    def __init__(self, env, made_up=False):
        self.env, self.made_up, self.left = env, made_up, MAX_COPY

    def skip(self, src, real):
        if self.made_up and not os.path.islink(src):
            return False
        return src.endswith(NEVER_NAMES) or never(src, self.env) or never(real, self.env)

    def copy(self, src, dst, above=()):
        real = os.path.realpath(src)
        if self.skip(src, real):
            return
        try:
            st = os.stat(src)
        except OSError:
            return
        if stat.S_ISDIR(st.st_mode):
            if real in above:    # a link back up the tree
                return
            os.makedirs(dst, mode=0o700, exist_ok=True)
            for name in os.listdir(src):
                self.copy(os.path.join(src, name), os.path.join(dst, name), (*above, real))
        elif stat.S_ISREG(st.st_mode):
            self.left -= st.st_size
            if self.left < 0:
                raise HomeRefused(f"more than {MAX_COPY >> 20} MB to copy: name only what the picture needs")
            os.makedirs(os.path.dirname(dst), mode=0o700, exist_ok=True)
            shutil.copy2(src, dst)
            os.chmod(dst, stat.S_IMODE(st.st_mode) | stat.S_IRUSR | stat.S_IWUSR)


def fonts_conf(env):
    """The throwaway home's fontconfig: the user's own configuration and fonts, read where they are."""
    conf = os.path.join(xdg(env, "XDG_CONFIG_HOME"), "fontconfig")
    data = xdg(env, "XDG_DATA_HOME")
    lines = [f"<dir>{escape(d)}</dir>" for d in (os.path.join(data, "fonts"), os.path.join(env["HOME"], ".fonts"))]
    lines += [f'<include ignore_missing="yes">{escape(os.path.join(conf, n))}</include>' for n in ("conf.d", "fonts.conf")]
    return '<?xml version="1.0"?>\n<!DOCTYPE fontconfig SYSTEM "urn:fontconfig:fonts.dtd">\n<fontconfig>\n  ' \
        + "\n  ".join(lines) + "\n</fontconfig>\n"


def write(path, text, mode=0o600):
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    with open(path, "w") as f:
        f.write(text)
    os.chmod(path, mode)


def repo_commands(repo):
    """This checkout's commands by name: bin/ and each plugin's bin/."""
    out = {}
    plugins = os.path.join(repo, "plugins")
    folders = [os.path.join(plugins, p, "bin") for p in sorted(os.listdir(plugins))] if os.path.isdir(plugins) else []
    for d in (os.path.join(repo, "bin"), *folders):
        for n in os.listdir(d) if os.path.isdir(d) else ():
            path = os.path.join(d, n)
            if os.path.isfile(path) and os.access(path, os.X_OK):
                out.setdefault(n, path)
    return out


def commands(home, env, repo):
    """home's ~/.local/bin, made after every copy, which would write through these links: the commands the user has in theirs (what is installed shows as on the desk), each as this
    checkout's, so the window runs the code it tests, or the system's (deck). One of neither is left out: it may have
    the user's login beside it. A made-up one of --fill's stays."""
    folder, theirs = os.path.join(home, ".local/bin"), os.path.join(env["HOME"], ".local/bin")
    os.makedirs(folder, mode=0o700, exist_ok=True)
    ours = repo_commands(repo)
    for n in {"nightdrive", *(os.listdir(theirs) if os.path.isdir(theirs) else ())} - {*REFUSED, *os.listdir(folder)}:
        real = os.path.realpath(os.path.join(theirs, n))
        if n in ours:
            os.symlink(ours[n], os.path.join(folder, n))
        elif os.path.isfile(real) and not inside(real, os.path.realpath(env["HOME"])):
            os.symlink(real, os.path.join(folder, n))
    for n in REFUSED:
        if n == "claude" or not os.path.exists(os.path.join(folder, n)):
            write(os.path.join(folder, n), STAND_IN, 0o755)
    # The apps run the desktop's scripts by this path (NdSettings, Games)
    os.makedirs(os.path.join(home, ".config/hypr"), mode=0o700, exist_ok=True)
    scripts = os.path.join(home, ".config/hypr/scripts")
    shutil.rmtree(scripts, ignore_errors=True)      # a copy of the live ones (--copy .config/hypr)
    os.symlink(os.path.join(repo, "config/hypr/scripts"), scripts)


def environment(root, env):
    """The test program's environment, from env (the caller's). A variable that names the user's home or runtime folder
    is dropped (NOTES_DIR, SSH_AUTH_SOCK, PULSE_SERVER=unix:/run/user/…), and a token: one meant for the test goes in its command,
    `-- env NOTES_DIR=… CMD`."""
    real, run = env["HOME"], env.get("XDG_RUNTIME_DIR")
    ours = lambda v: any(d and d != "/" and (v == d or d.rstrip("/") + "/" in v) for d in (real, run))
    out = {k: v for k, v in env.items()
           if k not in DROP and not k.startswith(DROP_PREFIXES) and not k.endswith(DROP_SUFFIXES) and
           (k == "PWD" or not ours(v))}
    home, rundir = os.path.join(root, "home"), os.path.join(root, "run")
    out.update(HOME=home, XDG_RUNTIME_DIR=rundir, **{var: os.path.join(home, d) for var, d in XDG.items()})
    # An address that leads nowhere, not none: without one D-Bus finds or starts a bus by DISPLAY (#4751)
    out["DBUS_SESSION_BUS_ADDRESS"] = f"unix:path={rundir}/no-bus"
    out["ALSA_CONFIG_PATH"] = os.path.join(rundir, "alsa.conf")     # make() writes it: no MIDI or sound (#5294)
    if run and env.get("WAYLAND_DISPLAY"):
        out["WAYLAND_DISPLAY"] = os.path.join(run, env["WAYLAND_DISPLAY"])
    path = [p for p in env.get("PATH", "/usr/local/bin:/usr/bin").split(":") if p and not inside(p, real)]
    out["PATH"] = ":".join([os.path.join(home, ".local/bin"), *path])
    # The user's icons and apps: programs read these folders and never write there
    dirs = env.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"
    out["XDG_DATA_DIRS"] = f'{xdg(env, "XDG_DATA_HOME")}:{dirs}'
    out["PYTHONDONTWRITEBYTECODE"] = "1"    # no __pycache__ beside the code it runs
    return out


def make(copy=(), fill=None, env=None, repo=REPO, window=None, made=None):
    """A throwaway home: (its folder, the environment for the program in it). copy: the user's own paths, full or from
    their home; fill: a folder laid out as a home. window: the test window's name. made: called with its folder before
    anything is in it, to note what to remove. HomeRefused when it can't be made, with nothing left behind."""
    env = dict(os.environ if env is None else env)
    root = tempfile.mkdtemp(prefix=PREFIX)     # 0700
    try:
        if made:
            made(root)
        home, run = os.path.join(root, "home"), os.path.join(root, "run")
        # AppTestKeys writes its NAME.quiet here, and Quickshell's FileView makes no folders
        os.makedirs(os.path.join(run, "nightdrive/testwin"), mode=0o700)
        os.chmod(run, 0o700)
        write(os.path.join(run, "alsa.conf"), ALSA_CONF)
        os.mkdir(home, 0o700)
        for d in XDG.values():
            os.makedirs(os.path.join(home, d), mode=0o700)
        look = Copier(env)
        for rel in LOOK:
            look.copy(source(rel, env), os.path.join(home, rel))
        more = Copier(env)
        for given in copy:
            src = os.path.normpath(os.path.join(env["HOME"], os.path.expanduser(given)))
            rel = place(src, env)
            if rel in (None, "."):
                raise HomeRefused(f"--copy {given}: a file or folder in your home (made-up data: --fill DIR)")
            if never(src, env) or never(os.path.realpath(src), env):
                raise HomeRefused(f"--copy {given}: never copied: it would let the test reach the Hub, Claude or "
                                  "another machine as you (the commands in ~/.local/bin are there already)")
            if not os.path.exists(src):
                raise HomeRefused(f"--copy {given}: no such file or folder")
            more.copy(src, os.path.join(home, rel))
        if fill:
            if not os.path.isdir(fill):
                raise HomeRefused(f"--fill {fill}: no such folder")
            if inside(os.path.realpath(env["HOME"]), os.path.realpath(fill)):
                raise HomeRefused(f"--fill {fill}: your own home is in it (--copy PATH for a part of it)")
            Copier(env, made_up=True).copy(os.path.realpath(fill), home)
        write(os.path.join(home, ".config/fontconfig/fonts.conf"), fonts_conf(env))
        commands(home, env, repo)
        child = environment(root, env)
        if window:
            child["NIGHTDRIVE_TESTWIN"] = window
        return root, child
    except OSError as e:
        remove(root)
        raise HomeRefused(f"no throwaway home: {e}") from e
    except BaseException:       # testwin's SystemExit on a signal too: a copy of the user's data stays nowhere
        remove(root)
        raise


def remove(root):
    """The throwaway home gone (rmtree takes links away, never what they lead to). Only one that make() made: its path
    was read from a file."""
    if os.path.basename(root).startswith(PREFIX) and os.path.isdir(root) and not os.path.islink(root):
        shutil.rmtree(root, ignore_errors=True)
