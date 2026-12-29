import QtQuick
import qs

// Something needs the user there: tone "warn" or "bad", none with ""
Rectangle {
    required property QtObject c
    property string tone: ""
    visible: tone !== ""
    width: 7; height: 7; radius: 3.5
    color: tone === "bad" ? c.danger : Theme.caution
}
