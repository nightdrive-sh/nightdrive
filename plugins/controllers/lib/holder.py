"""Who has the controller: us, its owner (Studio for a Launchkey), or nobody as it isn't plugged in.

An owner is known by its MIDI client: Studio's engine always has one open (its probe, plugins/studio/engine/src/midi.rs)
and the sequencer tells as one comes, before it has connected to anything. So Studio needs nothing for this, a crash of
it gives the controller back too, and a Studio without MIDI (a test window) never takes it.

Handing over sends nothing: Studio turns DAW mode on itself, and an "off" of ours could land after its "on". It
turns the mode off as it quits; then this turns it on again.
"""
SETTLE = 0.5      # s from a controller or its owner's leaving to taking it: a port just plugged in isn't ready at once, and
                  # Studio closes one client and opens the next between its looks
ABSENT, WAITING, HELD, OWNER = "absent", "waiting", "held", "owner"


class Holder:
    def __init__(self, seq, device):
        self.seq, self.device = seq, device
        self.state = ABSENT
        self.ports = {}           # "daw" -> its address, while it is plugged in
        self.since = 0.0
        self.layout = None        # the pads' layout now, None for one without lights of ours

    def look(self, clients, inputs, now):
        """What the sequencer has now -> the state. True when it changed"""
        was = self.state
        ports = {}
        for addr, name in inputs:
            p = self.device.port(name)
            if p and p not in ports:
                ports[p] = addr
        if ports != self.ports:
            self.drop()           # another one, or in another socket: what was connected isn't
            self.ports = ports
        if "daw" not in ports:
            self.state = ABSENT
        elif any(n.startswith(self.device.owner["client"]) for n in clients.values()):
            if self.state == HELD:
                self.disconnect()
            self.state = OWNER
        elif self.state in (ABSENT, OWNER):
            self.state, self.since = WAITING, now
        elif self.state == WAITING and now - self.since >= SETTLE:
            self.since = now      # one that couldn't be taken is tried again as late
            if self.take():
                self.state = HELD
        return self.state != was

    def wait(self, now):
        """Seconds until a look is due by itself, None for never"""
        return max(0.05, self.since + SETTLE - now) if self.state == WAITING else None

    def take(self):
        try:
            for name, addr in self.ports.items():
                self.seq.connect(addr, out=name == "daw")
        except OSError:           # unplugged meanwhile, or not ready: tried again at the next look
            self.disconnect()
            return False
        self.layout = self.device.midi["layout"]["start"]
        if all([self.seq.send(self.ports["daw"], m) for m in self.device.midi["on"]]):
            return True
        self.disconnect()
        return False

    def gone(self, addr):
        """A client or a port left: one of ours may be back at the same address before the next look, without its DAW mode"""
        client, port = addr
        if any(a[0] == client and port in (None, a[1]) for a in self.ports.values()):
            self.drop()
            return True
        return False

    def drop(self):
        if self.state == HELD:
            self.disconnect()
        self.state, self.ports, self.layout = ABSENT, {}, None

    def woke(self):
        """The computer slept: the keyboard may have lost its power, and its DAW mode with it, with no word from the
        sequencer, so it is taken anew"""
        if self.state == HELD:
            self.drop()
            return True
        return False

    def disconnect(self):
        for addr in self.ports.values():
            self.seq.disconnect(addr)
        self.layout = None

    def release(self):
        """The service stops: the controller dark and in its own mode, unless its owner has it"""
        if self.state == HELD:
            for c in self.device.lit():
                self.send(self.device.light(c, self.layout, 0))
            for m in self.device.midi["off"]:
                self.send(m)
        self.drop()

    def send(self, message):
        return message is None or self.seq.send(self.ports["daw"], message)

    def which(self, addr):
        """The port of ours at an address, while we have the controller"""
        return next((p for p, a in self.ports.items() if a == addr), None) if self.state == HELD else None
