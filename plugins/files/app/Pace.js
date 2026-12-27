.pragma library

// How long a copy still takes (OpRun), in words that hold still: told only once its speed is steady, and changed only when
// it is clearly another one, so a disk that speeds up and slows down doesn't make the number jump (#6170).

const FAST = 5, SLOW = 40      // s: the speed over the last few seconds, and over the last minute or so
const AGE = 6                  // s of copying before anything is told
const STALL = 30               // s with nothing done: a drive that didn't answer, a suspend. Left out of the speed
const ALIKE = 0.35             // the two speeds this near each other: steady

function start() { return { at: 0, done: 0, age: 0, fast: 0, fastWeight: 0, slow: 0, slowWeight: 0, minutes: -1 } }

function _step(min) { return min < 20 ? 1 : min < 60 ? 5 : min < 600 ? 10 : 60 }

// The state after a look at the time at (s): done of total. rate: per second; minutes: what is told, −1 for nothing yet
function look(p, at, done, total) {
    if (!p.at) return Object.assign({}, p, { at: at, done: done })
    const dt = at - p.at
    if (dt <= 0 || done === p.done) return p                 // stands still: what was told stays, and the wait counts later
    if (dt > STALL) return Object.assign({}, p, { at: at, done: done })
    const now = Math.max(0, done - p.done) / dt
    const a = 1 - Math.exp(-dt / FAST), b = 1 - Math.exp(-dt / SLOW)
    const q = { at: at, done: done, age: p.age + dt, minutes: p.minutes,
                fast: p.fast + a * (now - p.fast), fastWeight: p.fastWeight + a * (1 - p.fastWeight),
                slow: p.slow + b * (now - p.slow), slowWeight: p.slowWeight + b * (1 - p.slowWeight) }
    const quick = q.fast / q.fastWeight, rate = rateOf(q)
    if (q.minutes < 0 && (q.age < AGE || Math.abs(quick - rate) > ALIKE * rate)) return q
    q.minutes = _hold(q.minutes, Math.max(0, total - done) / rate / 60)
    return q
}
function rateOf(p) { return p.slowWeight > 0 ? p.slow / p.slowWeight : 0 }

// The minutes to tell: those told already as long as they are near enough (_step: finer the nearer the end)
function _hold(told, min) {
    if (told === 0 && min < 1.5) return 0
    // Up only when it is well over: a slow moment isn't a slower copy, and a number that goes up and down says nothing
    if (told > 0 && min >= told && min - told < Math.max(2.5 * _step(min), 0.2 * told)) return told
    if (told > 0 && min >= 0.75 && min < told && told - min < 0.75 * _step(told)) return told
    if (min < 0.9) return 0
    const s = _step(min)
    return Math.max(1, Math.round(min / s) * s)
}

function words(minutes) {
    if (minutes < 0) return ""
    if (minutes === 0) return "under a minute left"
    if (minutes < 60) return minutes + " min left"
    if (minutes >= 48 * 60) return Math.round(minutes / 1440) + " days left"
    const m = minutes % 60
    return Math.floor(minutes / 60) + " h " + (m ? m + " min " : "") + "left"
}
// 83 554 files, 1 file
function files(n) { return String(n).replace(/\B(?=(\d{3})+$)/g, " ") + (n === 1 ? " file" : " files") }
