# shellcheck shell=bash
# shellcheck disable=SC2154  # repo and scripts are bin/nightdrive's, which sources this file
# Part of the nightdrive command (sourced by bin/nightdrive): its own signals on the bus (docs/signals.md, #3773), for
# update, update check and plugins install/remove. The catalogue entries are in config/signals/system.json.

# bus_signal TOPIC SRC [KEY=VALUE | KEY:=JSON]…: one event through `signals emit`, which never waits; with no bus it is
# lost and nothing is said. NIGHTDRIVE_SIGNALS names another command (a test's own).
bus_signal() {
  local topic=$1 src=$2; shift 2
  "${NIGHTDRIVE_SIGNALS:-$scripts/signals}" emit "$topic" "$@" --src "$src" -q >/dev/null 2>&1 || true
}

# The bus reads its catalogue again (a plugin's signals.json, installed or removed, #4689): a signal it doesn't know there
# would go without its default notification until the next login. With no bus, nothing: it reads them when it starts.
bus_reload() {
  "${NIGHTDRIVE_SIGNALS:-$scripts/signals}" reload >/dev/null 2>&1 || true
}

# The update channel in a word, as `version` and `channel` name it
channel_name() {
  case $(git -C "$repo" branch --show-current 2>/dev/null) in main) echo stable ;; dev) echo dev ;; *) echo custom ;; esac
}
