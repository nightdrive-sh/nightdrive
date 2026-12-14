"""Claude's robot in Companion's Ask Claude (web/ask.css, #5141): while Claude works its two eyes move, and nothing of it
does with Reduce motion, whatever the selectors weigh. The page's own rules in headless Chromium.

    .github/ci/check.py --test config/companion/lib/askmotion_test.py
"""
import os
import re
import shutil
import subprocess
import tempfile
import unittest

WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "web")
CHROMIUM = next((shutil.which(b) for b in ("chromium-browser", "chromium", "google-chrome") if shutil.which(b)), None)


@unittest.skipUnless(CHROMIUM, "needs Chromium for a headless page")
class AskMotionTest(unittest.TestCase):
    def moving(self, *flags):
        with open(os.path.join(WEB, "ask.css")) as f:
            css = f.read()
        with open(os.path.join(WEB, "icons.js")) as f:
            bot = re.search(r'"bot": \'(.*?)\'', f.read()).group(1)
        page = (f'<style>{css}</style><div class="ask-step thinking"><svg>{bot}</svg></div><p id="out"></p><script>'
                'out.textContent = "moving:" + [...document.querySelectorAll("svg *")]'
                '.map(e => getComputedStyle(e).animationName === "none" ? 0 : 1).join("")</script>')
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            path = os.path.join(tmp, "page.html")
            with open(path, "w") as f:
                f.write(page)
            out = subprocess.run([CHROMIUM, "--headless=new", "--disable-gpu", "--no-first-run", *flags,
                                  f"--user-data-dir={tmp}/profile", "--dump-dom", f"file://{path}"],
                                 capture_output=True, text=True, timeout=60).stdout
        return re.search(r">moving:(\d+)<", out).group(1)

    def test_the_eyes_move(self):
        self.assertEqual(self.moving(), "000011")

    def test_still_with_reduce_motion(self):
        self.assertEqual(self.moving("--force-prefers-reduced-motion"), "000000")


if __name__ == "__main__":
    unittest.main()
