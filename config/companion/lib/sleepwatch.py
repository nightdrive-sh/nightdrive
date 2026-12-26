"""Before sleep or shutdown, a moment for the sessions' snapshot (snapshot.py, #4073): logind's PrepareForSleep(true)
and PrepareForShutdown(true) call before() while a delay inhibitor holds the machine up (at most logind's
InhibitDelayMaxSec, 5 s by default), and the inhibitor goes when it returns. After a wake it is taken again: logind
tells of the wake a moment before its own sleep job is over and refuses until then, so it is asked again every
AGAIN_EVERY seconds, as a new sleep before the next look would not wait for the snapshot (#6080).

The inhibitor is held only while wanted() says so (a Hub joined), looked at every LOOK_EVERY seconds, so a computer
without a Hub sleeps exactly as before. Its own thread runs a GLib loop; without PyGObject or the system bus (a
container, the tests) it does nothing.
"""
import os
import threading

LOGIN1 = "org.freedesktop.login1"
MANAGER = "/org/freedesktop/login1"
LOOK_EVERY = 60     # seconds between looks at whether the inhibitor is wanted
AGAIN_EVERY = 1     # seconds before asking again when logind is still at the last sleep
AGAIN_TIMES = 20    # then it is told of in the log and left to the next look
BUSY = LOGIN1 + ".OperationInProgress"


def start(before, wanted):
    """before(): write the snapshot, within a few seconds; wanted(): whether to hold the inhibitor at all."""
    threading.Thread(target=_run, args=(before, wanted), daemon=True, name="sleepwatch").start()


def _run(before, wanted):
    try:
        import gi
        gi.require_version("Gio", "2.0")
        from gi.repository import Gio, GLib
        bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
    except Exception as e:     # no PyGObject, no system bus: GLib.Error can't be named before gi loads
        print(f"companion: no snapshot before sleep: {e}", flush=True)
        return
    ctx = GLib.MainContext.new()
    ctx.push_thread_default()
    held = {"fd": None, "going": False, "again": None}     # again: the source that asks again

    def after(seconds, call):
        source = GLib.timeout_source_new_seconds(seconds)
        source.set_callback(lambda *_: call())
        source.attach(ctx)
        return source

    def take(times=AGAIN_TIMES):
        if held["fd"] is not None or held["going"] or held["again"]:
            return
        try:
            res, fds = bus.call_with_unix_fd_list_sync(
                LOGIN1, MANAGER, LOGIN1 + ".Manager", "Inhibit",
                GLib.Variant("(ssss)", ("sleep:shutdown", "Nightdrive Companion",
                                        "The sessions' snapshot goes to the Hub first", "delay")),
                GLib.VariantType("(h)"), Gio.DBusCallFlags.NONE, -1, None, None)
            held["fd"] = fds.get(res.unpack()[0])
        except GLib.Error as e:
            if times and Gio.DBusError.get_remote_error(e) == BUSY:
                held["again"] = after(AGAIN_EVERY, lambda: again(times - 1))
                return
            print(f"companion: no sleep inhibitor: {e.message}", flush=True)

    def again(times):
        held["again"] = None
        look(times)
        return False

    def release():
        if held["fd"] is not None:
            os.close(held["fd"])
            held["fd"] = None

    def look(times=AGAIN_TIMES):
        try:
            want = bool(wanted())
        except Exception:
            want = False
        if want:
            take(times)
        else:
            release()
        return True

    def on_signal(_conn, _sender, _path, _iface, name, params):
        going = bool(params.unpack()[0])
        if going:
            held["going"] = True
            if held["fd"] is not None:
                try:
                    before()
                except Exception as e:
                    print(f"companion: snapshot before {name[10:].lower()} failed: {e}", flush=True)
            release()
        else:                       # awake again (a shutdown has no "false")
            held["going"] = False
            look()

    for signal in ("PrepareForSleep", "PrepareForShutdown"):
        bus.signal_subscribe(LOGIN1, LOGIN1 + ".Manager", signal, MANAGER, None, Gio.DBusSignalFlags.NONE, on_signal)
    look()
    after(LOOK_EVERY, look)
    GLib.MainLoop.new(ctx, False).run()
