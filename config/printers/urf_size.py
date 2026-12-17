"""A URF kept off the sizes a Samsung C43x can't read (urf.py, #5082).

Its decoder fails on a stream a little over 512 KiB: it reads the first 512 KiB and one or two more, prints "URF ERROR -
[URF]Decoding Fail" on the paper and tells IPP the job completed. Tried on the printer (firmware SPL_V10.48.01):

    ≤ 500 KiB           prints   (ten letters)
    521 KiB             fails    every time, and the same stream with every pixel white too: not what is on the page
    693, 719, 1181 KiB  print    the failing page's own lines among them, packed less tightly

So a stream that ends about at the 512 KiB mark is packed less tightly until it ends well past it: the same pixels, in
more bytes. What such a printer's buffer does at its later multiples isn't known, so those are kept clear of as well; it
costs at most MARGIN bytes."""
BUFFER = 512 * 1024   # the printer's, as its failures show it
NEAR = 11 * 1024      # how far before a multiple of BUFFER it is kept off too: the largest that printed was 500.6 KiB
MARGIN = 156 * 1024   # how far past a multiple of BUFFER is safe: 1181 KiB is 157 past one, and a phone's 637 printed
FILE_HEADER, PAGE_HEADER = 12, 32   # "UNIRAST\0" and the page count; each page's own
CAPS = (64, 32, 16, 8, 4, 2, 1)     # pixels per packet, tried in turn when the lines alone don't add enough


def target(size):
    """The size a stream of this size should have: its own, or MARGIN past the mark it ends too close to."""
    past = (size + NEAR) % BUFFER - NEAR  # bytes past the mark, negative just before it
    return size if size < BUFFER - NEAR or past >= MARGIN else size - past + MARGIN


def fit(path):
    """Rewrites the URF at path when its size is one the printer fails on."""
    with open(path, "rb") as f:
        data = f.read()
    grown = grow(data, target(len(data)))
    if len(grown) != len(data):
        with open(path, "wb") as f:
            f.write(grown)


def grow(data, size):
    """The same pages in at least size bytes: first with fewer repeated lines, then, where a page has too few of
    them, with shorter packets."""
    if len(data) >= size:
        return data
    out = _repack(data, size, None)
    for cap in CAPS:
        if len(out) >= size:
            break
        out = _repack(data, size, cap)
    return out


def _repack(data, size, cap):
    """data with its repeated lines written out and no packet over cap pixels (None: as they are), from the top until
    size bytes are sure to come; the rest as it is."""
    out, p, need = bytearray(data[:FILE_HEADER]), FILE_HEADER, size - len(data)
    while p < len(data):
        head = data[p:p + PAGE_HEADER]
        out += head
        p += PAGE_HEADER
        pixel = head[0] // 8
        width, height = int.from_bytes(head[12:16], "big"), int.from_bytes(head[16:20], "big")
        y = 0
        while y < height:
            if need <= 0:
                return bytes(out + data[p:])
            times = data[p] + 1  # a line starts with how many more times it is repeated
            start, p = p + 1, _line_end(data, p + 1, width, pixel)
            line = data[start:p]
            if cap:
                short = _split(line, pixel, cap)
                need -= len(short) - len(line)
                line = short
            # As many of the repeats as it takes, each a line of its own
            alone = min(times - 1, max(0, -(-need // (len(line) + 1))))
            out += (b"\0" + line) * alone + bytes([times - 1 - alone]) + line
            need -= alone * (len(line) + 1)
            y += times
    return bytes(out)


def _line_end(data, p, width, pixel):
    """Where the line whose packets start at p ends. A packet's first byte: 0-127 one pixel that many + 1 times, 129-255
    257 minus it pixels as they are, 128 the rest of the line blank."""
    x = 0
    while x < width:
        code = data[p]
        if code == 128:
            return p + 1
        x += code + 1 if code < 128 else 257 - code
        p += 1 + (pixel if code < 128 else (257 - code) * pixel)
    return p


def _split(line, pixel, cap):
    """The line's packets, none over cap pixels."""
    out, p = bytearray(), 0
    while p < len(line):
        code = line[p]
        p += 1
        if code == 128:
            out.append(code)
        elif code < 128:
            value, left = line[p:p + pixel], code + 1
            p += pixel
            while left:
                n = min(left, cap)
                out.append(n - 1)
                out += value
                left -= n
        else:
            end = p + (257 - code) * pixel
            while p < end:
                n = min((end - p) // pixel, cap)
                out.append(257 - n if n > 1 else 0)  # one pixel is a run of one: 256 doesn't fit the byte
                out += line[p:p + n * pixel]
                p += n * pixel
    return bytes(out)
