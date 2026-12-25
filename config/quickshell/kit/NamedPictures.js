.pragma library

// The pictures a text of Claude's names by their paths (#3893): "before and after: /tmp/n3890/before-crop.png and
// after-crop.png". A bare name after a path is read in that path's folder. One rule for the desktop's threads
// (AppFileRefs) and Companion's (#6024): its page has this file as it is (config/companion/lib/sharedjs.py), and its
// server, which must find the paths itself before it reads a file, takes NAMED from this line and does find()'s few
// steps in Python (config/companion/lib/namedpics.py). So NAMED stays on one line, in what both languages' regular
// expressions share; namedpics_test.py runs the same texts through both.

// A full path (/tmp/…, ~/…, /home/…), or a bare file name with an extension after one has been seen
const NAMED = /(^|[\s(`'"“])((?:~|\/)[^\s`'"”),;]*\/[^\s`'"”),;]+\.(?:png|jpe?g|gif|webp|svg|bmp))|(^|[\s(`'"“])([A-Za-z0-9_][A-Za-z0-9_.-]*\.(?:png|jpe?g|gif|webp|svg|bmp))(?=[\s`'"”),.;:]|$)/g

// [{path, name}], each path once; home: what a leading ~ stands for ("~" keeps it as written)
function find(text, home) {
    const out = [], seen = {}
    let dir = ""
    let m
    NAMED.lastIndex = 0
    while ((m = NAMED.exec(text || "")) !== null) {
        let path = m[2] || ""
        if (path) {
            if (path.startsWith("~/")) path = home + path.slice(1)
            dir = path.slice(0, path.lastIndexOf("/"))
        } else if (dir && m[4]) path = dir + "/" + m[4]
        if (!path || seen[path]) continue
        seen[path] = true
        out.push({ path: path, name: path.slice(path.lastIndexOf("/") + 1) })
    }
    return out
}
