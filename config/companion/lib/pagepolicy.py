"""What the page may load and reach: the headers each of its files is served with, here and from the app's copy (webfiles.py)."""
import base64
import hashlib
import os

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "web")

# The page's own files and nothing else: a text that got into the page as markup can't load or send anywhere, and no
# other page can frame it to catch a tap. blob: images are the page's own (a new task's pictures before they are sent,
# taskpics.js, #4416): only its own script makes one.
# But the Maps view's (#6020): the map services, which its sandboxed frame asks (web/mapsnet.js; a frame made in the page
# is under the page's policy), the one script that frame runs, by its hash, and MapLibre's worker, a blob: of the page's own
MAP_SERVICES = "https://tiles.openfreemap.org https://photon.komoot.io https://nominatim.openstreetmap.org https://afir.digitraffic.fi https://valhalla1.openstreetmap.de"


def _script_hash(name):
    with open(os.path.join(WEB, name), "rb") as f:
        return base64.b64encode(hashlib.sha256(f.read()).digest()).decode()


HEADERS = {
    "Content-Security-Policy": f"default-src 'self'; script-src 'self' 'sha256-{_script_hash('mapsframe.js')}'; "
                               f"connect-src 'self' {MAP_SERVICES}; worker-src 'self' blob:; "
                               "style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
                               "object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
}
