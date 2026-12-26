"""A Hub in memory for `nightdrive sandbox crash` (config/hub/lib/testhub.py, the client tests' own), in a process of
its own. Its address and the files it holds go to a file, where the probe looks for the note it waits for.
  hubserver.py [HOST]   the address it listens on: the soak's is at the far end of a cable (soak/root)"""
import json
import os
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
sys.stderr = open(os.devnull, "w")     # a client killed in the middle of a request is the test itself
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "hub/lib"))
import testhub  # noqa: E402

OUT = Path("/tmp/crash-hub-files")

hub = next(c for c in vars(testhub).values() if isinstance(c, type) and hasattr(c, "snapshot"))(host=(sys.argv[1:] or ["127.0.0.1"])[0])
while True:
    files = {path: f["body"].decode(errors="replace") for (_, path), f in hub.snapshot()[2].items() if not f["deleted"]}
    tmp = OUT.with_suffix(".tmp")
    tmp.write_text(json.dumps({"url": hub.url, "files": files}))
    os.replace(tmp, OUT)
    time.sleep(0.3)
