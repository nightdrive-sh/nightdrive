"""A made-up Apple under the real icloudpd, for icloud_real_test.py: every request the library makes is answered here, and none goes out.
Run as remote.command()'s: icloud_real_apple.py SCENARIO signin|serve FOLDER. The scenario (icloud_apple_case.Scenario): {password, code,
expired, trouble: a status, first: whether signin/init is refused once, photos: [[name, {part: text}]]}"""
import base64
import hashlib
import json
import runpy
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import requests
import srp._pysrp as srp

SCENARIO, *REST = sys.argv[1:]
HOW = json.loads(Path(SCENARIO).read_text())
APPLE = Path(__file__).resolve().parent / "icloud/apple.py"
SALT, ROUNDS = b"0123456789abcdef", 1000
PHONES = """<script type="application/json" class="boot_args">{"direct": {"twoSV": {"phoneNumberVerification": {"trustedPhoneNumbers":
[{"id": 7, "obfuscatedNumber": "•• 12"}]}}}}</script>"""
KEYS = {"original": "resOriginal", "live": "resOriginalVidCompl", "edited": "resJPEGFull", "edited_live": "resVidCompl", "small": "resVidMed"}
state = {"verifier": None, "refused": False}


def log(what):
    with open(f"{SCENARIO}.log", "a") as f:
        f.write(what + "\n")


def summed(data):
    return base64.b64encode(b"\x01" + hashlib.sha1(b"com.apple.XattrObjectSalt\0com.apple.DataObjectSalt\0" + data).digest()).decode()


def verifier(body):
    """Apple's side of the password check, which has its own way to make the key (s2k)"""
    srp.rfc5054_enable()
    srp.no_username_in_x()
    key = hashlib.pbkdf2_hmac("sha256", hashlib.sha256(HOW["password"].encode()).digest(), SALT, ROUNDS, 32)
    n, g = srp.get_ng(srp.NG_2048, None, None)
    v = srp.long_to_bytes(pow(g, srp.gen_x(hashlib.sha256, SALT, b"", key), n))
    return srp.Verifier(body["accountName"].encode(), SALT, v, base64.b64decode(body["a"]), hash_alg=srp.SHA256, ng_type=srp.NG_2048)


def account(trusted):
    return {"dsInfo": {"dsid": "1", "hsaVersion": 2, "hasICloudQualifyingDevice": True}, "hsaTrustedBrowser": trusted, "hsaChallengeRequired": not trusted,
            "webservices": {"ckdatabasews": {"url": "https://ck.invalid"}}}


def records(query):
    if query["query"]["recordType"] == "CheckIndexingState":
        return [{"recordType": "CheckIndexingState", "fields": {"state": {"value": "FINISHED"}}}]
    rank = next(f["fieldValue"]["value"] for f in query["query"]["filterBy"] if f["fieldName"] == "startRank")
    log(f"list {query['query']['recordType']} {rank} {query['resultsLimit']}")
    out = []
    for n, (name, parts) in list(enumerate(HOW["photos"]))[rank:rank + 100]:
        master, asset = {"filenameEnc": {"type": "ENCRYPTED_BYTES", "value": base64.b64encode(name.encode()).decode()}}, {}
        for part, text in parts.items():
            to = asset if part in ("edited", "edited_live", "small") else master
            if f"{KEYS[part]}Res" in query["desiredKeys"]:      # as Apple does: only what was asked for
                to[f"{KEYS[part]}Res"] = {"value": {"size": len(text), "fileChecksum": summed(text.encode()), "downloadURL": f"https://content.invalid/{n}/{part}"}}
                to[f"{KEYS[part]}FileType"] = {"value": "com.apple.quicktime-movie" if part in ("live", "edited_live", "small") else "public.heic"}
        asset.update(masterRef={"value": {"recordName": f"M{n}"}}, addedDate={"value": 1_800_000_000_000 - n}, assetDate={"value": 1_800_000_000_000 - n})
        out += [{"recordType": "CPLAsset", "recordName": f"A{n}", "fields": asset}, {"recordType": "CPLMaster", "recordName": f"M{n}", "fields": master}]
    return out


def answer(method, url, body):
    """(status, headers, what is answered: JSON, text or bytes)"""
    u = urlsplit(url)
    host, path = u.hostname, u.path
    if host == "content.invalid":
        _, n, part = path.split("/")
        return 200, {}, HOW["photos"][int(n)][1][part].encode()
    if host == "ck.invalid":
        if path.endswith("/zones/list"):
            return 200, {}, {"zones": [{"zoneID": {"zoneName": "PrimarySync"}}] if "/private/" in path else []}
        assert parse_qs(u.query).get("remapEnums"), url
        return 200, {}, {"records": records(json.loads(body))}
    log(f"{method} {path}")
    if path == "/setup/ws/1/validate":
        if HOW.get("trouble"):
            return HOW["trouble"], {}, "the server is unwell"
        return (421, {}, {"success": False, "error": "Missing X-APPLE-WEBAUTH-TOKEN cookie"}) if HOW.get("expired") else (200, {}, account(True))
    if path == "/setup/ws/1/accountLogin":
        return 200, {}, account(bool(json.loads(body).get("trustToken")))
    if path.endswith("/authorize/signin"):
        return 200, {"scnt": "s", "X-Apple-ID-Session-Id": "i"}, "<html>"
    if path.endswith("/signin/init"):
        if HOW.get("first") and not state["refused"]:
            state["refused"] = True
            return 400, {}, {"serviceErrors": [{"code": "-900007"}]}
        state["verifier"] = verifier(json.loads(body))
        _, b = state["verifier"].get_challenge()
        return 200, {}, {"salt": base64.b64encode(SALT).decode(), "b": base64.b64encode(b).decode(), "c": "c", "iteration": ROUNDS, "protocol": "s2k"}
    if path.endswith("/signin/complete"):
        if not state["verifier"].verify_session(base64.b64decode(json.loads(body)["m1"])):
            return 401, {}, {"serviceErrors": [{"code": "-20101"}]}
        return 409, {"X-Apple-Session-Token": "t"}, {}
    if path.endswith("/verify/trusteddevice/securitycode"):
        if method == "PUT" or json.loads(body)["securityCode"]["code"] == HOW["code"]:
            return 204, {}, {}
        return 400, {}, {"hasError": True, "service_errors": [{"code": "-21669", "message": "Incorrect verification code"}]}
    if path.endswith("/2sv/trust"):
        return 204, {"X-Apple-TwoSV-Trust-Token": "trusted"}, {}
    if path == "/appleauth/auth":
        return 200, {}, PHONES
    raise AssertionError(f"nothing answers {method} {url}")


def send(self, request, **_):
    status, headers, got = answer(request.method, request.url, request.body)
    r = requests.Response()
    r.status_code, r.reason, r.request, r.url = status, "made up", request, request.url
    r.headers.update({"Content-Type": "application/json" if isinstance(got, (dict, list)) else "text/html", **headers})
    r._content = got if isinstance(got, bytes) else (got if isinstance(got, str) else json.dumps(got)).encode()
    r._content_consumed = True
    return r


requests.adapters.HTTPAdapter.send = send
sys.argv = [str(APPLE), *REST]
runpy.run_path(str(APPLE), run_name="__main__")
