"""What comes from the other computer, for rfb.py (#5074): its socket, or farpack.py's zstd stream unpacked."""
import select

try:
    from compression import zstd
except ImportError:
    zstd = None   # Python before 3.14: lib.py then asks for the plain socket

WINDOW_MOST = 27   # farpack.py's is 26
PIECE = 1 << 18


class Inflow:
    def __init__(self, sock, packed=False):
        self.sock = sock
        self.total = 0        # bytes that came over the network
        self.stream = None
        if packed:
            how = sock.recv(1)
            if how == b"Z":
                self.stream = zstd.ZstdDecompressor(options={zstd.DecompressionParameter.window_log_max: WINDOW_MOST})
            elif how != b"P":
                raise OSError("the connection closed" if not how else "it isn't packed as this viewer knows")
        self.packed = self.stream is not None

    def ready(self, timeout):
        """Whether something can be read within timeout seconds (None: as long as it takes)."""
        if self.stream and not self.stream.needs_input:
            return True
        return bool(select.select([self.sock], [], [], timeout)[0])

    def recv_into(self, view):
        """As a socket's: how many bytes, 0 at its end."""
        if not self.stream:
            n = self.sock.recv_into(view)
            self.total += n
            return n
        while True:
            data = b""
            if self.stream.needs_input:
                data = self.sock.recv(PIECE)
                if not data:
                    return 0
                self.total += len(data)
            try:
                out = self.stream.decompress(data, len(view))
            except (zstd.ZstdError, EOFError) as e:
                raise OSError(f"what came couldn't be unpacked: {e}") from None
            if out:
                view[:len(out)] = out
                return len(out)
