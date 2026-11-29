import QtQuick
import QtQuick.Window
import QtQuick.Controls
import QtQuick.Layouts

Window {
    id: composerWindow
    objectName: "composerWindow"
    visible: true
    width: 1060
    height: 116
    color: "transparent"
    flags: Qt.Window | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint

    Shortcut {
        sequence: "Escape"
        onActivated: sceneController.clearSelection()
    }
    Shortcut {
        sequence: StandardKey.Undo
        onActivated: sceneController.undo()
    }
    Shortcut {
        sequence: StandardKey.Redo
        onActivated: sceneController.redo()
    }

    Rectangle {
        id: composerCard
        anchors.fill: parent
        radius: 14
        color: "#EB0F172A"
        TapHandler { onTapped: composerWindow.requestActivate() }
        border.color: "#334155"
        border.width: 1

        ColumnLayout {
            anchors.fill: parent
            anchors.margins: 12
            spacing: 8

            RowLayout {
                Layout.fillWidth: true
                spacing: 6

                Toolbar {}

                TextField {
                    id: commandInput
                    Layout.fillWidth: true
                    implicitHeight: 34
                    placeholderText: "Type 'select', 'rect', 'ellipse', 'line', 'arrow', 'draw', 'undo', 'redo'..."
                    placeholderTextColor: "#64748B"
                    color: "#F8FAFC"
                    font.pixelSize: 12
                    selectByMouse: true

                    background: Rectangle {
                        radius: 8
                        color: "#1E293B"
                        border.color: commandInput.activeFocus ? "#38BDF8" : "#334155"
                        border.width: 1
                    }

                    onAccepted: {
                        sceneController.submitComposerText(text)
                        text = ""
                    }
                }

                Button {
                    text: "Undo"
                    implicitHeight: 34
                    enabled: appState.canUndo
                    onClicked: sceneController.undo()
                    background: Rectangle {
                        radius: 8
                        color: parent.enabled ? "#334155" : "#1E293B"
                    }
                    contentItem: Text {
                        text: parent.text
                        color: parent.enabled ? "#F8FAFC" : "#475569"
                        font.pixelSize: 12
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                        leftPadding: 7
                        rightPadding: 7
                    }
                }

                Button {
                    text: "Redo"
                    implicitHeight: 34
                    enabled: appState.canRedo
                    onClicked: sceneController.redo()
                    background: Rectangle {
                        radius: 8
                        color: parent.enabled ? "#334155" : "#1E293B"
                    }
                    contentItem: Text {
                        text: parent.text
                        color: parent.enabled ? "#F8FAFC" : "#475569"
                        font.pixelSize: 12
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                        leftPadding: 7
                        rightPadding: 7
                    }
                }

                Button {
                    text: "Delete"
                    implicitHeight: 34
                    enabled: appState.selectedNodeId !== ""
                    onClicked: sceneController.deleteSelected()
                    background: Rectangle {
                        radius: 8
                        color: parent.enabled ? "#334155" : "#1E293B"
                    }
                    contentItem: Text {
                        text: parent.text
                        color: parent.enabled ? "#F8FAFC" : "#475569"
                        font.pixelSize: 12
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                        leftPadding: 7
                        rightPadding: 7
                    }
                }

                Button {
                    text: "Quit"
                    implicitHeight: 34
                    onClicked: sceneController.quitApp()
                    background: Rectangle {
                        radius: 8
                        color: parent.down ? "#991B1B" : "#7F1D1D"
                    }
                    contentItem: Text {
                        text: parent.text
                        color: "#FEE2E2"
                        font.pixelSize: 12
                        font.weight: Font.Medium
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                        leftPadding: 7
                        rightPadding: 7
                    }
                }
            }

            RowLayout {
                Layout.fillWidth: true
                spacing: 12

                Text {
                    Layout.fillWidth: true
                    text: appState.statusMessage
                    color: "#CBD5E1"
                    font.pixelSize: 11
                    elide: Text.ElideRight
                }

                Text {
                    text: "Selected: " + appState.selectedNodeLabel
                    color: appState.selectedNodeId !== "" ? "#FACC15" : "#94A3B8"
                    font.pixelSize: 11
                    font.weight: Font.DemiBold
                }

                Text {
                    text: appState.monitorSummary
                    color: "#94A3B8"
                    font.pixelSize: 11
                }

                Text {
                    text: appState.perfSummary + " · " + appState.graphicsBackend
                    color: "#64748B"
                    font.pixelSize: 11
                }
            }
        }
    }
}

