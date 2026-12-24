"""The order the home's tiles were put in (web/homeedit.js, #5945): the state's `home`, {phone: [ids], pad: [ids]}, one
for each kind of device, as their grids differ. Kept in Nightdrive's shared settings (settings/companion.json, `home-phone`
and `home-pad`), not only in the web view, so it is there after the app is installed anew and on the user's other
computers (docs/sync.md). The page puts a tile the list doesn't name (a new app) last. The demo's is its own, in memory.
"""
import importlib.util
import re
from pathlib import Path

KINDS = ("phone", "pad")
AREA = "companion"
ID = re.compile(r"[a-z][a-z0-9-]{0,31}")
MOST = 64       # tiles a list may name: many times what the home has
# config/companion/lib -> config/hypr/scripts/ndsettings.py
SCRIPT = Path(__file__).resolve().parents[2] / "hypr" / "scripts" / "ndsettings.py"


def _settings():
    spec = importlib.util.spec_from_file_location("nightdrive_ndsettings", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def valid(order):
    """Whether it is a list of tiles' ids, each once"""
    return (isinstance(order, list) and len(order) <= MOST and all(isinstance(i, str) and ID.fullmatch(i) for i in order)
            and len(set(order)) == len(order))


def check(kind, order):
    if kind not in KINDS:
        raise ValueError("No such kind of device")
    if not valid(order):
        raise ValueError("Not an order of the home's tiles")


class Order:
    def __init__(self):
        try:
            self.settings = _settings()
        except (OSError, ImportError):      # a copy of Companion without the repo beside it: the tiles as they come
            self.settings = None

    def state(self):
        try:
            values = self.settings.read(AREA) if self.settings else {}
        except (OSError, ValueError, self.settings.SettingsError):
            values = {}
        # a hand-edited or newer file's value that isn't an order is as none
        return {k: values[f"home-{k}"] for k in KINDS if valid(values.get(f"home-{k}"))}

    def set(self, kind, order):
        check(kind, order)
        if not self.settings:
            raise ValueError("This computer can't keep the order")
        try:
            self.settings.update(AREA, {f"home-{kind}": order})
        except self.settings.SettingsError as e:
            raise ValueError(str(e)) from e


class Demo:
    def __init__(self):
        self.orders = {}

    def state(self):
        return dict(self.orders)

    def set(self, kind, order):
        check(kind, order)
        self.orders[kind] = order
