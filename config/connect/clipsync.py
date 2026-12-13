"""Which clipboard texts view.py sends to the other computer (#5059), apart from GTK so a test can reach it.

Nothing before the VNC handshake is done: a ClientCutText in the middle of it would end the connection, and GTK reports
the clipboard's owner the moment the window gets the keyboard. Then a local text goes over unless it is the last one
either side saw: the other computer's own copy coming back (setting our clipboard changes its owner) isn't sent back,
but a text copied here again after another one is.
"""


class ClipSync:
    def __init__(self):
        self.up = False
        self.last = None   # the last text seen either way

    def ready(self):
        """The handshake is done: from now on texts go over."""
        self.up = True

    def from_server(self, text):
        self.last = text

    def to_send(self, text):
        """text, when it should go to the other computer (and it is then the last one seen), else None."""
        if not self.up or not text or text == self.last:
            return None
        self.last = text
        return text
