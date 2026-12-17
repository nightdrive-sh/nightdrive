"""journal.py: app.crashed and unit.recovered from the journal's entries (#3773). The entries are made here; podman and
the unit-failed state are stubbed, so nothing of the desktop's is read."""
import os, sys, types, unittest

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import journal  # noqa: E402

UID = "1000"


def core(comm="firefox", uid=UID, **more):
    return {"MESSAGE_ID": journal.COREDUMP, "COREDUMP_COMM": comm, "COREDUMP_UID": uid,
            "COREDUMP_EXE": "/usr/lib64/firefox/firefox", "COREDUMP_SIGNAL_NAME": "SIGSEGV", "MESSAGE": "", **more}


class JournalTest(unittest.TestCase):
    def setUp(self):
        self.sent, self.now, self.where, self.streaks = [], [1000.0], None, {}
        cr = types.SimpleNamespace(field=journal.crash_report.field, harmless=journal.crash_report.harmless,
                                   container=lambda e: self.where)
        self.j = journal.Journal(lambda t, d: self.sent.append((t, d)), uid=UID, cr=cr, clock=lambda: self.now[0],
                                 recover=self.recover)

    def recover(self, unit, ts, clean=False):
        # Stands for unit_failed.recover: a "Started" ends only a oneshot's streak, a clean stop anyone's
        if not clean and unit.startswith("simple-"):
            return 0
        return self.streaks.pop(unit, 0)

    def test_crash_sent_once_a_minute_per_program(self):
        self.j.handle(core())
        self.j.handle(core())
        self.j.handle(core("kitty"))
        self.now[0] += journal.QUIET_S
        self.j.handle(core())
        self.assertEqual([d["name"] for _, d in self.sent], ["firefox", "kitty", "firefox"])
        self.assertEqual(self.sent[0], ("app.crashed", {"name": "firefox", "exe": "/usr/lib64/firefox/firefox",
                                                        "signal": "SIGSEGV", "container": ""}))

    def test_left_out(self):
        self.j.handle(core(uid="0"))                                     # someone else's
        self.j.handle(core("qs", MESSAGE="#0  0x1 IpcServerConnection11onReadyRead (libqs)"))   # HARMLESS
        self.where = {"name": "nd-sandbox", "sandbox": True}             # the sandbox's test runs
        self.j.handle(core())
        self.assertEqual(self.sent, [])
        self.where = {"name": "toolbox", "sandbox": False}
        self.j.handle(core())
        self.assertEqual(self.sent[0][1]["container"], "toolbox")

    def test_recovered_only_for_a_streak(self):
        self.streaks["nightdrive-mail-sync.service"] = 3
        done = {"MESSAGE_ID": journal.FINISHED, "_UID": UID, "__REALTIME_TIMESTAMP": "1795813024532896"}
        self.j.handle({**done, "USER_UNIT": "nightdrive-tasks-due.service"})
        self.j.handle({**done, "USER_UNIT": "nightdrive-mail-sync.service"})
        self.j.handle({**done, "USER_UNIT": "nightdrive-mail-sync.service"})
        self.j.handle({**done, "_UID": "0", "UNIT": "x.service"})          # the system manager's
        self.assertEqual(self.sent, [("unit.recovered", {"unit": "nightdrive-mail-sync.service", "streak": 3})])

    def test_a_name_cut_inside_a_character(self):
        # journalctl gives a COMM split inside a UTF-8 character as a list of bytes: harmless() raised on it (#4745)
        self.j.handle(core([102, 105, 0xe2, 0x82]))
        self.assertEqual(self.sent[0][1]["name"], "fi\ufffd")

    def test_long_running_unit_recovers_on_a_clean_stop_only(self):
        # A simple unit with Restart=on-failure says "Started" before each failure: that isn't a success (#4745)
        self.streaks["simple-hub.service"] = 2
        base = {"_UID": UID, "__REALTIME_TIMESTAMP": "1795813024532896", "USER_UNIT": "simple-hub.service"}
        self.j.handle({**base, "MESSAGE_ID": journal.FINISHED})
        self.assertEqual(self.sent, [])
        self.j.handle({**base, "MESSAGE_ID": journal.FAILED})              # failed as it was stopped (logout)
        self.j.handle({**base, "MESSAGE_ID": journal.STOPPED_OK, "__REALTIME_TIMESTAMP": "1795813024632896"})
        self.assertEqual(self.sent, [])
        self.j.handle({**base, "MESSAGE_ID": journal.STOPPED_OK, "__REALTIME_TIMESTAMP": "1795813124532896"})
        self.assertEqual(self.sent, [("unit.recovered", {"unit": "simple-hub.service", "streak": 2})])


if __name__ == "__main__":
    unittest.main()
