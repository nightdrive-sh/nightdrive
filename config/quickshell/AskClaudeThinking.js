.pragma library

// The lines beside Ask Claude's robot at the conversation's end while Claude thinks (AskClaudeWorking, #5555): the
// first shows first, then another every few seconds, never the same twice in a row. Always English, as the app is.
// While a tool runs, the robot says what the tool does instead (forTool), and while Claude writes its answer, TYPING.
// Each line may carry a mood, the robot's small motion while it shows (AskClaudeGlyph's moods, #5556, agreed on the
// demo docs/demos/ask-claude-robot); a line without one has the plain look about and blink.
// A tool of an area below (by its name, as AskClaudeTools' areas) is followed by its area's lines after its own, and
// the thinking after it mixes some in: themed lines with no extra call to a model (#5556).

var TYPING = "Typing response…"

// The thinking lines, by mood ("" the plain look)
var BY_MOOD = {
    "": ["Thinking…", "Working on it…", "Brewing…", "Shuffling the deck…", "Watching TV…", "Asking the rubber duck…"],
    antenna: ["Tuning the antenna…", "Warming up the circuits…", "Compiling thoughts…", "Parsing…", "Reticulating splines…",
              "Defragmenting…", "Resolving dependencies…", "Herding bits…", "Checking ones and zeroes…",
              "Running the numbers…", "Recalculating…"],
    ponder: ["Hmm…", "Umm…", "What if…", "Pondering…", "Considering…", "Weighing it up…", "Where was I…",
             "Oh, those memories…", "Chasing a thought…", "Sidetracking…"],
    squint: ["Squinting…", "Something feels off…", "Checking the details…", "Reading the docs…", "Consulting the manual…"],
    sleep: ["Dreaming…"],
    sweat: ["Working hard, hardly working…", "Bribing the compiler…", "Almost there…", "Untangling cables…"],
    idea: ["That might be fun…", "What a great idea…", "Connecting the dots…", "Putting it together…", "Jumping to conclusions…"]
}

// An area's lines and their moods, for its tools (a tool's name starts with the area's: mail_search)
var AREA_LINES = {
    home_assistant: [["Flipping switches…", "idea"], ["Talking to the house…", ""], ["Asking the sensors…", "antenna"],
                     ["Counting light bulbs…", "squint"], ["Checking the thermostat…", "squint"]],
    forge: [["Warming the nozzle…", "sweat"], ["Leveling the bed…", "squint"], ["Watching the layers…", "ponder"],
            ["Sniffing the PLA…", ""], ["Counting layers…", "antenna"]],
    mail: [["Licking stamps…", ""], ["Sorting the post…", "squint"], ["Steaming open envelopes…", "sweat"],
           ["Reading the fine print…", "squint"], ["Waiting for the mailman…", "sleep"]],
    deck: [["Flipping through records…", ""], ["Dusting off vinyl…", "sweat"], ["Humming along…", "sleep"],
           ["Reading the liner notes…", "squint"], ["Dropping the needle…", "idea"]],
    calendar: [["Checking the calendar…", "squint"], ["Counting the days…", "antenna"], ["Looking for a free slot…", "ponder"],
               ["Moving things around…", "sweat"], ["Flipping pages…", ""]]
}
// Tools of an area named otherwise: Home's devices and layout are Home Assistant's
var AREA_ALIASES = { home: "home_assistant" }

// --- Tunables ---
var AREA_SHARE = 0.4    // after a tool of an area, the share of the thinking's lines from its area

var LINES = []
var MOOD = {}
for (var m in BY_MOOD) for (var i = 0; i < BY_MOOD[m].length; i++) { LINES.push(BY_MOOD[m][i]); MOOD[BY_MOOD[m][i]] = m }
for (var a in AREA_LINES) for (var j = 0; j < AREA_LINES[a].length; j++) MOOD[AREA_LINES[a][j][0]] = AREA_LINES[a][j][1]

// A line's mood ("" the plain look)
function moodOf(line) {
    return MOOD[line] || ""
}

// A tool's area with lines of its own ("" none), by its name (mcp__nightdrive__mail_search)
function areaOf(name) {
    var tool = String(name || "").replace(/^mcp__.+?__/, "")
    var best = ""
    for (var k in AREA_LINES) if (tool.indexOf(k + "_") === 0 && k.length > best.length) best = k
    if (best === "") for (var x in AREA_ALIASES) if (tool.indexOf(x + "_") === 0) best = AREA_ALIASES[x]
    return best
}

// One of list's lines other than current, at random; random() is Math.random's shape, for the tests
function another(list, current, random) {
    var left = list.filter(function (l) { return l !== current })
    if (left.length === 0) return current
    return left[Math.floor((random || Math.random)() * left.length)]
}

function areaLines(area) {
    return (AREA_LINES[area] || []).map(function (l) { return l[0] })
}

// The next thinking line: now and then one of the last tool's area (area, "" none), else any
function next(current, area, random) {
    var r = random || Math.random
    if (area && AREA_LINES[area] && r() < AREA_SHARE) return another(areaLines(area), current, r)
    return another(LINES, current, r)
}

// While a tool of area runs, after its own line: another of the area's
function nextForTool(current, area, random) {
    return another(areaLines(area), current, random)
}

// A running step's line ("Searching mail: Mikko") as the robot says it: what it does, without the detail
function forTool(step) {
    var label = String(step || "").split(": ")[0].trim()
    return label === "" ? LINES[0] : label.replace(/[.…]+$/, "") + "…"
}
