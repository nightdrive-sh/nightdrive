.pragma library
// When a print is to be ready (#4584), as lib/clock.py has it (clock_test.py holds the two together). Times are
// milliseconds, as Date's; hhmm is "07:00", as Dates.parseTime gives it.

// The first time the clock here shows hhmm, at `after` or later
function nextAt(after, hhmm) {
    const d = new Date(after)
    const at = day => new Date(d.getFullYear(), d.getMonth(), d.getDate() + day, +hhmm.slice(0, 2), +hhmm.slice(3)).getTime()
    return at(0) < after ? at(1) : at(0)
}

// The end of the quiet hours (["23:00", "07:00"], or null) that `finish` falls in; 0 when it doesn't
function morning(finish, quiet) {
    if (!quiet) return 0
    const end = nextAt(finish, quiet[1])
    return finish < end && end < nextAt(finish, quiet[0]) ? end : 0
}
