"""The links link.sh makes from ~ into the checkout: gone, dead, replaced by something else, or never made because a new
file came in without link.sh (a `git pull` by hand).

link.sh writes the ones it made or found right to ~/.local/state/nightdrive/links, "source<TAB>link" a line, so this
needs no second list of them. What a pull brought since then is found from the folders whose every file is linked.
"""
import glob
import os

from found import HOME, Finding, live, short, some

MADE = os.path.join(HOME, ".local/state/nightdrive/links")
EXTERNAL = os.path.join(HOME, ".local/share/nightdrive/plugins")
UNITS = os.path.join(HOME, ".config/systemd/user")
COMMANDS = os.path.join(HOME, ".local/bin")
# Where dead links are looked for besides the folders of MADE's links
FOLDERS = [os.path.join(HOME, d) for d in (".config", ".config/systemd/user", ".config/systemd/user/*.wants",
                                           ".local/bin", ".local/share/applications", ".bashrc.d")]


def made():
    """[(source, link)] of link.sh's last run; None when it hasn't written them yet (an older one ran last)."""
    try:
        with open(MADE, encoding="utf-8", errors="surrogateescape") as f:
            pairs = [line.rstrip("\n").split("\t") for line in f]
    except OSError:
        return None
    return [(p[0], p[1]) for p in pairs if len(p) == 2]


def expected(repo):
    """[(source, link)] of the folders link.sh links whole: the commands and the units, the plugins' too."""
    pairs = [(f, os.path.join(COMMANDS, os.path.basename(f))) for f in glob.glob(os.path.join(repo, "bin/*"))
             if os.path.isfile(f)]
    pairs += [(f, os.path.join(UNITS, os.path.basename(f)))
              for f in glob.glob(os.path.join(repo, "config/systemd/user/*")) if os.path.isfile(f)]
    for conf in glob.glob(os.path.join(repo, "plugins/*/plugin.conf")):
        folder = os.path.dirname(conf)
        pairs += [(f, os.path.join(COMMANDS, os.path.basename(f))) for f in glob.glob(os.path.join(folder, "bin/*"))
                  if os.path.isfile(f) and not f.endswith("_test.py")]
        pairs += [(f, os.path.join(UNITS, os.path.basename(f))) for f in glob.glob(os.path.join(folder, "systemd/*"))
                  if os.path.isfile(f)]
    return pairs


def dead(repo, folders):
    """Links whose file is gone: into the checkout or an external plugin's folder, or a Nightdrive unit's .wants link."""
    found = []
    for folder in sorted({d for pattern in folders for d in glob.glob(pattern)}):
        try:
            names = os.listdir(folder)
        except OSError:
            continue
        for name in sorted(names):
            path = os.path.join(folder, name)
            if not os.path.islink(path) or os.path.exists(path):
                continue
            to = os.readlink(path)
            if to.startswith((repo + "/", EXTERNAL + "/")) or (folder.endswith(".wants") and name.startswith("nightdrive-")):
                found.append(path)
    return found


def check():
    repo = live()
    last = made()
    # The source gone from the checkout since: its link is a dead one, found below
    pairs = {link: source for source, link in (last or []) if os.path.exists(source)}
    for source, link in expected(repo):
        pairs.setdefault(link, source)
    missing, replaced = [], []
    for link, source in sorted(pairs.items()):
        if not os.path.lexists(link):
            missing.append(link)
        elif os.path.exists(link) and os.path.realpath(link) != os.path.realpath(source):
            replaced.append(link)
        elif not os.path.islink(link):
            replaced.append(link)
    gone = dead(repo, FOLDERS + [glob.escape(os.path.dirname(link)) for link in pairs])
    # A dead link that should lead to a file which is there (a checkout that was moved)
    gone += [link for link in pairs if os.path.islink(link) and not os.path.exists(link) and link not in gone]

    relink = os.path.join(repo, "link.sh")
    fix = {"command": short(relink), "fix": [relink]}
    found = []
    if missing:
        found.append(Finding("error", f"{count(missing)} missing", some(map(short, missing)),
                             "Make the links again:", **fix))
    if gone:
        found.append(Finding("error", f"{count(gone)} to a file that is gone", some(map(short, sorted(gone))),
                             "Make the links again, which removes the dead ones:", **fix))
    if replaced:
        found.append(Finding("warning", f"{count(replaced)} replaced by something else", some(map(short, replaced)),
                             "Nightdrive's own version isn't in use there. If that isn't on purpose, make the links again "
                             "(what is there now is kept beside it as .bak-…):", **fix,
                             fix_note="what replaced them is kept as .bak-…"))
    return found, f"{len(pairs)} links into {short(repo)}"


def count(links):
    return f"{len(links)} link{'s' * (len(links) != 1)}"
