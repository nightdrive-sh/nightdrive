.pragma library

// 5 120: a narrow space that doesn't break, as the thousands' mark differs from land to land
function number(n) { return String(n).replace(/\B(?=(\d{3})+$)/g, "\u202f") }
function photos(n) { return number(n) + (n === 1 ? " photo" : " photos") }

// The days a photo still has in the Trash
function left(days) { return days < 1 ? "Goes today" : days + (days === 1 ? " day left" : " days left") }

// The folder a photo is in, "" for none, and a path's own name
function folder(file) { return file.slice(0, Math.max(0, file.lastIndexOf("/"))) }
function name(file) { return file.slice(file.lastIndexOf("/") + 1) }

// 4.2 MB, as `photos info` says it
function size(bytes) {
    return bytes >= 1e6 ? (bytes / 1e6).toFixed(1) + " MB" : Math.max(1, Math.round(bytes / 1e3)) + " kB"
}
