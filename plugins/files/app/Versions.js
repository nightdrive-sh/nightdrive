.pragma library
.import "kit/Dates.js" as Dates

// Previous versions' words (VersionsPanel, #5042): when a version is from, and what is said when there is none.

// "Today 21:10", "Yesterday 21:10", "Tue 8 Dec 2026, 21:10": r is the region (Regional)
function when(iso, r, now) {
    const d = Dates.toDate(iso), n = now || new Date()
    if (!d) return ""
    const days = Math.round((new Date(n.getFullYear(), n.getMonth(), n.getDate())
                             - new Date(d.getFullYear(), d.getMonth(), d.getDate())) / 86400000)
    const time = Dates.format(d, "time", r)
    if (days === 0) return "Today " + time
    if (days === 1) return "Yesterday " + time
    return Dates.dayName(d.getDay(), true) + " " + Dates.format(d, "medium", r) + ", " + time
}

// Under versions found: what else there is to know of them
function besides(end) {
    if (end.unread) return end.unread + " of " + end.snapshots + " backups couldn't be read"
    return end.left_out ? "Not backed up any more: " + end.left_out : ""
}

// Nothing found: why, from versions' last line ({ snapshots, left_out })
function none(end) {
    if (!end) return ""
    if (end.left_out) return "The backup doesn't hold it: " + end.left_out + "."
    if (end.unread) return "None of the backups that could be read has it; " + end.unread + " of " + end.snapshots + " couldn't be."
    if (!end.snapshots) return "There is no backup that could have it yet."
    return end.snapshots === 1 ? "The one backup kept doesn't have it." : "None of the " + end.snapshots + " backups kept has it."
}
