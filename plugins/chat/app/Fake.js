.pragma library
// Chat's made-up world (#5147): channels, people and what was said, all invented, to click through before there is a
// real connection. No nickname or conversation here is a real person's or a real channel's. FakeChat.qml serves it
// through the same small interface the real connection will (#5149). "{me}" in a line is the user's nickname.
//
// A message: [minutes ago, from, text] or [minutes ago, from, kind] with kind "+" (joined) or "-" (left); "*" before a
// text is an action (/me).

// The networks there are, by the name shown small where it matters
const NETWORKS = { libera: "Libera", ircnet: "IRCnet", oftc: "OFTC", hackint: "hackint", rizon: "Rizon" }
// What each is, in Find a channel › Other networks (#5197): networks.json's lines
const ABOUT = {
    libera: "The biggest: free software projects, Fedora and Nightdrive among them",
    ircnet: "One of the first networks, strong in Finland and Europe",
    oftc: "Free software projects: Debian, Tor and others",
    hackint: "Hackers and makers, many around the Chaos Computer Club",
    rizon: "Anime, games and chat, with many fan groups"
}

// The channels the user can be on, with their history. read: how many of the lines the user has seen; ops: the
// channel's operators (#5202), here or away ({me}: the user runs #kahvila, for the operator's menus, #5205); voices:
// its voiced. The lines' times give the people panel's (Talking now, 5 min).
const CHANNELS = [
    { network: "libera", name: "#nightdrive", topic: "Nightdrive, a desktop for Fedora · questions welcome, be kind",
      people: 142, read: 22, here: ["otso", "mirkku", "pixelbard", "tundra", "nova_", "quill", "sprocket", "birchwood",
      "hazel", "juniper_k", "ChanServ"], away: ["ferrous", "moss", "lumi"], ops: ["ChanServ", "otso"], lines: [
        [1450, "pixelbard", "morning all"],
        [1448, "tundra", "o/"],
        [1440, "pixelbard", "is there a way to have the top bar only on one screen?"],
        [1438, "pixelbard", "the second one is a drawing tablet and the bar just gets in the way"],
        [1431, "otso", "Settings › Displays, pick the screen, Top bar off"],
        [1430, "otso", "or ask the launcher for \"bar\""],
        [1426, "pixelbard", "oh nice, that was quick. thanks!"],
        [1400, "lumi", "+"], [1399, "moss", "+"], [1390, "kettle", "-"],
        [1385, "lumi", "has anyone tried the new Notes on a laptop with a small screen?"],
        [1380, "mirkku", "yes, at 720 it turns into one pane at a time, works fine"],
        [1379, "mirkku", "the list, then the note, Esc back"],
        [1300, "lumi", "-"],
        [240, "sprocket", "+"], [238, "nova_", "+"],
        [235, "sprocket", "anyone running it on an arm laptop?"],
        [233, "tundra", "I am. Everything works, games through the emulation layer even"],
        [232, "tundra", "battery is the best I've had"],
        [230, "sprocket", "ok that settles it"],
        [190, "hazel", "screenshots of my setup if anyone wants ideas: https://example.org/hazel/desk.png"],
        [188, "quill", "that wallpaper 👌"],
        [120, "birchwood", "+"],
        [96, "nova_", "{me}: you asked about the dock last week, it's in Settings › Behaviour now"],
        [95, "nova_", "took me a while to find it too"],
        [80, "juniper_k", "+"], [79, "ferrous", "-"],
        [62, "otso", "* is reading the release notes"],
        [41, "quill", "does Deck play from a network share?"],
        [40, "otso", "it does, point it at the folder in Settings"],
        [39, "otso", "it reads the tags once and keeps them, so the first time takes a moment"],
        [12, "mirkku", "new docs page about keys: https://nightdrive.sh/docs/app-keys"],
        [11, "mirkku", "the same keys in every app, j k and friends"],
        [3, "juniper_k", "{me} are you on the dev channel? the new Chat is there to try"]] },
    { network: "ircnet", name: "#kahvila", topic: "kahvia, kissoja ja kaikkea muuta",
      people: 9, read: 12, here: ["{me}", "vallu", "kettle", "hazel", "moss", "lumi"], away: ["otso"], ops: ["{me}", "vallu"],
      voices: ["kettle"], lines: [
        [2900, "vallu", "huomenta"],
        [2890, "kettle", "huomenta! lunta tuli yöllä 20 senttiä"],
        [2889, "kettle", "kissa ei suostu menemään ulos"],
        [2880, "hazel", "fiksu kissa"],
        [1500, "moss", "+"],
        [1490, "moss", "kuka lähtee lauantaina hiihtämään?"],
        [1485, "vallu", "minä, jos on pakkasta alle kymmenen"],
        [1484, "lumi", "mä tuun jos joku lainaa sauvat"],
        [1480, "moss", "on mulla ylimääräiset"],
        [1470, "kettle", "* keittää uutta kahvia"],
        [1200, "otso", "-"],
        [200, "vallu", "kahvila aukes taas tuossa kulmalla, käykää"],
        [150, "hazel", "käytiin eilen, korvapuustit oli hyviä"],
        [148, "hazel", "isoja kuin lautaset"],
        [60, "lumi", "lauantai on vieläkin voimassa?"],
        [55, "moss", "on, kymmeneltä parkkipaikalla"]] },
    { network: "libera", name: "#linux", topic: "General Linux help · say what you tried · no pasting into the channel",
      people: 2104, read: 14, here: ["tundra", "quill", "ferrous", "sprocket", "kettle"], away: [], lines: [
        [300, "ferrous", "my wifi drops every time the laptop wakes up"],
        [298, "ferrous", "fedora, intel card"],
        [290, "tundra", "does it come back if you toggle it?"],
        [289, "ferrous", "yes"],
        [285, "tundra", "then try turning off power saving for it, there's a line in NetworkManager's config"],
        [200, "kettle", "+"],
        [180, "quill", "what's a good tool to see what fills my disk?"],
        [178, "sprocket", "ncdu in a terminal, or whatever your desktop has"],
        [170, "kettle", "-"],
        [90, "ferrous", "power saving off did it, thanks tundra"],
        [88, "tundra", "👍"],
        [30, "quill", "+"],
        [20, "sprocket", "anyone know why my clock drifts by a minute a week?"],
        [18, "quill", "is time sync on?"],
        [17, "sprocket", "it says active"],
        [9, "quill", "check that it actually reaches a server, it may be blocked"],
        [8, "sprocket", "oh. the office network blocks it"],
        [6, "sprocket", "that's it"],
        [4, "quill", "{me}: didn't you have the same clock thing on your laptop?"]] },
    { network: "ircnet", name: "#linux", topic: "Linux suomeksi",
      people: 61, read: 6, here: ["vallu", "moss"], away: [], lines: [
        [800, "vallu", "toimiiko kellään tulostin uusimman päivityksen jälkeen?"],
        [790, "moss", "toimii, mutta piti asentaa ajuri uudestaan"],
        [785, "vallu", "selvä, kokeilen"],
        [500, "vallu", "toimii taas"],
        [120, "moss", "näyttökortin tuuletin huutaa koko ajan, onko vinkkejä?"],
        [118, "vallu", "katso ensin mikä ohjelma pitää sitä töissä"],
        [70, "moss", "selain. tietysti selain"]] },
    { network: "oftc", name: "#retro-computing", topic: "Old machines, new life · show what you fixed",
      people: 318, read: 9, here: ["birchwood", "pixelbard", "juniper_k"], away: ["nova_"], lines: [
        [4400, "birchwood", "got the old portable to boot again"],
        [4398, "birchwood", "the capacitors were the problem, as always"],
        [4300, "pixelbard", "pictures or it didn't happen"],
        [4290, "birchwood", "https://example.org/birchwood/portable.jpg"],
        [4280, "juniper_k", "that keyboard is beautiful"],
        [1600, "nova_", "-"],
        [1500, "pixelbard", "does anyone have a spare floppy drive belt?"],
        [1490, "juniper_k", "rubber bands from a hobby shop work, cut to size"],
        [1480, "pixelbard", "worth a try"],
        [300, "birchwood", "next up: a terminal from the eighties, green screen"],
        [299, "birchwood", "it smells like an old library"]] },
    { network: "libera", name: "#photography", topic: "Share, ask, critique kindly",
      people: 487, read: 4, here: ["hazel", "quill"], away: [], lines: [
        [700, "hazel", "frost this morning, went out before work"],
        [699, "hazel", "https://example.org/hazel/frost.jpg"],
        [690, "quill", "the light on the left is lovely"],
        [680, "hazel", "thanks, it lasted maybe two minutes"]] }
]

