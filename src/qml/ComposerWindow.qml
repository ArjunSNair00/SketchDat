import QtQuick
import QtQuick.Window
import QtQuick.Controls
import QtQuick.Layouts

Window {
    id: composerWindow
    objectName: "composerWindow"
    visible: true
    width: 1160
    property int extraBannerCount: (appState.clarificationPrompt !== "" ? 1 : 0) + (appState.recoveryAvailable ? 1 : 0) + (appState.unsavedPrompt !== "" ? 1 : 0)
    property int _prevExtraBanners: 0
    height: 112 + extraBannerCount * 38
    onExtraBannerCountChanged: {
        var delta = extraBannerCount - _prevExtraBanners
        if (delta !== 0) {
            composerWindow.y = Math.max(0, composerWindow.y - delta * 38)
            _prevExtraBanners = extraBannerCount
        }
    }
    onClosing: function(close) {
        if (sceneController.canCloseNow()) {
            return
        }
        close.accepted = false
        sceneController.requestQuit()
    }
    minimumWidth: 760
    minimumHeight: 96
    maximumWidth: 1600
    maximumHeight: 320
    color: "transparent"
    flags: Qt.Window | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint

    Shortcut { sequence: "Escape"; onActivated: sceneController.handleEscape() }
    Shortcut { sequence: "1"; enabled: !commandInput.activeFocus; onActivated: overlayManager.selectTool("select") }
    Shortcut { sequence: "2"; enabled: !commandInput.activeFocus; onActivated: overlayManager.setLassoSelectMode(!appState.lassoSelectMode) }
    Shortcut { sequence: "3"; enabled: !commandInput.activeFocus; onActivated: overlayManager.selectTool("rectangle") }
    Shortcut { sequence: "4"; enabled: !commandInput.activeFocus; onActivated: overlayManager.selectTool("ellipse") }
    Shortcut { sequence: "5"; enabled: !commandInput.activeFocus; onActivated: overlayManager.selectTool("line") }
    Shortcut { sequence: "6"; enabled: !commandInput.activeFocus; onActivated: overlayManager.selectTool("arrow") }
    Shortcut { sequence: "7"; enabled: !commandInput.activeFocus; onActivated: overlayManager.selectTool("dotted") }
    Shortcut { sequence: "8"; enabled: !commandInput.activeFocus; onActivated: overlayManager.selectTool("freehand") }
    Shortcut { sequence: "9"; enabled: !commandInput.activeFocus; onActivated: overlayManager.selectTool("passthrough") }
    Shortcut { sequence: StandardKey.Undo; onActivated: sceneController.undo() }
    Shortcut { sequence: "Ctrl+Shift+Z"; onActivated: sceneController.redo() }
    Shortcut { sequence: "Ctrl+Y"; onActivated: sceneController.arrangeToGrid() }
    Shortcut { sequence: StandardKey.Cut; enabled: !commandInput.activeFocus; onActivated: sceneController.cutSelected() }
    Shortcut { sequence: StandardKey.Delete; enabled: !commandInput.activeFocus; onActivated: sceneController.deleteSelected() }
    Shortcut { sequence: StandardKey.Copy; enabled: !commandInput.activeFocus; onActivated: sceneController.copySelected() }
    Shortcut { sequence: StandardKey.Paste; enabled: !commandInput.activeFocus; onActivated: sceneController.pasteClipboard() }
    Shortcut { sequence: "Ctrl+D"; onActivated: sceneController.duplicateSelected() }
    Shortcut { sequence: "Ctrl+E"; onActivated: sceneController.connectSelected(true) }
    Shortcut { sequence: "Ctrl+Shift+E"; onActivated: sceneController.connectSelected(false) }
    Shortcut { sequence: StandardKey.New; onActivated: sceneController.newProject() }
    Shortcut { sequence: StandardKey.Open; onActivated: sceneController.openProjectDialog() }
    Shortcut { sequence: StandardKey.Save; onActivated: sceneController.saveProject() }
    Shortcut { sequence: StandardKey.SaveAs; onActivated: sceneController.saveProjectAsDialog() }

    function actionSvg(body) {
        return 'data:image/svg+xml;utf8,<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="rgb(241,245,249)" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">' + body + '</svg>'
    }

    Rectangle {
        id: composerCard
        anchors.fill: parent
        radius: 13
        color: "#F00B1220"
        TapHandler { onTapped: composerWindow.requestActivate() }
        border.color: "#2B374B"
        border.width: 1

        RowLayout {
            anchors.fill: parent
            anchors.margins: 10
            spacing: 8

            // Left drag grip handle to move the composer/toolbar anywhere on screen
            Rectangle {
                id: dragHandle
                Layout.preferredWidth: 16
                Layout.fillHeight: true
                radius: 6
                color: dragMouse.containsMouse ? "#1E293B" : "transparent"

                Image {
                    anchors.centerIn: parent
                    width: 12
                    height: 22
                    source: 'data:image/svg+xml;utf8,<svg xmlns="http://www.w3.org/2000/svg" width="12" height="22" viewBox="0 0 12 22" fill="rgb(100,116,139)"><circle cx="3" cy="5" r="1.4"/><circle cx="9" cy="5" r="1.4"/><circle cx="3" cy="11" r="1.4"/><circle cx="9" cy="11" r="1.4"/><circle cx="3" cy="17" r="1.4"/><circle cx="9" cy="17" r="1.4"/></svg>'
                    sourceSize.width: 12
                    sourceSize.height: 22
                }

                MouseArea {
                    id: dragMouse
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.SizeAllCursor
                    onPressed: composerWindow.startSystemMove()
                }
                ToolTip.visible: dragMouse.containsMouse
                ToolTip.delay: 250
                ToolTip.text: "Drag to Move Toolbar"
            }

            ColumnLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                spacing: 7

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 6

                    ActionIconButton {
                        id: fileMenuBtn
                        iconSvg: composerWindow.actionSvg('<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/>')
                        tipText: "Project File (New / Open / Save)"
                        onClicked: fileMenu.open()

                        Menu {
                            id: fileMenu
                            y: -implicitHeight - 6
                            MenuItem { text: "New Project (Ctrl+N)"; onTriggered: sceneController.newProject() }
                            MenuItem { text: "Open Project... (Ctrl+O)"; onTriggered: sceneController.openProjectDialog() }
                            MenuItem { text: "Save (Ctrl+S)"; onTriggered: sceneController.saveProject() }
                            MenuItem { text: "Save As... (Ctrl+Shift+S)"; onTriggered: sceneController.saveProjectAsDialog() }
                            MenuSeparator {}
                            Menu {
                                title: "Recent Projects"
                                enabled: appState.recentProjects.length > 0
                                Instantiator {
                                    model: appState.recentProjects
                                    delegate: MenuItem {
                                        text: modelData
                                        onTriggered: sceneController.openProject(modelData)
                                    }
                                    onObjectAdded: function(index, object) { parent.insertItem(index, object) }
                                    onObjectRemoved: function(index, object) { parent.removeItem(object) }
                                }
                            }
                        }
                    }

                    Toolbar {}

                    component ActionIconButton: Button {
                        property string iconSvg: ""
                        property string tipText: ""
                        property string bgNormal: "#1E293B"
                        property string bgHover: "#334155"

                        implicitWidth: 28
                        implicitHeight: 32
                        Layout.preferredWidth: 28
                        Layout.preferredHeight: 32
                        flat: true
                        hoverEnabled: true
                        scale: pressed && enabled ? 0.93 : 1.0

                        ToolTip.visible: hovered && tipText !== ""
                        ToolTip.delay: 250
                        ToolTip.text: tipText

                        background: Rectangle {
                            radius: 7
                            color: !parent.enabled
                                ? "#141C2B"
                                : (parent.pressed ? "#1E293B" : (parent.hovered ? parent.bgHover : parent.bgNormal))
                            border.color: parent.hovered && parent.enabled ? "#475569" : "#2B374B"
                            border.width: 1
                        }
                        contentItem: Item {
                            Image {
                                anchors.centerIn: parent
                                width: 14
                                height: 14
                                source: parent.parent.iconSvg
                                sourceSize.width: 16
                                sourceSize.height: 16
                                opacity: parent.parent.enabled ? 1.0 : 0.28
                            }
                        }
                    }

                    Rectangle {
                        Layout.fillWidth: true
                        Layout.minimumWidth: 240
                        implicitHeight: 34
                        radius: 8
                        color: "#161E2E"
                        border.color: commandInput.activeFocus ? "#38BDF8" : "#2B374B"
                        border.width: 1

                        RowLayout {
                            anchors.fill: parent
                            anchors.leftMargin: 6
                            anchors.rightMargin: 3
                            spacing: 4

                            TextField {
                                id: commandInput
                                Layout.fillWidth: true
                                implicitHeight: 30
                                placeholderText: "Command (e.g. 'draw a blue box', 'move it right', 'undo')..."
                                placeholderTextColor: "#64748B"
                                color: "#F8FAFC"
                                font.pixelSize: 12
                                selectByMouse: true
                                background: Item {}

                                onAccepted: {
                                    sceneController.submitComposerText(text)
                                    text = ""
                                }
                            }

                            ActionIconButton {
                                implicitWidth: 28
                                implicitHeight: 28
                                Layout.preferredWidth: 28
                                Layout.preferredHeight: 28
                                iconSvg: composerWindow.actionSvg('<polyline points="9 10 4 15 9 20"/><path d="M20 4v7a4 4 0 0 1-4 4H4"/>')
                                tipText: "Submit Command (Enter)"
                                bgNormal: "#0284C7"
                                bgHover: "#0369A1"
                                onClicked: {
                                    sceneController.submitComposerText(commandInput.text)
                                    commandInput.text = ""
                                }
                            }
                        }
                    }

                    ActionIconButton {
                        enabled: appState.canUndo
                        iconSvg: composerWindow.actionSvg('<path d="M3 7v6h6"/><path d="M21 17a9 9 0 0 0-9-9 9 9 0 0 0-6 2.3L3 13"/>')
                        tipText: "Undo (Ctrl+Z)"
                        onClicked: sceneController.undo()
                    }

                    ActionIconButton {
                        enabled: appState.canRedo
                        iconSvg: composerWindow.actionSvg('<path d="M21 7v6h-6"/><path d="M3 17a9 9 0 0 1 9-9 9 9 0 0 1 6 2.3l3 2.7"/>')
                        tipText: "Redo (Ctrl+Shift+Z)"
                        onClicked: sceneController.redo()
                    }

                    ActionIconButton {
                        enabled: appState.hasSelection
                        iconSvg: composerWindow.actionSvg('<polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/><path d="M10 11v6"/><path d="M14 11v6"/>')
                        tipText: "Delete Selected (Del)"
                        onClicked: sceneController.deleteSelected()
                    }

                    ActionIconButton {
                        iconSvg: composerWindow.actionSvg('<path d="M3 6h18"/><path d="M8 6V4h8v2"/><path d="M19 6l-2 14H7L5 6"/><line x1="9" y1="11" x2="15" y2="17"/><line x1="15" y1="11" x2="9" y2="17"/>')
                        tipText: "Clear All Shapes"
                        bgNormal: "#334155"
                        bgHover: "#475569"
                        onClicked: sceneController.clearAll()
                    }



                    ActionIconButton {
                        visible: appState.isAnimating
                        iconSvg: composerWindow.actionSvg('<polygon points="5 4 15 12 5 20 5 4"/><line x1="19" y1="5" x2="19" y2="19"/>')
                        tipText: "Skip Running Animations"
                        bgNormal: "#0369A1"
                        bgHover: "#0284C7"
                        onClicked: sceneController.skipAnimations()
                    }

                    ActionIconButton {
                        iconSvg: appState.soundEnabled
                            ? composerWindow.actionSvg('<polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"/><path d="M15.54 8.46a5 5 0 0 1 0 7.07"/>')
                            : composerWindow.actionSvg('<polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"/><line x1="23" y1="9" x2="17" y2="15"/><line x1="17" y1="9" x2="23" y2="15"/>')
                        tipText: appState.soundEnabled ? "Mute Sound Effects" : "Enable Sound Effects"
                        bgNormal: appState.soundEnabled ? "#1E293B" : "#334155"
                        onClicked: sceneController.setSoundEnabled(!appState.soundEnabled)
                    }

                    ActionIconButton {
                        id: settingsBtn
                        iconSvg: composerWindow.actionSvg('<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09a1.65 1.65 0 0 0-1-1.51 1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09a1.65 1.65 0 0 0 1.51-1 1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33h.01a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51h.01a1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82v.01a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/>')
                        tipText: "Settings & Preferences"
                        onClicked: {
                            shortcutsWindow.visible = false
                            var gp = settingsBtn.mapToGlobal(0, 0)
                            settingsWindow.x = gp.x - settingsWindow.width + 28
                            settingsWindow.y = Math.max(12, gp.y - settingsWindow.height - 12)
                            settingsWindow.visible = !settingsWindow.visible
                            if (settingsWindow.visible) settingsWindow.requestActivate()
                        }
                    }

                    ActionIconButton {
                        id: shortcutsBtn
                        iconSvg: composerWindow.actionSvg('<circle cx="12" cy="12" r="10"/><path d="M9.1 9a3 3 0 0 1 5.8 1c0 2-3 3-3 3"/><line x1="12" y1="17" x2="12.01" y2="17"/>')
                        tipText: "Keyboard & Mouse Shortcuts"
                        onClicked: {
                            var gp = shortcutsBtn.mapToGlobal(0, 0)
                            shortcutsWindow.x = gp.x - shortcutsWindow.width + 32
                            shortcutsWindow.y = gp.y - shortcutsWindow.height - 12
                            shortcutsWindow.visible = !shortcutsWindow.visible
                            if (shortcutsWindow.visible) shortcutsWindow.requestActivate()
                        }
                    }

                    ActionIconButton {
                        iconSvg: composerWindow.actionSvg('<line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/>')
                        tipText: "Quit"
                        bgNormal: "#7F1D1D"
                        bgHover: "#991B1B"
                        onClicked: sceneController.quitApp()
                    }
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 8
                    visible: appState.recoveryAvailable

                    Text {
                        text: appState.recoveryPrompt
                        color: "#38BDF8"
                        font.pixelSize: 11
                        font.weight: Font.DemiBold
                        elide: Text.ElideRight
                        Layout.fillWidth: true
                    }

                    Button {
                        implicitHeight: 24
                        implicitWidth: 74
                        flat: true
                        onClicked: sceneController.acceptRecovery()
                        background: Rectangle { radius: 12; color: "#0284C7" }
                        contentItem: Text { text: "Recover"; color: "#F8FAFC"; font.pixelSize: 10; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                    }
                    Button {
                        implicitHeight: 24
                        implicitWidth: 68
                        flat: true
                        onClicked: sceneController.discardRecovery()
                        background: Rectangle { radius: 12; color: "#334155" }
                        contentItem: Text { text: "Discard"; color: "#E2E8F0"; font.pixelSize: 10; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                    }
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 8
                    visible: appState.unsavedPrompt !== ""

                    Text {
                        text: appState.unsavedPrompt
                        color: "#FBBF24"
                        font.pixelSize: 11
                        font.weight: Font.DemiBold
                        elide: Text.ElideRight
                        Layout.fillWidth: true
                    }

                    Button {
                        implicitHeight: 24
                        implicitWidth: 62
                        flat: true
                        onClicked: sceneController.resolveUnsavedChanges("save")
                        background: Rectangle { radius: 12; color: "#0284C7" }
                        contentItem: Text { text: "Save"; color: "#F8FAFC"; font.pixelSize: 10; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                    }
                    Button {
                        implicitHeight: 24
                        implicitWidth: 68
                        flat: true
                        onClicked: sceneController.resolveUnsavedChanges("discard")
                        background: Rectangle { radius: 12; color: "#991B1B" }
                        contentItem: Text { text: "Discard"; color: "#F8FAFC"; font.pixelSize: 10; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                    }
                    Button {
                        implicitHeight: 24
                        implicitWidth: 64
                        flat: true
                        onClicked: sceneController.resolveUnsavedChanges("cancel")
                        background: Rectangle { radius: 12; color: "#334155" }
                        contentItem: Text { text: "Cancel"; color: "#E2E8F0"; font.pixelSize: 10; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                    }
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 8
                    visible: appState.clarificationPrompt !== ""

                    Text {
                        text: appState.clarificationPrompt
                        color: "#FACC15"
                        font.pixelSize: 11
                        font.weight: Font.DemiBold
                        elide: Text.ElideRight
                        Layout.maximumWidth: 340
                    }

                    Repeater {
                        model: appState.clarificationOptions
                        delegate: Button {
                            implicitHeight: 24
                            implicitWidth: Math.min(200, optText.implicitWidth + 18)
                            flat: true
                            hoverEnabled: true
                            onClicked: sceneController.resolveClarification(modelData)
                            background: Rectangle {
                                radius: 12
                                color: parent.hovered ? "#0284C7" : "#1E293B"
                                border.color: "#38BDF8"
                                border.width: 1
                            }
                            contentItem: Text {
                                id: optText
                                text: modelData
                                color: "#F8FAFC"
                                font.pixelSize: 10
                                horizontalAlignment: Text.AlignHCenter
                                verticalAlignment: Text.AlignVCenter
                                elide: Text.ElideRight
                            }
                        }
                    }

                    Item { Layout.fillWidth: true }

                    Button {
                        implicitWidth: 22
                        implicitHeight: 22
                        flat: true
                        onClicked: sceneController.dismissClarification()
                        background: Rectangle {
                            radius: 11
                            color: parent.hovered ? "#334155" : "transparent"
                        }
                        contentItem: Text {
                            text: "✕"
                            color: "#94A3B8"
                            font.pixelSize: 11
                            horizontalAlignment: Text.AlignHCenter
                            verticalAlignment: Text.AlignVCenter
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
                        text: appState.projectTitle + (appState.isDirty ? " *" : "")
                        color: appState.isDirty ? "#FBBF24" : "#94A3B8"
                        font.pixelSize: 11
                        font.weight: appState.isDirty ? Font.DemiBold : Font.Normal
                    }

                    Text {
                        text: "Selected: " + appState.selectedNodeLabel
                        color: appState.hasSelection ? "#FACC15" : "#94A3B8"
                        font.pixelSize: 11
                        font.weight: Font.DemiBold
                    }

                    Text {
                        text: appState.monitorSummary
                        color: "#94A3B8"
                        font.pixelSize: 11
                    }

                    Text {
                        visible: appState.showDiagnostics
                        text: appState.perfSummary + " · " + appState.graphicsBackend
                        color: "#64748B"
                        font.pixelSize: 11
                    }
                }
            }
        }

        // Bottom-right resize grip for adjusting toolbar/composer size
        Item {
            width: 14
            height: 14
            anchors.right: parent.right
            anchors.bottom: parent.bottom
            anchors.margins: 3

            Image {
                anchors.centerIn: parent
                width: 10
                height: 10
                source: 'data:image/svg+xml;utf8,<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10" viewBox="0 0 10 10" stroke="rgb(148,163,184)" stroke-width="1.3" stroke-linecap="round"><line x1="9" y1="3" x2="3" y2="9"/><line x1="9" y1="7" x2="7" y2="9"/></svg>'
                sourceSize.width: 10
                sourceSize.height: 10
                opacity: resizeMouse.containsMouse ? 1.0 : 0.55
            }

            MouseArea {
                id: resizeMouse
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.SizeFDiagCursor
                onPressed: composerWindow.startSystemResize(Qt.BottomEdge | Qt.RightEdge)
            }
            ToolTip.visible: resizeMouse.containsMouse
            ToolTip.delay: 250
            ToolTip.text: "Drag to Resize Toolbar"
        }
    }

    // Floating Shortcuts Reference Window
    Window {
        id: shortcutsWindow
        width: 440
        height: 410
        visible: false
        color: "transparent"
        flags: Qt.Window | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
        onActiveChanged: if (!active) visible = false

        Rectangle {
            anchors.fill: parent
            radius: 12
            color: "#F50B1220"
            border.color: "#334155"
            border.width: 1

            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 14
                spacing: 8

                RowLayout {
                    Layout.fillWidth: true
                    Text {
                        text: "Shortcuts & Controls"
                        color: "#F8FAFC"
                        font.pixelSize: 13
                        font.weight: Font.DemiBold
                        Layout.fillWidth: true
                    }
                    Button {
                        text: "✕"
                        implicitWidth: 22; implicitHeight: 22
                        flat: true
                        onClicked: shortcutsWindow.visible = false
                        contentItem: Text { text: "✕"; color: "#94A3B8"; font.pixelSize: 12; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                    }
                }

                Rectangle { Layout.fillWidth: true; height: 1; color: "#1E293B" }

                GridLayout {
                    columns: 2
                    columnSpacing: 14
                    rowSpacing: 5
                    Layout.fillWidth: true

                    Repeater {
                        model: [
                            ["1 - 9", "Switch tools left to right (Select..Pass-Through)"],
                            ["Esc", "Clear selection & Pass-Through mode"],
                            ["Select Drag / Ctrl+Drag", "Marquee select (Ctrl+Drag adds)"],
                            ["Ctrl + Click", "Toggle multi-selection"],
                            ["Near Shape Corner", "Rotate shape (Figma-style)"],
                            ["Shift + Drag (Rect/Ellipse)", "Symmetrical Square / Circle"],
                            ["Shift + Drag (Line/Draw)", "Horizontal line"],
                            ["Shift+Ctrl + Drag (Line/Draw)", "Vertical line"],
                            ["Alt + Drag", "Duplicate & drag shape"],
                            ["Ctrl + C / Ctrl + X / Ctrl + V", "Copy / Cut / Paste"],
                            ["Ctrl + D", "Smart duplicate to the right"],
                            ["Ctrl + E / Ctrl+Shift+E", "Connect last 2 shapes (Arrow / Line)"],
                            ["Ctrl + Y", "Arrange & snap to 40px grid"],
                            ["Ctrl + Z / Ctrl+Shift+Z", "Undo / Redo"],
                            ["Del", "Delete selected shape / connector"],
                            ["Ctrl + N / Ctrl + O", "New Project / Open Project"],
                            ["Ctrl + S / Ctrl+Shift+S", "Save / Save Project As"]
                        ]
                        delegate: RowLayout {
                            required property var modelData
                            Layout.columnSpan: 2
                            Layout.fillWidth: true
                            spacing: 10
                            Text {
                                text: modelData[0]
                                color: "#38BDF8"
                                font.pixelSize: 11
                                font.weight: Font.DemiBold
                                Layout.preferredWidth: 175
                            }
                            Text {
                                text: modelData[1]
                                color: "#CBD5E1"
                                font.pixelSize: 11
                                Layout.fillWidth: true
                            }
                        }
                    }
                }
            }
        }
    }

    // Lightweight Settings & Preferences Window
    Window {
        id: settingsWindow
        width: 350
        height: 320
        visible: false
        color: "transparent"
        flags: Qt.Window | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
        onActiveChanged: if (!active) visible = false

        property int activeTab: 0

        Rectangle {
            anchors.fill: parent
            radius: 12
            color: "#F50B1220"
            border.color: "#334155"
            border.width: 1

            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 12
                spacing: 8

                RowLayout {
                    Layout.fillWidth: true
                    Text {
                        text: "Preferences"
                        color: "#F8FAFC"
                        font.pixelSize: 13
                        font.weight: Font.DemiBold
                        Layout.fillWidth: true
                    }
                    Button {
                        text: "Reset"
                        implicitHeight: 22
                        flat: true
                        onClicked: sceneController.resetPreferences()
                        contentItem: Text { text: "Reset"; color: "#38BDF8"; font.pixelSize: 11 }
                    }
                    Button {
                        text: "✕"
                        implicitWidth: 22; implicitHeight: 22
                        flat: true
                        onClicked: settingsWindow.visible = false
                        contentItem: Text { text: "✕"; color: "#94A3B8"; font.pixelSize: 12; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                    }
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 4
                    Repeater {
                        model: ["Drawing", "Animation", "Audio", "App"]
                        delegate: Button {
                            required property int index
                            required property string modelData
                            Layout.fillWidth: true
                            implicitHeight: 26
                            flat: true
                            onClicked: settingsWindow.activeTab = index
                            background: Rectangle {
                                radius: 6
                                color: settingsWindow.activeTab === index ? "#0284C7" : "#161E2E"
                                border.color: "#2B374B"
                            }
                            contentItem: Text {
                                text: modelData
                                color: settingsWindow.activeTab === index ? "#F8FAFC" : "#94A3B8"
                                font.pixelSize: 11
                                font.weight: Font.DemiBold
                                horizontalAlignment: Text.AlignHCenter
                                verticalAlignment: Text.AlignVCenter
                            }
                        }
                    }
                }

                Rectangle { Layout.fillWidth: true; height: 1; color: "#1E293B" }

                // Tab 0: Drawing
                ColumnLayout {
                    visible: settingsWindow.activeTab === 0
                    Layout.fillWidth: true
                    spacing: 8

                    CheckBox {
                        text: "Randomize new shape colors"
                        checked: appState.randomizeShapeColor
                        onToggled: overlayManager.setRandomizeShapeColor(checked)
                        contentItem: Text { text: parent.text; color: "#E2E8F0"; font.pixelSize: 11; leftPadding: parent.indicator.width + 6; verticalAlignment: Text.AlignVCenter }
                    }
                    CheckBox {
                        text: "Enable canvas backdrop"
                        checked: appState.backgroundEnabled
                        onToggled: overlayManager.setBackgroundEnabled(checked)
                        contentItem: Text { text: parent.text; color: "#E2E8F0"; font.pixelSize: 11; leftPadding: parent.indicator.width + 6; verticalAlignment: Text.AlignVCenter }
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        Text { text: "Stroke width"; color: "#CBD5E1"; font.pixelSize: 11; Layout.fillWidth: true }
                        Slider {
                            from: 1.0; to: 10.0; stepSize: 0.5
                            value: appState.defaultStrokeWidth
                            onMoved: sceneController.setDefaultStrokeWidth(value)
                        }
                        Text { text: appState.defaultStrokeWidth.toFixed(1) + "px"; color: "#38BDF8"; font.pixelSize: 11; Layout.preferredWidth: 38 }
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        Text { text: "Grid snap size"; color: "#CBD5E1"; font.pixelSize: 11; Layout.fillWidth: true }
                        Slider {
                            from: 10.0; to: 100.0; stepSize: 10.0
                            value: appState.gridSize
                            onMoved: sceneController.setGridSize(value)
                        }
                        Text { text: Math.round(appState.gridSize) + "px"; color: "#38BDF8"; font.pixelSize: 11; Layout.preferredWidth: 38 }
                    }
                }

                // Tab 1: Animation
                ColumnLayout {
                    visible: settingsWindow.activeTab === 1
                    Layout.fillWidth: true
                    spacing: 8

                    CheckBox {
                        text: "Enable progressive animations"
                        checked: appState.animationsEnabled
                        onToggled: sceneController.setAnimationsEnabled(checked)
                        contentItem: Text { text: parent.text; color: "#E2E8F0"; font.pixelSize: 11; leftPadding: parent.indicator.width + 6; verticalAlignment: Text.AlignVCenter }
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        Text { text: "Animation speed"; color: "#CBD5E1"; font.pixelSize: 11; Layout.fillWidth: true }
                        Slider {
                            from: 0.5; to: 2.5; stepSize: 0.25
                            value: appState.animationSpeed
                            onMoved: sceneController.setAnimationSpeed(value)
                        }
                        Text { text: appState.animationSpeed.toFixed(2) + "x"; color: "#38BDF8"; font.pixelSize: 11; Layout.preferredWidth: 38 }
                    }
                }

                // Tab 2: Audio
                ColumnLayout {
                    visible: settingsWindow.activeTab === 2
                    Layout.fillWidth: true
                    spacing: 8

                    CheckBox {
                        text: "Enable sound effects"
                        checked: appState.soundEnabled
                        onToggled: sceneController.setSoundEnabled(checked)
                        contentItem: Text { text: parent.text; color: "#E2E8F0"; font.pixelSize: 11; leftPadding: parent.indicator.width + 6; verticalAlignment: Text.AlignVCenter }
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        Text { text: "Volume"; color: "#CBD5E1"; font.pixelSize: 11; Layout.fillWidth: true }
                        Slider {
                            from: 0.0; to: 1.0; stepSize: 0.05
                            value: appState.soundVolume
                            onMoved: sceneController.setSoundVolume(value)
                        }
                        Text { text: Math.round(appState.soundVolume * 100) + "%"; color: "#38BDF8"; font.pixelSize: 11; Layout.preferredWidth: 38 }
                    }
                }

                // Tab 3: Application
                ColumnLayout {
                    visible: settingsWindow.activeTab === 3
                    Layout.fillWidth: true
                    spacing: 8

                    CheckBox {
                        text: "Show technical diagnostics (FPS / GPU)"
                        checked: appState.showDiagnostics
                        onToggled: sceneController.setShowDiagnostics(checked)
                        contentItem: Text { text: parent.text; color: "#E2E8F0"; font.pixelSize: 11; leftPadding: parent.indicator.width + 6; verticalAlignment: Text.AlignVCenter }
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        Text { text: "Autosave interval"; color: "#CBD5E1"; font.pixelSize: 11; Layout.fillWidth: true }
                        Slider {
                            from: 5.0; to: 120.0; stepSize: 5.0
                            value: appState.autosaveIntervalSec
                            onMoved: sceneController.setAutosaveInterval(value)
                        }
                        Text { text: Math.round(appState.autosaveIntervalSec) + "s"; color: "#38BDF8"; font.pixelSize: 11; Layout.preferredWidth: 38 }
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        Text { text: "Startup mode"; color: "#CBD5E1"; font.pixelSize: 11; Layout.fillWidth: true }
                        Button {
                            text: appState.startupMode === "passthrough" ? "Pass-Through" : "Select"
                            implicitHeight: 24
                            onClicked: sceneController.setStartupMode(appState.startupMode === "passthrough" ? "select" : "passthrough")
                            background: Rectangle { radius: 6; color: "#1E293B"; border.color: "#38BDF8" }
                            contentItem: Text { text: parent.text; color: "#F8FAFC"; font.pixelSize: 11; leftPadding: 8; rightPadding: 8; verticalAlignment: Text.AlignVCenter }
                        }
                    }
                }

                Item { Layout.fillHeight: true }
            }
        }
    }
}
