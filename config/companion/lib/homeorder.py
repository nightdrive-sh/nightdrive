"""The order the home's tiles were put in (web/homeedit.js, #5945) and the sizes they were given (web/homesize.js, #5960):
the state's `home`, {phone: [ids], pad: [ids], sizes: {phone: {id: "4x2"}, pad: …}}, for each kind of device, as their
grids differ. Kept in Nightdrive's shared settings (settings/companion.json, `home-phone`, `home-phone-sizes` and the same
of `home-pad`; the sizes in a key of their own, so an order from before them, or for an older Companion, stays as it is), not only in the web view, so it is there after the app is installed anew and on the user's other
computers (docs/sync.md). The page puts a tile the list doesn't name (a new app) last. The demo's is its own, in memory.
"""
import importlib.util
import re
from pathlib import Path

KINDS = ("phone", "pad")
AREA = "companion"
ID = re.compile(r"[a-z][a-z0-9-]{0,31}")
SIZES = ("1x1", "2x1", "4x1", "4x2", "4x3", "4x6")      # web/homepack.js SIZES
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


def valid_sizes(sizes):
    """Whether it is {tile's id: one of SIZES}"""
    return (isinstance(sizes, dict) and len(sizes) <= MOST
            and all(isinstance(i, str) and ID.fullmatch(i) and s in SIZES for i, s in sizes.items()))


def check(kind, order, sizes):
    """sizes None: not said (a page from before them), those there are stay"""
    if kind not in KINDS:
        raise ValueError("No such kind of device")
    if not valid(order):
        raise ValueError("Not an order of the home's tiles")
    if sizes is not None and not valid_sizes(sizes):
        raise ValueError("Not sizes of the home's tiles")


def told(orders, sizes):
    """The state's `home`: `sizes` only once a tile has one"""
    sizes = {k: v for k, v in sizes.items() if v}
    return {**orders, "sizes": sizes} if sizes else dict(orders)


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
        return told({k: values[f"home-{k}"] for k in KINDS if valid(values.get(f"home-{k}"))},
                    {k: values[f"home-{k}-sizes"] for k in KINDS if valid_sizes(values.get(f"home-{k}-sizes"))})

    def set(self, kind, order, sizes=None):
        check(kind, order, sizes)
        if not self.settings:
            raise ValueError("This computer can't keep the order")
        try:
            self.settings.update(AREA, {f"home-{kind}": order,
                                        **({} if sizes is None else {f"home-{kind}-sizes": sizes or None})})
        except self.settings.SettingsError as e:
            raise ValueError(str(e)) from e


class Demo:
    def __init__(self):
        self.orders, self.sizes = {}, {}

    def state(self):
        return told(self.orders, self.sizes)

    def set(self, kind, order, sizes=None):
        check(kind, order, sizes)
        self.orders[kind] = order
        if sizes is not None:
            self.sizes[kind] = sizes