// Who the people are, for the conversation with one person. here: on now, so a message reaches them.
const PEOPLE = {
    otso: { network: "libera", here: true },
    mirkku: { network: "libera", here: true },
    lumi: { network: "libera", here: false },
    nova_: { network: "libera", here: true },
    vallu: { network: "ircnet", here: true },
    ChanServ: { network: "libera", here: true }
}

// What some say of themselves (IRC's realname, #5220), lower-case nicks: the rest left theirs as their name
const REALNAMES = {
    otso: "Otso, builds keyboards in Tampere",
    hazel: "Hazel · photos, mostly frost",
    quill: "writes, slowly",
    vallu: "Valtteri K.",
    lumi: "Lumi (she/her)"
}

// Conversations with one person, as they would be after a while: who, and what was said
const CONVERSATIONS = [
    { network: "libera", nick: "otso", read: 9, lines: [
        [1420, "otso", "hey {me}, saw your question in the channel yesterday"],
        [1419, "otso", "the bar thing is easier from the launcher, just type bar"],
        [1410, "{me}", "oh that's handy, thanks"],
        [1409, "{me}", "still learning where everything is"],
        [1400, "otso", "everyone is :)"],
        [70, "{me}", "are you coming to the meetup on friday?"],
        [64, "otso", "probably! depends on the trains"],
        [63, "otso", "will tell you tomorrow"],
        [62, "{me}", "👍"],
        [4, "otso", "trains look ok, I'll be there"],
        [3, "otso", "bring the laptop, I want to see your setup"],
        // The user's own link, to see it on their own bubble (#5666)
        [2, "{me}", "I will! the notes for it are here: https://example.org/aurora/meetup"]] },
    { network: "libera", nick: "lumi", read: 3, lines: [
        [2000, "lumi", "hi! are you the one who made the wallpaper pack?"],
        [1990, "{me}", "not me, I think it was hazel"],
        [1985, "lumi", "ah ok, thanks!"]] },
    // A service's reply comes a line each, blank lines between: one bubble (#5192)
    { network: "libera", nick: "ChanServ", read: 9, lines: [
        [31, "{me}", "REGISTER #aurora-desk"],
        [30, "ChanServ", "#aurora-desk is now registered to {me}."],
        [30, "ChanServ", ""],
        [30, "ChanServ", "Please read the channel guidelines on the network's website before you invite people."],
        [30, "ChanServ", ""],
        [30, "ChanServ", "New channels are secret (+s). To list it, use: /MODE #aurora-desk -s"],
        [30, "ChanServ", ""],
        [29, "{me}", "thanks!"]] }
]

