"""Settings › Region for the page (#4340): the state's `region`, {name, time}, so Companion writes a time as the
desktop's apps do (the kit's Regional.qml: 13:00 in Finland, 1:00 PM in the US), whatever the phone's or browser's own
locale. The page formats with it in web/region.js; `time` is regions.json's pattern (H HH h hh mm AP).

The region is read through hypr/scripts/region, as the kit's region.py does, so there is one reading of it: LC_TIME in
locale.conf, else the session's. Read again only when locale.conf changes (the state is built every 1.5 s).
"""
import importlib.machinery
import importlib.util
import os
from pathlib import Path

# config/companion/lib -> config/hypr/scripts/region
SCRIPT = Path(__file__).resolve().parents[2] / "hypr" / "scripts" / "region"
# Regional.qml's own fallback: no region read is the unambiguous 24 h clock
ISO = {"name": "ISO 8601", "time": "HH:mm"}


def _load(script):
    loader = importlib.machinery.SourceFileLoader("nightdrive_region", str(script))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


class Region:
    def __init__(self, script=SCRIPT):
        self.script = script
        self.mod = None
        self.seen = object()    # locale.conf's mtime at the last read (None: it had none)
        self.value = ISO

    def _conf_mtime(self):
        try:
            return os.stat(self.mod.CONF).st_mtime_ns
        except OSError:
            return None

    def state(self):
        try:
            if self.mod is None:
                self.mod = _load(self.script)
            mtime = self._conf_mtime()
            if mtime != self.seen:
                table = self.mod.regions()
                r = table[self.mod.current(table)]
                self.value = {"name": r["name"], "time": r["time"]}
                self.seen = mtime
        except Exception:   # no script (a copy of Companion without the repo), a broken file: 24 h, as Regional's
            self.value = ISO
        return self.value
