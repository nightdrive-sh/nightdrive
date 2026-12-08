"""Numbers as the commands and the notifications say them."""


def duration(seconds):
    if seconds is None:
        return "?"
    minutes = max(1, int(seconds / 60 + 0.5))        # as the window rounds: round() takes 2.5 to 2
    return "%d min" % minutes if minutes < 60 else "%d h %d min" % divmod(minutes, 60)


def and_text(names, most=None):
    """"hook, clip and box"; with more than `most`, "hook, clip and 4 others"."""
    if most and len(names) > most:
        names = names[:most - 1] + ["%d others" % (len(names) - most + 1)]
    return " and ".join([", ".join(names[:-1]), names[-1]] if len(names) > 1 else names)


def copies_text(n):
    return "1 copy" if n == 1 else "%d copies" % n
