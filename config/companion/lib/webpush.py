"""Web Push for Companion's notifications (#4361): RFC 8291's aes128gcm encryption and RFC 8292's VAPID, as Ferry's
own sender does it (github.com/nightdrive-sh/ferry, linux/ferry/push.py), for the iPhone app's subscriptions at its
relay (protocol.md › Push).

python3-cryptography does the curves and AES-GCM; the framing and the JWT are small enough to write here (Fedora has
no pywebpush). Without the module available() is False and the server answers GET /api/push with 404, as a
Nightdrive without push.

The VAPID key is this computer's, made once on the first GET /api/push and kept private (0600, never sent): the relay
binds each address to its public half, so only this computer can push to the addresses made for it.
"""
import base64
import hashlib
import hmac
import json
import os
import struct
import time
import urllib.error
import urllib.parse
import urllib.request

CONTACT = "mailto:hello@nightdrive.sh"   # VAPID's "sub": push services want a contact; the project's, never the user's
JWT_FOR = 12 * 3600                      # seconds a VAPID JWT holds (RFC 8292: at most 24 h)
RECORD = 4096                            # aes128gcm's record size: one record carries the whole message
# Where a subscription may point: the Companion app's relay (#4359) and nothing else, on https's own port. The
# endpoint is where this computer later POSTs, so any address would let whatever can subscribe have it post anywhere.
RELAYS = ("notify.nightdrive.sh",)


def available():
    try:
        import cryptography.hazmat.primitives.asymmetric.ec  # noqa: F401
        return True
    except ImportError:
        return False


def b64u(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def unb64u(s):
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def key_path():
    """Resolved at each use, so a test's HOME counts"""
    return os.path.expanduser("~/.local/state/nightdrive/companion-vapid.pem")


def vapid_key(create=False):
    """The computer's VAPID key (P-256), made when create and there is none; None without one or the module."""
    if not available():
        return None
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    path = key_path()
    if not os.path.exists(path):
        if not create:
            return None
        os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
        pem = ec.generate_private_key(ec.SECP256R1()).private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
        try:
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:     # another request made it meanwhile: that one is the key
            pass
        else:
            with os.fdopen(fd, "wb") as f:
                f.write(pem)
    with open(path, "rb") as f:
        return serialization.load_pem_private_key(f.read(), None)


def point(key):
    """A key's public half as an uncompressed P-256 point (65 bytes)"""
    from cryptography.hazmat.primitives import serialization
    return key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)


def hkdf(salt, ikm, info, n):
    """HKDF-SHA256 with one output block, which is all Web Push needs"""
    prk = hmac.new(salt, ikm, hashlib.sha256).digest()
    return hmac.new(prk, info + b"\x01", hashlib.sha256).digest()[:n]


def encrypt(payload, p256dh, auth):
    """payload (bytes) encrypted for one subscription: RFC 8291, aes128gcm with a single record"""
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    ua_pub, secret = unb64u(p256dh), unb64u(auth)
    ua = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), ua_pub)
    eph = ec.generate_private_key(ec.SECP256R1())     # a new key for every message: its public half goes along
    as_pub = point(eph)
    ikm = hkdf(secret, eph.exchange(ec.ECDH(), ua), b"WebPush: info\x00" + ua_pub + as_pub, 32)
    salt = os.urandom(16)
    cek = hkdf(salt, ikm, b"Content-Encoding: aes128gcm\x00", 16)
    nonce = hkdf(salt, ikm, b"Content-Encoding: nonce\x00", 12)
    body = AESGCM(cek).encrypt(nonce, payload + b"\x02", None)   # \x02: the last (only) record's delimiter
    return salt + struct.pack("!IB", RECORD, len(as_pub)) + as_pub + body


def vapid_auth(key, endpoint, now=None):
    """The Authorization header: a JWT signed with the VAPID key for the push service's origin (RFC 8292)"""
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
    u = urllib.parse.urlsplit(endpoint)
    head = b64u(json.dumps({"typ": "JWT", "alg": "ES256"}).encode())
    claims = b64u(json.dumps({"aud": f"{u.scheme}://{u.netloc}", "exp": int(now or time.time()) + JWT_FOR,
                              "sub": CONTACT}).encode())
    signing = f"{head}.{claims}".encode()
    r, s = decode_dss_signature(key.sign(signing, ec.ECDSA(hashes.SHA256())))
    jwt = signing.decode() + "." + b64u(r.to_bytes(32, "big") + s.to_bytes(32, "big"))
    return f"vapid t={jwt}, k={b64u(point(key))}"


def allowed(endpoint):
    """Whether endpoint is the relay's, on https's own port, with no user part"""
    try:
        u = urllib.parse.urlsplit(str(endpoint))
        port = u.port
    except ValueError:
        return False
    return (u.scheme == "https" and u.username is None and port in (None, 443)
            and (u.hostname or "").lower() in RELAYS)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """A push service answers a push itself: a redirect is no service's answer, and isn't followed"""

    def redirect_request(self, *args, **kwargs):
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


def post(req, timeout):
    """The request sent; the tests put their fake relay here (push_test.py)"""
    return _OPENER.open(req, timeout=timeout)


def send(sub, content, key, ttl, urgency="high", timeout=10):
    """content (bytes) encrypted for sub ({endpoint, p256dh, auth}) and posted to its relay → the HTTP status, or 0
    when it didn't get there. 404 and 410 say the address is gone."""
    if not allowed(sub.get("endpoint")):
        return 0
    data = encrypt(content, sub["p256dh"], sub["auth"])
    req = urllib.request.Request(sub["endpoint"], data, method="POST", headers={
        "Authorization": vapid_auth(key, sub["endpoint"]), "TTL": str(ttl), "Urgency": urgency,
        "Content-Encoding": "aes128gcm", "Content-Type": "application/octet-stream"})
    try:
        with post(req, timeout) as r:
            r.read(4096)
            return r.status
    except urllib.error.HTTPError as e:
        e.close()
        return e.code
    except (OSError, ValueError):
        return 0
