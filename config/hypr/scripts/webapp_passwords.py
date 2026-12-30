"""1Password in the web apps (#6378; used by webapp-browser): its extension, when the user's own browser has it.

Each web app has a browser profile of its own, so the extension in the user's own fills nothing there. The browser installs
it itself: a file in the profile's "External Extensions" folder names it and where it comes from, the Chrome Web Store,
which also keeps it up to date. Not --load-extension on the user's own copy: its folder is named by its version and
deleted at each update. Not a browser policy: that takes sudo and holds for every profile on the machine.

The browser reads the file only as it starts and never writes it, so one that is open gets the extension at its next
start. Take the file away and the browser removes the extension; an extension the user removes in a web app stays away.

It is signed in by the 1Password app, through a native messaging host whose file the app puts in the user's own browser's
folder. Brave looks for it there for every profile, Chromium in the profile: it gets a link to it. Without the app each
web app would need a sign-in of its own, so then there is no extension either.

Only Chromium and Brave read the folder for a single user: Chrome and Edge are built without it. The extension's welcome
page is closed by the web apps' own (hypr/webapp-links). Nothing of the user's extension is read, only that it is there.
"""
import glob, json, os, re, tempfile

# The stable one and the beta, as in the Chrome Web Store (and in hypr/webapp-links' WELCOME). The first found is given
EXTENSIONS = ("aeblfdkhhhdcdjpifhhbdiojplfjncoa", "khgocmkkpikpnmmkgmdnfckapcdkgfaf")
SOURCE = {"external_update_url": "https://clients2.google.com/service/update2/crx"}
HOST = "NativeMessagingHosts/com.1password.1password.json"
READS_FOLDER = re.compile(r"^(chromium|brave)")


def own_extension(own):
    """The extension's id in any profile of the user's own browser, None when it has none."""
    return next((i for i in EXTENSIONS if glob.glob(f"{glob.escape(own)}/*/Extensions/{i}/*/manifest.json")), None)


def app_there(own):
    """Whether the 1Password app answers the browser: its host's file, and the program it names."""
    try:
        with open(f"{own}/{HOST}", encoding="utf-8") as f:
            return os.access(json.load(f)["path"], os.X_OK)
    except (OSError, ValueError, KeyError, TypeError):
        return False


def ours(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f) == SOURCE
    except (OSError, ValueError):
        return False


def follow(prog, own, prof):
    """The web app's profile as the user's own browser (its folder) is: with the extension or without."""
    if not READS_FOLDER.match(os.path.basename(prog)):
        return
    ext = own_extension(own)
    if ext and app_there(own):
        give(ext, own, prof)
    # The app missing alone takes nothing away: it is replaced as it updates. Nor does a browser never opened
    if ext or os.path.exists(own + "/Local State"):
        take(ext, own, prof)


def give(ext, own, prof):
    path = f"{prof}/External Extensions/{ext}.json"
    if not os.path.lexists(path):
        os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
        # Whole or not at all: a browser that starts meanwhile would take half a file for no extension
        fd, tmp = tempfile.mkstemp(prefix=".nightdrive-", dir=os.path.dirname(path))
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(SOURCE, f)
        os.replace(tmp, path)
    link = f"{prof}/{HOST}"
    if not os.path.lexists(link):
        os.makedirs(os.path.dirname(link), exist_ok=True)
        os.symlink(f"{own}/{HOST}", link)


def take(keep, own, prof):
    """Ours but `keep` away: the extension is gone from the user's own browser, or it is another one now."""
    for ext in EXTENSIONS:
        path = f"{prof}/External Extensions/{ext}.json"
        if ext != keep and ours(path):
            os.unlink(path)
    link = f"{prof}/{HOST}"
    if not keep and os.path.islink(link) and os.readlink(link) == f"{own}/{HOST}":
        os.unlink(link)


def follow_all(webapps):
    """Each (program, the browser's own folder, profile). One that can't be written doesn't keep the others from it."""
    for prog, own, prof in webapps:
        try:
            follow(prog, own, prof)
        except OSError as e:
            print(f"1Password's extension isn't set up in {prof}: {e.strerror}")
