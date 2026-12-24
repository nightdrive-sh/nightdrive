"""Claude's podcast suggestions for the page's For you (#5742, protocol.md › Podcasts): `podcasts suggest` run in the
background, as Claude can take half a minute and the app gives a request 15 s. Under /api/ask, not /api/podcasts: the iOS
app answers the latter itself, and sends the former to the computer, or with it off to the Hub's Ask Claude, which has
Claude too (config/hub/ask/server.py; both servers answer through ask.Ask).

    POST /api/ask/podcasts {say, country?}   asks; one under way is dropped for it
    GET  /api/ask/podcasts                   {say, state: "" | asking | done | failed, found, error}: the latest
"""
import json
import re
import subprocess
import threading
from pathlib import Path

CLI = Path(__file__).resolve().parents[3] / "plugins/podcasts/lib/cli.py"
TIMEOUT = 240           # s: Claude's answer (suggest.py gives it 120), then the directory and the feeds
SAY = 500               # characters


class Suggest:
    def __init__(self, env=None):
        self.env = env          # () → the command's environment, None: this process's
        self.before = lambda: None      # run first: the Hub's sync of its copy
        self.lock = threading.Lock()
        self.proc = None
        self.turn = 0
        self.last = {"say": "", "state": "", "found": [], "error": ""}

    def get(self):
        with self.lock:
            return dict(self.last)

    def ask(self, body, allow=lambda: None):
        """(code, body). allow: raises when no more may be asked (the Hub's requests a day); a word sent twice (a tap,
        then ⏎) is one request."""
        say = body.get("say")
        say = " ".join(say.split()) if isinstance(say, str) else ""
        if not say or len(say) > SAY:
            return 400, {"error": "Say what you are into, in a sentence or two"}
        if not CLI.is_file():
            return 404, {"error": "This computer has no Podcasts"}
        country = body.get("country")
        args = ["--country", country] if isinstance(country, str) and re.fullmatch(r"[A-Za-z]{2}", country) else []
        with self.lock:
            if self.last["state"] == "asking" and self.last["say"] == say:
                return 200, {"ok": True}
            allow()
            self._stop()
            self.turn += 1
            self.last = {"say": say, "state": "asking", "found": [], "error": ""}
            threading.Thread(target=self._run, args=(self.turn, ["--json", *args, "--", say]), name="podcasts-suggest", daemon=True).start()
        return 200, {"ok": True}

    def _stop(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()

    def _run(self, turn, args):
        got, error = [], ""
        try:
            self.before()
            with self.lock:
                if turn != self.turn:
                    return
                self.proc = proc = subprocess.Popen(["python3", str(CLI), "suggest", *args], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                                    stderr=subprocess.PIPE, text=True, env=self.env() if self.env else None)
            try:
                out, err = proc.communicate(timeout=TIMEOUT)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.communicate()
                out, err = "", "It took too long"
            try:
                got = json.loads(out)
            except ValueError:
                error = (err.strip().splitlines() or ["Claude's answer didn't come"])[-1]
            if isinstance(got, dict):
                got, error = [], str(got.get("error") or "It didn't work")
        except OSError as e:
            error = "Podcasts didn't start: %s" % e
        with self.lock:
            if turn == self.turn:
                self.last.update(state="failed" if error else "done", found=got, error=error)
