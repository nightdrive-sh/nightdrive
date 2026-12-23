"""A sequencer of the tests' own (alsaseq.Seq's calls, no ALSA): a controller or Studio put in and taken away by hand.
Never the real one with a made-up Launchkey: the user's own service would take it for theirs and turn their volume."""
DAW = "Launchkey MK3 25:Launchkey MK3 25 LKMK3 DAW In"
KEYS = "Launchkey MK3 25:Launchkey MK3 25 LKMK3 MIDI In"


class FakeSeq:
    def __init__(self):
        self.clients, self.inputs, self.sent, self.connected, self.waiting = {0: "System"}, [], [], set(), []
        self.refuse = False

    def plug(self, client=24):
        self.clients[client] = "Launchkey MK3 25"
        self.inputs += [((client, 0), KEYS), ((client, 1), DAW)]
        self.waiting.append(("change",))

    def unplug(self, client=24):
        self.clients.pop(client)
        self.inputs = [i for i in self.inputs if i[0][0] != client]
        self.connected = {a for a in self.connected if a[0] != client}
        self.waiting.append(("gone", (client, None)))

    def studio(self, on, client=130, name="nightstudio-probe"):
        if on:
            self.clients[client] = name
            self.waiting.append(("change",))
        else:
            self.clients.pop(client)
            self.waiting.append(("gone", (client, None)))

    def play(self, *messages, port=1, client=24):
        """What the device sends; heard only by who is connected to it"""
        if (client, port) in self.connected:
            self.waiting += [("midi", (client, port), bytes(m)) for m in messages]

    def look(self):
        return dict(self.clients), list(self.inputs)

    def connect(self, addr, out=False):
        if self.refuse:
            raise OSError("busy")
        self.connected.add(addr)

    def disconnect(self, addr):
        self.connected.discard(addr)

    def send(self, addr, message):
        self.sent.append(tuple(message))
        return addr in self.connected

    def read(self):
        out, self.waiting = self.waiting, []
        return out

    def took(self):
        """What was sent since the last ask"""
        out, self.sent = self.sent, []
        return out