// The first message of a new private conversation, a little after the first start: shows how one comes in
const FIRST_DM = { network: "libera", nick: "otso", text: "hey {me}, welcome! ask anything, people here are friendly" }

// What the channel search finds: the networks' bigger channels, all made up, with their number of people
const DIRECTORY = [
    { network: "libera", name: "#nightdrive", people: 142, topic: "Nightdrive, a desktop for Fedora · questions welcome, be kind" },
    { network: "libera", name: "#linux", people: 2104, topic: "General Linux help · say what you tried · no pasting into the channel" },
    { network: "libera", name: "#python-help", people: 1620, topic: "Ask your Python question, with what you tried" },
    { network: "libera", name: "#fedora-help", people: 980, topic: "Help with Fedora · be patient, someone will answer" },
    { network: "oftc", name: "#retro-computing", people: 318, topic: "Old machines, new life · show what you fixed" },
    { network: "libera", name: "#photography", people: 487, topic: "Share, ask, critique kindly" },
    { network: "libera", name: "#music-making", people: 402, topic: "Synths, DAWs, songs in progress" },
    { network: "ircnet", name: "#linux", people: 61, topic: "Linux suomeksi" },
    { network: "ircnet", name: "#kahvila", people: 9, topic: "kahvia, kissoja ja kaikkea muuta" },
    { network: "ircnet", name: "#suomi", people: 233, topic: "Yleistä keskustelua suomeksi" },
    { network: "ircnet", name: "#helsinki", people: 120, topic: "Helsingin seutu: tapahtumat, vinkit, kysymykset" },
    { network: "oftc", name: "#keyboards", people: 260, topic: "Mechanical keyboards, layouts, switches" },
    { network: "oftc", name: "#3d-printing", people: 210, topic: "Printers, slicers, failed prints we learn from" },
    { network: "libera", name: "#gamedev", people: 750, topic: "Making games: engines, art, sound, finishing things" },
    { network: "libera", name: "#cooking", people: 145, topic: "What's for dinner · recipes and questions" },
    { network: "libera", name: "#running", people: 88, topic: "Runs, races, shoes, sore knees" },
    { network: "oftc", name: "#home-automation", people: 190, topic: "Lights, sensors and the scripts behind them" },
    { network: "libera", name: "#writers", people: 133, topic: "Writing, editing, finishing · no critique unless asked" }
]

// The first start's places to begin: Nightdrive's own channel picked, the rest offered
const SUGGESTED = [
    { network: "libera", name: "#nightdrive", picked: true, why: "Nightdrive's own: questions, ideas, people who use it" },
    { network: "libera", name: "#linux", picked: false, why: "Help with Linux, for any question" },
    { network: "oftc", name: "#retro-computing", picked: false, why: "Old computers brought back to life" },
    { network: "libera", name: "#photography", picked: false, why: "Pictures, and how they were taken" },
    { network: "ircnet", name: "#kahvila", picked: false, why: "Coffee and chat, in Finnish" }
]

// Replies to what the user writes to someone here, so a conversation can be tried
const REPLIES = ["sounds good", "haha yes", "oh, tell me more", "ok! later then", "👍", "I'll check and get back to you"]
