"""The Proton versions a Steam game can be run with on this computer, and what a game runs on now (#6044;
games_settings.py). Only those that are here: Valve's own that Steam has installed (steam_appinfo.py knows the name each
is chosen by) and the ones the user has put in compatibilitytools.d (GE-Proton). FEX isn't among them: an ARM Mac has
one version of it, the system's, for everything."""

import glob
import os

import games_library
import steam_appinfo

CUSTOM = ("/usr/share/steam/compatibilitytools.d", "/usr/local/share/steam/compatibilitytools.d")
MAPPING = ["InstallConfigStore", "Software", "Valve", "Steam", "CompatToolMapping"]


def _installed(root, appid):
    for lib in games_library.steam_libraries(root):
        flags = games_library.read_vdf(os.path.join(lib, f"appmanifest_{appid}.acf")).get("AppState", {}).get("StateFlags", "")
        if flags.isdecimal() and int(flags) & games_library.FULLY_INSTALLED:
            return True
    return False


def known(apps):
    """Valve's, installed or not: {name: {"appid", "name", "aliases"}}."""
    return apps.get(steam_appinfo.TOOLS_APP, {}).get("tools", {})


def custom(root):
    """The user's own: {name: the name shown}."""
    out = {}
    for base in (os.path.join(root, "compatibilitytools.d"), *CUSTOM):
        for path in sorted(glob.glob(os.path.join(base, "*", "compatibilitytool.vdf"))):
            tools = games_library.read_vdf(path).get("compatibilitytools", {})
            tools = tools.get("compat_tools", {}) if isinstance(tools, dict) else {}
            for key, t in tools.items() if isinstance(tools, dict) else ():
                if isinstance(t, dict) and t.get("from_oslist", "windows") == "windows":
                    out.setdefault(key, t.get("display_name") or key)
    return out


def choices(root, apps):
    """[{"id", "label"}] of the versions installed, Valve's first in Steam's own order."""
    out = [{"id": key, "label": t["name"]} for key, t in known(apps).items() if _installed(root, t["appid"])]
    return out + [{"id": key, "label": label} for key, label in custom(root).items()]


def resolve(name, apps):
    """The name a tool is listed by: Steam also takes, and may have written, its other names (proton-experimental)."""
    for key, t in known(apps).items():
        if name.lower() == key.lower() or name.lower() in (a.lower() for a in t["aliases"]):
            return key
    return name


def label(name, root, apps):
    key = resolve(name, apps)
    return known(apps).get(key, {}).get("name") or custom(root).get(name) or name


def made_for_linux(appid, apps):
    return "linux" in apps.get(appid, {}).get("os", "").split(",")


def windows(appid, tool, apps, folder):
    """Whether the game runs as a Windows one, under Proton, when tool is forced on it ("": Steam's choice). Steam keeps
    in the user's compat.vdf which of the two it installed, as it runs some Linux games' Windows version by itself."""
    if tool:
        return not tool.lower().startswith(("steamlinuxruntime", "legacysteamruntime", "native"))
    if not made_for_linux(appid, apps):
        return True
    over = games_library.read_vdf(os.path.join(folder, "config", "compat.vdf")).get("platform_overrides", {}).get(appid, {})
    return isinstance(over, dict) and over.get("src") == "windows"
