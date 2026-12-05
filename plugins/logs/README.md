# Logs

The journal, log files and the signal bus in one place: Nightdrive's own services first, then your other user units and
the system journal, any log file (Laravel's `storage/logs` under `~/Projects` is found by itself), and the signals as
they pass. A stack trace is folded into its error's row.

## Sources

| Source | |
| --- | --- |
| `journal:UNIT` | A user unit (`journal:nightdrive-mail-sync.service`); `journal:user` all of them |
| `journal:system`, `journal:system:UNIT` | The system journal, or one of its units (all of it only in the `wheel` or `systemd-journal` group) |
| `file:PATH` | A log file; a glob reads its newest match. Laravel's format is read with its context and trace, any other line by line, its level guessed from words such as ERROR and WARN |
| `signals`, `signals:PATTERN` | The signal bus ([docs/signals.md](../../docs/signals.md)); `rule.fired` points at the signal that fired it. Only read, never kept |

- Found by themselves: `~/Projects/*/storage/logs/*.log`; a daily log's files (`laravel-2026-12-05.log` …) are one source, its newest file.
- Your own files (`logs add`) are kept in `~/.config/nightdrive/logs.json`, on this machine only.
- Following a file goes on through its rotation (`tail -F`).

## Commands

| Command | |
| --- | --- |
| `logs sources [--json]` | Every source, grouped as the window lists them |
| `logs show SOURCE [-n N] [--since WHEN] [--level LEVEL] [--grep TEXT] [-f] [--json]` | The last N entries (200), then with `-f` what comes. WHEN: `10m`, `2h`, `today`, `14:00` or an ISO time; LEVEL: the least shown, `debug` `info` `notice` `warning` `error` `critical`; TEXT: case-insensitive |
| `logs add PATH`, `logs remove PATH` | A log file (or a glob) of your own among the sources |

`--json` gives `{source, entries}`, or with `-f` one entry a line: `time` (ISO, local), `level`, `source`, `unit` or
`topic`, `message`, `trace` (the folded lines) and `data` (the journal's pid and cursor, Laravel's env and context, a
signal's id, sender and data).

Needs: python3, journalctl
