.pragma library

// The lines beside Ask Claude's robot at the conversation's end while Claude thinks (AskClaudeWorking, #5555): the
// first shows first, then another every few seconds, never the same twice in a row. Always English, as the app is.
// While a tool runs, the robot says what the tool does instead (forTool), and while Claude writes its answer, TYPING.

var TYPING = "Typing response…"

var LINES = [
    // Plain
    "Thinking…", "Working on it…", "Pondering…", "Considering…", "Weighing it up…", "Connecting the dots…",
    "Putting it together…", "Checking the details…", "Almost there…",
    // Technical
    "Compiling thoughts…", "Parsing…", "Reticulating splines…", "Consulting the manual…", "Reading the docs…",
    "Resolving dependencies…", "Warming up the circuits…", "Defragmenting…", "Recalculating…", "Running the numbers…",
    // Fun
    "Herding bits…", "Untangling cables…", "Asking the rubber duck…", "Brewing…", "Squinting…", "Bribing the compiler…",
    "Shuffling the deck…", "Tuning the antenna…", "Chasing a thought…", "Checking ones and zeroes…", "Dreaming…",
    "What if…", "That might be fun…", "What a great idea…", "Something feels off…", "Sidetracking…", "Umm…", "Hmm…",
    "Jumping to conclusions…", "Watching TV…", "Where was I…", "Working hard, hardly working…", "Oh, those memories…"
]

// Another line than the one showing (its index), at random; random() is Math.random's shape, for the tests
function next(current, random) {
    if (LINES.length < 2) return 0
    var i = Math.floor((random || Math.random)() * (LINES.length - 1))
    return i >= current ? i + 1 : i
}

// A running step's line ("Searching mail: Mikko") as the robot says it: what it does, without the detail
function forTool(step) {
    var label = String(step || "").split(": ")[0].trim()
    return label === "" ? LINES[0] : label.replace(/[.…]+$/, "") + "…"
}
