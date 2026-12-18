"""What `tasks … --json` prints (cli.main)."""

import json


def dumps(out, **how):
    """--json's text, UTF-8, but ASCII (\\uXXXX) when it holds a name that isn't UTF-8 (a lone surrogate: a path an
    app's card names, #5471), which UTF-8 can't carry: the window then reads it as Files' own JSON gives it"""
    text = json.dumps(out, ensure_ascii=False, **how)
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        text = json.dumps(out, **how)
    return text
