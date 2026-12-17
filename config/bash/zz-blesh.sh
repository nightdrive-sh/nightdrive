# Configures and attaches ble.sh (loaded by 00-blesh.sh); runs last, after the prompt and history settings.
if [[ ${BLE_VERSION-} ]]; then
  ble-face auto_complete=fg=8                 # the suggestion in the terminal palette's dim grey (default: grey background)
  bleopt exec_errexit_mark=                   # the prompt already turns red on an error, no "[ble: exit 1]" line
  # ↑/↓ search history for lines starting with what is typed; on an empty line they step through history as usual
  ble-bind -m emacs -f up   'history-search-backward hide-status:immediate-accept:empty=emulate-readline:point=end'
  ble-bind -m emacs -f down 'history-search-forward hide-status:immediate-accept:empty=emulate-readline:point=end'
  command -v fzf >/dev/null 2>&1 && ble-import -d integration/fzf-key-bindings   # Ctrl+R, Ctrl+T, Alt+C

  # Termius (the SSH app) types its shell integration script into the shell right after login, as keys, not as a
  # bracketed paste. readline runs it command by command, but ble.sh's Enter only adds a line while more input is
  # waiting, so the script sat in a MULTILINE buffer, never run (#4794). Termius sets nothing on the server to know it
  # by, so the script's own names do: while the buffer mentions them, Enter runs it once it is a complete command, as
  # readline would, and so does every Enter of the rest of that burst. Any other Enter is ble.sh's own.
  _nd_termius_burst=
  # shellcheck disable=SC2154  # _ble_edit_str is ble.sh's buffer
  function ble/widget/nightdrive/accept-or-newline {
    if [[ $_nd_termius_burst || $_ble_edit_str == *_termius_si* || $_ble_edit_str == *ShellIntegrationReady* ]]; then
      ble-edit/content/update-syntax
      if ble/syntax:bash/is-complete; then
        # Still more typed input waiting: the script goes on, keep running its commands as they complete.
        if ble/decode/has-input; then _nd_termius_burst=1; else _nd_termius_burst=; fi
        ble/widget/accept-line
        return
      fi
    fi
    ble/widget/accept-single-line-or-newline
  }
  ble-bind -m emacs -f 'C-m' nightdrive/accept-or-newline
  ble-bind -m emacs -f 'RET' nightdrive/accept-or-newline

  ble-attach
fi
