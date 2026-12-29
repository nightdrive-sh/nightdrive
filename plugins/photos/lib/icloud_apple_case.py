"""For the tests of apple.py: it runs as it does, in a process of its own, with the made-up icloudpd below or the real one over a made-up
Apple (icloud_real_test.py)"""
import json
import os
import runpy
import sys
import time
import types
from pathlib import Path

APPLE = Path(__file__).resolve().parent / "icloud/apple.py"


def command(how, *more):
    """remote.command()'s: this file, how (stub) and the scenario's file"""
    return [sys.executable, "-I", os.path.realpath(__file__), how, *map(str, more)]


class Scenario:
    """A file with how Apple is, and what was asked of it: the process reads the one and writes the other"""

    def __init__(self, path):
        self.path = Path(path)

    def set(self, **how):
        self.path.write_text(json.dumps(how))

    def asked(self):
        try:
            return Path(f"{self.path}.log").read_text().splitlines()
        except FileNotFoundError:
            return []

    def clear(self):
        Path(f"{self.path}.log").unlink(missing_ok=True)


def stub(scenario):
    """An icloudpd whose Apple is the scenario: {password, code, validate: an error's code, phones, keys, trusted, writes: the session's file,
    no_sms, slow: s before a password is looked at, init, zones, shared, page, file: errors' codes, status: a file's, photos: [{id, name, added: ms, data}] of the user's own library}"""
    how = json.loads(Path(scenario).read_text())

    def log(what):
        with open(f"{scenario}.log", "a") as f:
            f.write(what + "\n")

    def module(name, **what):
        sys.modules[name] = m = types.ModuleType(name)
        vars(m).update(what)
        return m

    class RequestException(OSError):
        pass
    module("requests", RequestException=RequestException)

    class PyiCloudException(Exception):
        pass

    class API(PyiCloudException):
        def __init__(self, reason, code=None):
            super().__init__(f"{reason} ({code})")
            self.reason, self.code = reason, code
    names = {n: type(n, (PyiCloudException,), {}) for n in (
        "PyiCloudServiceUnavailableException", "PyiCloudConnectionErrorException", "PyiCloudFailedLoginException", "PyiCloud2SARequiredException")}
    wrong = module("pyicloud_ipd.exceptions", PyiCloudException=PyiCloudException, PyiCloudAPIResponseException=API,
                   PyiCloudServiceNotActivatedException=type("NotActivated", (API,), {}), **names)

    class Answer:
        def __init__(self, got):
            self.got = got

        def json(self):
            return self.got

        def raise_for_status(self):
            pass

    class File(Answer):
        status_code = how.get("status", 200)

        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def iter_content(self, _):
            yield self.got

    class Session:
        def get(self, url, **_):
            if "/file/" in url:
                log("file")
                if how.get("file"):
                    raise API("me@example.com is not to be told", how["file"])
                return File(next(p for p in how["photos"] if url.endswith("/" + p["id"]))["data"].encode())
            log("get " + url.rsplit("/", 2)[-2] + "/" + url.rsplit("/", 1)[-1])
            return Answer({})

        def post(self, url, data, **_):
            log("post " + url.split("?")[0])
            if how.get("page"):
                raise API("me@example.com is not to be told", how["page"])
            asked = json.loads(data)
            if "rank" in asked:
                mine = how.get("photos", []) if asked["zone"] == "PrimarySync" else []
                got = sorted(mine, key=lambda p: -p["added"])[asked["rank"]:asked["rank"] + 100]
                return Answer({"records": [r for p in got for r in records(p)]})
            return Answer({"records": [{"fields": {"state": {"value": "FINISHED"}}}]})

    def records(p):
        def fields(**what):
            return {k: {"value": v} for k, v in what.items()}
        file = {"size": len(p["data"]), "fileChecksum": "", "downloadURL": f"https://photos.invalid/file/{p['id']}"}
        return ({"recordName": f"M{p['id']}", "recordType": "CPLMaster", "fields": {**fields(resOriginalRes=file, resOriginalFileType="public.jpeg"),
                                                                                  "filenameEnc": {"type": "STRING", "value": p["name"]}}},
                {"recordName": p["id"], "recordType": "CPLAsset", "fields": fields(masterRef={"recordName": f"M{p['id']}"}, addedDate=p["added"],
                                                                                   assetDate=p["added"], timeZoneOffset=0)})

    class Service:
        AUTH_ENDPOINT = "https://apple.invalid/auth"

        def __init__(self, domain, account, password, cookie_directory):
            self.folder, self.account, self.password, self.session, self.trusted = Path(cookie_directory), account, password, Session(), False
            self.saved = self.folder / "me.session"
            if self.saved.exists():
                try:
                    self._validate_token()
                    self.trusted = how.get("trusted", True)
                    return
                except API:
                    pass
            if not (given := self.password()):
                raise wrong.PyiCloudFailedLoginException(f"Cannot log in as {account}")
            self._authenticate_srp(given)
            self.saved.write_text('{"made": "up"}')

        def _validate_token(self):
            log("validate")
            if "writes" in how:         # as icloudpd does at each request, whatever comes of it
                self.saved.write_text(how["writes"])
            if how.get("validate"):
                raise API("me@example.com", how["validate"])

        def _get_auth_headers(self):
            return {f"X-Apple-{x}": x for x in ("OAuth-State", "Widget-Key", "OAuth-Response-Type", "OAuth-Redirect-URI", "OAuth-Response-Mode")}

        def _authenticate_srp(self, password):
            log("signin")
            time.sleep(how.get("slow", 0))
            if how.get("init"):
                raise wrong.PyiCloudFailedLoginException("Failed to initiate srp authentication.", API(f"no {self.account}", how["init"]))
            if password != how["password"]:
                raise wrong.PyiCloudFailedLoginException("Invalid email/password combination.", API(f"no {self.account}", how.get("refused", "401")))

        requires_2sa = property(lambda self: not self.trusted)
        requires_2fa = property(lambda self: not self.trusted and not how.get("old"))

        def get_trusted_phone_numbers(self):
            return [types.SimpleNamespace(id=n, obfuscated_number=f"** {n}") for n in how.get("phones", [])]

        def get_security_key_challenge(self):
            return how.get("keys")

        def trigger_push_notification(self):
            log("push")
            return True

        def send_2fa_code_sms(self, id_):
            log(f"sms {id_}")
            return not how.get("no_sms")

        def validate_2fa_code(self, code):
            log(f"code {code}")
            self.trusted = code == how["code"]
            return self.trusted

        def validate_2fa_code_sms(self, id_, code):
            log(f"code {code} by {id_}")
            self.trusted = code == how["code"]
            return self.trusted

        def zones(self, kind):
            if how.get("zones"):
                raise API("me@example.com is not to be told", how["zones"])
            if kind == "shared" and how.get("shared"):
                raise API("me@example.com is not to be told", how["shared"])
            return [{"zoneName": z} for z in (("PrimarySync", "CMM-an-album", "SharedSync-1") if kind == "private" else ())]

        @property
        def photos(self):
            return types.SimpleNamespace(params={}, get_service_endpoint=lambda kind: f"https://photos.invalid/{kind}", _fetch_zone_ids=self.zones)

    class Album:
        def __init__(self, params, session, endpoint, name, list_type, obj_type, page_size, zone_id):
            self.zone = zone_id["zoneName"]

        def _list_query_gen(self, rank, list_type):
            return {"desiredKeys": [], "rank": rank, "zone": self.zone}
    module("pyicloud_ipd")
    module("pyicloud_ipd.base", PyiCloudService=Service)
    module("pyicloud_ipd.services")
    module("pyicloud_ipd.services.photos", PhotoAlbum=Album)
    sys.modules["pyicloud_ipd"].exceptions = wrong


if __name__ == "__main__":
    _, how_, scenario_, *rest = sys.argv
    assert how_ == "stub"
    stub(scenario_)
    sys.argv = [str(APPLE), *rest]
    runpy.run_path(str(APPLE), run_name="__main__")
