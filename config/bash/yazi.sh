# `y` opens Yazi and leaves the shell in the folder it was closed in (q; Q quits without changing). Yazi's own wrapper,
# from its documentation. Only where Yazi is installed, so `y` stays free otherwise.
if command -v yazi >/dev/null 2>&1; then
  y() {
    local tmp cwd
    tmp="$(mktemp -t "yazi-cwd.XXXXXX")" || { yazi "$@"; return; }
    yazi "$@" --cwd-file="$tmp"
    IFS= read -r -d '' cwd < "$tmp"
    rm -f -- "$tmp"
    if [ -n "$cwd" ] && [ "$cwd" != "$PWD" ]; then builtin cd -- "$cwd" || return; fi
  }
fi
