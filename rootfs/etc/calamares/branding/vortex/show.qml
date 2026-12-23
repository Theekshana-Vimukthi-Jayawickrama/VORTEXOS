import QtQuick 2.0

Rectangle {
    property int step: 0
    property var lines: [
        "Copying Vortex OS to your disk.\nThis takes a few minutes.",
        "Gaming Mode turns on by itself when a game starts.",
        "Open Software after the restart to add Steam, Heroic and more.",
        "Windows stays in the boot menu if you installed next to it.",
        "Made a change you regret? Recovery takes the system back."
    ]
    function onActivate() { timer.running = true }
    function onLeave() { timer.running = false }
    color: "#0C1626"
    Image { anchors.fill: parent; source: "welcome.png"; fillMode: Image.PreserveAspectCrop; opacity: 0.85 }
    Text {
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 36 }
        text: lines[step]; color: "#F1F6FF"; font.pixelSize: 21; wrapMode: Text.WordWrap
    }
    Timer { id: timer; interval: 9000; repeat: true; running: true; onTriggered: step = (step + 1) % lines.length }
}
