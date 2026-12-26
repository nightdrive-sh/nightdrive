"""Before sleep or shutdown, a moment for the sessions' snapshot (snapshot.py, #4073): logind's PrepareForSleep(true)
and PrepareForShutdown(true) call before() while a delay inhibitor holds the machine up, and the inhibitor goes when it
returns. After a wake it is taken again: logind tells of the wake a moment before its own sleep job is over and refuses
until then, so it is asked again every AGAIN_EVERY seconds, as a new sleep before the next look would not wait for the
snapshot (#6080).

A sleep never waits for a network that is gone (#6081). NetworkManager takes it down on the same signal, so the write
could only hang, and logind waited its whole InhibitDelayMaxSec (5 s) at each sleep: the inhibitor goes as soon as
netstate.py tells of it, and after HOLD at the latest. So what is on the Hub after a lid close is what was there before
it: Nightdrive's own Sleep saves first (sleepsave.py), and a session's change is written within seconds. A shutdown keeps
its network until the services have ended, and has logind's whole time.

The inhibitor is held only while wanted() says so (a Hub joined), looked at every LOOK_EVERY seconds, so a computer
without a Hub sleeps exactly as before. Its own thread runs a GLib loop, and before() a thread of its own beside it, so
the loop hears of the network meanwhile; without PyGObject or the system bus (a container, the tests) it does nothing.
"""
import os
import threading

LOGIN1 = "org.freedesktop.login1"
MANAGER = "/org/freedesktop/login1"
LOOK_EVERY = 60     # seconds between looks at whether the inhibitor is wanted
AGAIN_EVERY = 1     # seconds before asking again when logind is still at the last sleep
AGAIN_TIMES = 20    # then it is told of in the log and left to the next look
HOLD = 2            # seconds a sleep waits at most, where no NetworkManager tells of the network
BUSY = LOGIN1 + ".OperationInProgress"


def start(before, wanted, network):
    """before(sleep): write the snapshot, within a few seconds (sleep: False before a shutdown); wanted(): whether to
    hold the inhibitor at all; network: a netstate.Network, followed here."""
    threading.Thread(target=_run, args=(before, wanted, network), daemon=True, name="sleepwatch").start()


def _run(before, wanted, network):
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
    # again: the source that asks again; turn: which sleep this is, so that a before() that ends after the wake, or the
    # last sleep's HOLD, doesn't give back the inhibitor of the next one
    held = {"fd": None, "going": False, "sleep": False, "again": None, "turn": 0}

    def after(seconds, call):
        source = GLib.timeout_source_new(int(seconds * 1000))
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
        elif not held["going"]:     # going: before() is at it, and gives it back
            release()
        return True

    def ended(turn):
        if held["turn"] == turn:
            release()
        return False

    def write(turn, sleep):
        try:
            before(sleep)
        except Exception as e:
            print(f"companion: snapshot before {'sleep' if sleep else 'shutdown'} failed: {e}", flush=True)
        after(0, lambda: ended(turn))

    def on_signal(_conn, _sender, _path, _iface, name, params):
        going = bool(params.unpack()[0])
        sleep = name == "PrepareForSleep"
        held["turn"] += 1
        held["going"], held["sleep"] = going, sleep and going
        if not going:               # awake again (a shutdown has no "false")
            look()
        elif sleep and network.gone:
            release()
        elif held["fd"] is not None:
            turn = held["turn"]
            threading.Thread(target=write, args=(turn, sleep), daemon=True, name="before-sleep").start()
            if sleep:
                after(HOLD, lambda: ended(turn))

    def network_gone():
        if held["sleep"]:
            release()

    network.on_gone = network_gone
    network.follow(bus)
    for signal in ("PrepareForSleep", "PrepareForShutdown"):
        bus.signal_subscribe(LOGIN1, LOGIN1 + ".Manager", signal, MANAGER, None, Gio.DBusSignalFlags.NONE, on_signal)
    look()
    after(LOOK_EVERY, look)
    GLib.MainLoop.new(ctx, False).run()
