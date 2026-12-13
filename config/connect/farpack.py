"""What wayvnc sends, packed with zstd on its way to the viewer (#5074): runs on the other computer, sent there with
far.py. The standard library only.

Between ssh and wayvnc: a Unix socket of its own (ID.zst) that joins each viewer to wayvnc's (ID.sock). Its first byte
says how what follows comes: Z, one zstd stream, flushed at each read; P, as it is, where Python is older than 3.14 and
has no zstd. What the viewer sends goes as it is.

Why: a screen's own pixels pack better against the last pictures than any of VNC's encodings do alone, as most of what
changes was there already, a little higher up. A 3000x1800 page of text scrolling takes 30 kB a picture so, exact, and
5 ms to pack; as Tight's JPEG 1.6-3 MB, which a Wi-Fi of 280 Mb/s carries 17 times a second. So the viewer asks wayvnc
for raw pixels, and for JPEG only when these don't pack (a video: rfb.py).
"""
import os
import socket
import threading

try:
    from compression import zstd
except ImportError:
    zstd = None

ROOM = 1 << 20       # bytes packed at a time
WINDOW = 26          # 64 MB of what went before to pack against: two pictures of a 4K screen
LEVEL = 1
HASH = 20            # its table's 2^20 places: the level's own few forget a photo before the next picture comes


def pump(read, write, pack=None):
    """read's socket to write's, until either ends; then both end."""
    room = memoryview(bytearray(ROOM))
    try:
        while n := read.recv_into(room):
            while pack and n < ROOM:     # what is there already goes along: a picture in few pieces
                try:
                    more = read.recv_into(room[n:], 0, socket.MSG_DONTWAIT)
                except BlockingIOError:
                    break
                if not more:
                    break
                n += more
            # No SIGPIPE when the other end has gone: far.py takes one as ssh's end, and stops without saying why
            write.sendall(pack(room[:n]) if pack else room[:n], socket.MSG_NOSIGNAL)
    except OSError:
        pass
    for s in (read, write):
        try:
            s.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass


def packer():
    c = zstd.ZstdCompressor(options={zstd.CompressionParameter.compression_level: LEVEL,
                                     zstd.CompressionParameter.window_log: WINDOW,
                                     zstd.CompressionParameter.hash_log: HASH})
    return lambda data: c.compress(data, c.FLUSH_BLOCK)


def join(viewer, to):
    vnc = socket.socket(socket.AF_UNIX)
    try:
        vnc.connect(to)
        viewer.sendall(b"Z" if zstd else b"P", socket.MSG_NOSIGNAL)
    except OSError:
        viewer.close()
        vnc.close()
        return
    up = threading.Thread(target=pump, args=(viewer, vnc), daemon=True)
    up.start()
    pump(vnc, viewer, packer() if zstd else None)
    up.join()
    viewer.close()
    vnc.close()


def serve(path, to):
    """Listens on path, for viewers of the VNC server on to, as long as this program runs."""
    listener = socket.socket(socket.AF_UNIX)
    listener.bind(path)
    os.chmod(path, 0o600)
    listener.listen(4)

    def accept():
        while True:
            try:
                viewer, _ = listener.accept()
            except OSError:
                return
            threading.Thread(target=join, args=(viewer, to), daemon=True).start()
    threading.Thread(target=accept, daemon=True).start()
    return listener
