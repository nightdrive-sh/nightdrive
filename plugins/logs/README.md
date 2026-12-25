# Logs

The journal, log files and the signal bus in one place: Nightdrive's own services first, then your other user units and
the system journal, any log file (Laravel's `storage/logs` under `~/Projects` is found by itself), Apache's, nginx's
and PHP-FPM's logs, your Docker and Podman containers, your servers' logs over ssh, and the signals as they pass. A stack trace is folded into its error's row (a very long one, such as a dump, keeps its first 2000 lines and last 500).

![Logs: a Laravel shop's log, a failed job's error opened to its stack trace, and the sources on the left](logs.jpg)

## Using it

Open it with Hyper L, from the launcher, or `logs open SOURCE` on a source. The sidebar lists the sources: all your units,
the system journal and the signals first, then the log files, the web servers' logs, the containers (running ones
first), the other computers' logs, Nightdrive's units and your other units (the last five fold). The entries come oldest first and follow what is written, as `tail -f` does: scroll up or pick a row and it
stops there (the header counts what came meanwhile), End or `f` follows again.

| Keys | |
| --- | --- |
| `?` | Logs' keys |
| ↑ ↓ or `j` `k` | Pick an entry (and stop following); `gg` `Home` the oldest, ⇧G `End` the newest, following again |
| ⏎ `o` `l` | Open or fold the entry's stack trace (a click on its line count does too), `Esc` folds it. With none picked they pick the newest |
| `/` or ⌘F | Filter by words, in the message, the unit and the trace. `Enter` or ↓ back to the entries, `Esc` clears them |
| `e` | The least level shown: All, Info, Warnings, Errors |
| `f` | Follow what comes, or stop where it is |
| `s`, ⇧↑ ⇧↓, ⌘A | Mark an entry (and on to the next), mark on the way, mark all; ⇧-click marks a span, ⌘-click or Ctrl-click one. `Esc` or a click on the list's free space lets go |
| `c` (⌘C) | Copy the marked entries (else the picked one) with their traces, as `logs show` prints them |
| ⇧C | Inspect with Claude: Ask Claude explains them at once and says whether you need to do something |
| Right click, `Menu` ⇧F10 | Inspect with Claude, Copy |
| `1`–`9` | The sidebar's rows: all your units, System, Signals, then the files |
| Ctrl ↑ ↓ | The source before, after |
| ⌘K | Go to a source, one in a folded group too: type a few letters of its name, `Enter` |
| `h` ←, `Tab` | Keys to the sidebar: `j` `k` or `1`–`9` open a source, `l` `o` ⏎ → or `Esc` back to the entries, the newest picked (the top one in sight when not following) |
| `a` (the header's bell) | Its errors send the `log.error` signal: a notification by default (**Show** opens the entry here), or what your rules make of it. Again to stop |
| `n` (⌘N), `d` (Del ⌘⌫) | Add a log file or glob, or another computer's log (`ssh:HOST…`); take out one you added (⌘Z puts it back) |
| ⌘R | Read the source again |
| `Space` ⇧Space | Page down, up |
| ⌘B | Hide or show the sidebar |

- A window keeps the last 5000 entries of its source; it reads the last 1000 when the source opens.
- **Where you were:** after a restart, an update or a crash Logs opens on the same source, filter and entry, or follows on. Closed by you it follows the same source from its end, without the filter.
- A signal's rules (`rule.fired`) show under the signal that fired them.
- `log.error` comes from the logs you picked with `a` (or `logs alert add`), at error or worse and from then on: at most one a minute per log (the rest counted in its `count`), its message cut to 300 characters with codes and keys hidden. A service of its own follows them (`nightdrive-logs-alert.service`), running only while one is picked (`logs uninstall` stops it, `logs install` starts it again). A service's Python traceback counts as an error, as in the window. The signal bus itself can't be picked.
- What goes to Claude has its codes, keys and passwords hidden first, as `logs_recent`'s; at most the last 50 marked entries, each trace its last 60 lines, and fewer when they don't fit in one request (about 96 KB).
- Below 720 px the sidebar and the entries take turns (`Tab` or the header's button shows the sources), and below 560 px an entry's time and unit go on a line over its message.

## Sources

| Source | |
| --- | --- |
| `journal:UNIT` | A user unit (`journal:nightdrive-mail-sync.service`); `journal:user` all of them |
| `journal:system`, `journal:system:UNIT` | The system journal, or one of its units (all of it only in the `wheel` or `systemd-journal` group) |
| `file:PATH` | A log file; a glob reads its newest match. Laravel's format is read with its context and trace; Apache's and nginx's error and access logs (a 4xx a warning, a 5xx an error), PHP's error log and PHP-FPM's with their levels and times; any other line by line, its level guessed from words such as ERROR and WARN, coloured or not |
| `docker:NAME`, `podman:NAME` | A container's log (`docker logs`), stdout and stderr, at the engine's times. Docker's are listed only when you may use it (the `docker` group) |
| `ssh:HOST`, `ssh:HOST:journal:…`, `ssh:HOST:file:PATH` | Another computer's journal (its system journal by default, any `journal:` source as above) or a file there (absolute, or in the home you log in to; no glob), read over ssh. Read only: only `journalctl` and `tail` run there. ssh asks nothing (BatchMode), so a key or agent must let you in and its host key be known: `ssh HOST` once in a terminal first |
| `signals`, `signals:PATTERN` | The signal bus ([docs/signals.md](../../docs/signals.md)); `rule.fired` points at the signal that fired it. Only read, never kept |

- Found by themselves: `~/Projects/*/storage/logs/*.log`; a daily log's files (`laravel-2026-12-05.log` …) are one source, its newest file.
- Web: Apache's, nginx's and PHP-FPM's services (their lines in the system journal) and current logs in `/var/log/httpd`, `apache2`, `nginx` and `php-fpm`. Fedora lets only root read `/var/log/httpd`: its `error_log` shows with a lock, and opening it gives the one-time command that lets you read it (`sudo setfacl -R -m u:$USER:rX /var/log/httpd && sudo setfacl -d -m u:$USER:rX /var/log/httpd`).
- Your own files and remote logs (`logs add`) are kept in `~/.config/nightdrive/logs.json`, on this machine only.
- Following a file goes on through its rotation (`tail -F`); a glob's moves on to a newer match (a daily log's next day) within 30 seconds.

## Commands

| Command | |
| --- | --- |
| `logs sources [--json]` | Every source, grouped as the window lists them |
| `logs show SOURCE [-n N] [--since WHEN] [--level LEVEL] [--grep TEXT] [-f] [--json]` | The last N entries (200), then with `-f` what comes. WHEN: `10m`, `2h`, `today`, `14:00` or an ISO time; LEVEL: the least shown, `debug` `info` `notice` `warning` `error` `critical`; TEXT: plain text, case-insensitive. A file is read back at most 64 MB from its end |
| `logs add PATH`, `logs remove PATH` | A log file (or a glob) of your own among the sources, or another computer's: `logs add ssh:web1`, `logs add ssh:web1:file:/var/log/nginx/error.log` |
| `logs`, `logs open SOURCE [--at TIME]` | The window, on that source and at that time (an entry's `time`) |
| `logs alert add\|remove SOURCE`, `logs alert list [--json]` | Its errors as `log.error` signals, or not; the ones picked |
| `logs ask inspect\|prompt` | Entries as JSON on stdin (`{source, title, entries}`, as `show --json` gives them) to Ask Claude, or the request printed: masked |
| `logs install`, `logs uninstall` | Logs among the desktop's apps, or out of them |

`--json` gives `{source, entries}`, or with `-f` one entry a line: `time` (ISO, local), `level`, `source`, `unit` or
`topic`, `message`, `trace` (the folded lines) and `data` (the journal's pid and cursor, Laravel's env and context, a
signal's id, sender and data).

A Nightdrive service's failure notification (`unit.failed`'s **Show the log**) opens here, on its unit at the failed
run, once Logs is installed.

Claude reads the journal, the files, the web servers' logs and the containers with `logs_sources` and `logs_recent` (Settings › Claude › Access › Logs): never
the signals, which are `signals_recent`'s, a file Logs doesn't list, nor another computer's log. Codes, keys and passwords in them come hidden.

Needs: python3, journalctl
Keys: Hyper L
