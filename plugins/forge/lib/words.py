"""Numbers as the commands and the notifications say them."""


def duration(seconds):
    if seconds is None:
        return "?"
    minutes = max(1, int(seconds / 60 + 0.5))        # as the window rounds: round() takes 2.5 to 2
    return "%d min" % minutes if minutes < 60 else "%d h %d min" % divmod(minutes, 60)


def copies_text(n):
    return "1 copy" if n == 1 else "%d copies" % n
