.pragma library
// A web app's window class starts with its browser's name (chrome-app.slack.com__client-Default, brave-…, msedge-…,
// vivaldi-…), and a web app moved to another browser (hypr/scripts/webapp-browser) keeps its old window until it is
// closed: classes are compared with that name made chrome's. Any other class only in lower case.
function plain(cls) {
    return (cls || "").toLowerCase().replace(/^(brave|msedge|vivaldi)-(?=.*-default$)/, "chrome-")
}
