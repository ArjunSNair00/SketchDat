import QtQuick
import QtQuick.Window
import QtQuick.Controls
import QtQuick.Layouts

Rectangle {
    id: toolbarContainer
    color: "#161E2E"
    radius: 9
    border.color: "#2B374B"
    border.width: 1
    implicitHeight: 36
    implicitWidth: toolbarRow.implicitWidth + 10

    function svgIcon(body) {
        return 'data:image/svg+xml;utf8,<svg xmlns="http://www.w3.org/2000/svg" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="rgb(241,245,249)" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">' + body + '</svg>'
    }

    RowLayout {
        id: toolbarRow
        anchors.centerIn: parent
        spacing: 3

        component SvgToolButton: Button {
            property string toolId: ""
            property string activeColor: "#0284C7"
            property string tipText: ""
            property string iconSvg: ""
            property bool isToggled: false
            property bool isActive: isToggled || (toolId !== "" && appState.activeTool === toolId)

            implicitWidth: 28
            implicitHeight: 28
            Layout.preferredWidth: 28
            Layout.preferredHeight: 28
            flat: true
            hoverEnabled: true
            scale: pressed ? 0.93 : 1.0

            ToolTip.visible: hovered && tipText !== ""
            ToolTip.delay: 250
            ToolTip.text: tipText

            background: Rectangle {
                radius: 7
                color: parent.isActive
                    ? parent.activeColor
                    : (parent.pressed ? "#334155" : (parent.hovered ? "#243044" : "transparent"))
                border.color: parent.isActive ? "#60A5FA" : (parent.hovered ? "#3B4A63" : "transparent")
                border.width: 1
            }
            contentItem: Item {
                Image {
                    anchors.centerIn: parent
                    width: 15
                    height: 15
                    source: parent.parent.iconSvg
                    sourceSize.width: 18
                    sourceSize.height: 18
                    opacity: !parent.parent.enabled ? 0.32 : (parent.parent.isActive || parent.parent.hovered ? 1.0 : 0.82)
                }
            }
        }

        SvgToolButton {
            toolId: "select"
            activeColor: "#0284C7"
            tipText: "[1] Select (Click/Drag, Ctrl+Click Multi, Ctrl+Drag Marquee)"
            iconSvg: toolbarContainer.svgIcon('<path d="M5 3l14 9-7 1.5L9 20z"/>')
            onClicked: overlayManager.selectTool("select")
        }

        SvgToolButton {
            isToggled: appState.lassoSelectMode
            activeColor: "#0EA5E9"
            tipText: "[2] Lasso Marquee Select"
            iconSvg: toolbarContainer.svgIcon('<path d="M7 18c-3.5-1.5-5-4.5-4-7.5C4.2 6.8 9.2 4 14 4c4.5 0 7 2.5 7 5.5 0 3.5-3.8 6-8.5 6-2.5 0-4.5-.8-5.5-2"/><circle cx="7" cy="18" r="2"/>')
            onClicked: overlayManager.setLassoSelectMode(!appState.lassoSelectMode)
        }

        Rectangle { width: 1; height: 18; color: "#2B374B"; Layout.leftMargin: 2; Layout.rightMargin: 2 }

        SvgToolButton {
            toolId: "rectangle"
            activeColor: "#4F46E5"
            tipText: "[3] Rectangle"
            iconSvg: toolbarContainer.svgIcon('<rect x="4" y="5" width="16" height="14" rx="2"/>')
            onClicked: overlayManager.selectTool("rectangle")
        }

        SvgToolButton {
            toolId: "ellipse"
            activeColor: "#4F46E5"
            tipText: "[4] Ellipse"
            iconSvg: toolbarContainer.svgIcon('<ellipse cx="12" cy="12" rx="8.5" ry="7"/>')
            onClicked: overlayManager.selectTool("ellipse")
        }

        SvgToolButton {
            toolId: "line"
            activeColor: "#4F46E5"
            tipText: "[5] Line / Connector"
            iconSvg: toolbarContainer.svgIcon('<line x1="5" y1="19" x2="19" y2="5"/>')
            onClicked: overlayManager.selectTool("line")
        }

        SvgToolButton {
            toolId: "arrow"
            activeColor: "#4F46E5"
            tipText: "[6] Arrow / Connector"
            iconSvg: toolbarContainer.svgIcon('<line x1="5" y1="19" x2="19" y2="5"/><polyline points="10 5 19 5 19 14"/>')
            onClicked: overlayManager.selectTool("arrow")
        }

        SvgToolButton {
            toolId: "dotted"
            activeColor: "#4F46E5"
            tipText: "[7] Dotted Line / Connector"
            iconSvg: toolbarContainer.svgIcon('<line x1="4" y1="12" x2="7" y2="12"/><line x1="10.5" y1="12" x2="13.5" y2="12"/><line x1="17" y1="12" x2="20" y2="12"/>')
            onClicked: overlayManager.selectTool("dotted")
        }

        SvgToolButton {
            toolId: "freehand"
            activeColor: "#059669"
            tipText: "[8] Freehand Draw"
            iconSvg: toolbarContainer.svgIcon('<path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z"/>')
            onClicked: overlayManager.selectTool("freehand")
        }


        Rectangle { width: 1; height: 18; color: "#2B374B"; Layout.leftMargin: 2; Layout.rightMargin: 2 }

        SvgToolButton {
            isToggled: appState.selectConnectorsInMarquee
            activeColor: "#0EA5E9"
            tipText: appState.selectConnectorsInMarquee
                ? "Marquee Includes Lines & Connectors (ON)"
                : "Marquee Includes Lines & Connectors (OFF)"
            iconSvg: toolbarContainer.svgIcon('<rect x="3" y="3" width="7" height="7" rx="1" stroke-dasharray="2 2"/><path d="M10 6h4v12h4"/><polyline points="16 16 19 18 16 20"/>')
            onClicked: overlayManager.setSelectConnectorsInMarquee(!appState.selectConnectorsInMarquee)
        }

        SvgToolButton {
            toolId: "passthrough"
            activeColor: "#D97706"
            tipText: "[9] Pass-Through Mode (Esc)"
            iconSvg: toolbarContainer.svgIcon('<path d="M12 3v12"/><path d="M8 7l4-4 4 4"/><rect x="5" y="17" width="14" height="4" rx="1"/>')
            onClicked: overlayManager.selectTool("passthrough")
        }

        Rectangle { width: 1; height: 18; color: "#2B374B"; Layout.leftMargin: 2; Layout.rightMargin: 2 }

        // Shape Color Swatch
        Button {
            id: shapeColorBtn
            implicitWidth: 28
            implicitHeight: 28
            Layout.preferredWidth: 28
            Layout.preferredHeight: 28
            flat: true
            hoverEnabled: true
            onClicked: {
                bgPickerWindow.visible = false
                var gp = shapeColorBtn.mapToGlobal(0, 0)
                shapePickerWindow.x = gp.x - 90
                shapePickerWindow.y = gp.y - shapePickerWindow.height - 12
                shapePickerWindow.visible = !shapePickerWindow.visible
                if (shapePickerWindow.visible) shapePickerWindow.requestActivate()
            }
            ToolTip.visible: hovered
            ToolTip.delay: 200
            ToolTip.text: appState.randomizeShapeColor ? "Shape Color (Randomize ON)" : "Shape Color (" + appState.shapeColor + ")"

            background: Rectangle {
                radius: 7
                color: shapeColorBtn.hovered ? "#283548" : "transparent"
            }
            contentItem: Item {
                Rectangle {
                    anchors.centerIn: parent
                    width: 18
                    height: 18
                    radius: 9
                    color: appState.shapeColor
                    border.color: appState.randomizeShapeColor ? "#FACC15" : "#E2E8F0"
                    border.width: 2
                    Rectangle {
                        visible: appState.randomizeShapeColor
                        width: 6; height: 6; radius: 3
                        color: "#FACC15"
                        anchors.right: parent.right
                        anchors.bottom: parent.bottom
                        anchors.rightMargin: -2
                        anchors.bottomMargin: -2
                    }
                }
            }
        }

        // Background Enable Toggle
        SvgToolButton {
            isToggled: appState.backgroundEnabled
            activeColor: "#0284C7"
            tipText: appState.backgroundEnabled ? "Disable Canvas Background" : "Enable Canvas Background"
            iconSvg: toolbarContainer.svgIcon('<rect x="3" y="3" width="18" height="18" rx="2"/><path d="M3 15l6-6 4 4 3-3 5 5"/>')
            onClicked: overlayManager.setBackgroundEnabled(!appState.backgroundEnabled)
        }

        // Background Color & Alpha Swatch
        Button {
            id: bgColorBtn
            implicitWidth: 28
            implicitHeight: 28
            Layout.preferredWidth: 28
            Layout.preferredHeight: 28
            flat: true
            hoverEnabled: true
            onClicked: {
                shapePickerWindow.visible = false
                var gp = bgColorBtn.mapToGlobal(0, 0)
                bgPickerWindow.x = gp.x - 100
                bgPickerWindow.y = gp.y - bgPickerWindow.height - 12
                bgPickerWindow.visible = !bgPickerWindow.visible
                if (bgPickerWindow.visible) bgPickerWindow.requestActivate()
            }
            ToolTip.visible: hovered
            ToolTip.delay: 200
            ToolTip.text: "Background Color & Transparency"

            background: Rectangle {
                radius: 7
                color: bgColorBtn.hovered ? "#283548" : "transparent"
            }
            contentItem: Item {
                Rectangle {
                    anchors.centerIn: parent
                    width: 18
                    height: 18
                    radius: 4
                    color: appState.backgroundColor
                    border.color: "#94A3B8"
                    border.width: 1.5
                }
            }
        }

        // Overlay Show / Hide
        SvgToolButton {
            isToggled: !appState.overlayVisible
            activeColor: "#475569"
            tipText: appState.overlayVisible ? "Hide Overlay" : "Show Overlay"
            iconSvg: appState.overlayVisible
                ? toolbarContainer.svgIcon('<path d="M2 12s3.5-6 10-6 10 6 10 6-3.5 6-10 6-10-6-10-6z"/><circle cx="12" cy="12" r="3"/>')
                : toolbarContainer.svgIcon('<path d="M17.9 17.9A10.9 10.9 0 0 1 12 18c-6.5 0-10-6-10-6a18.5 18.5 0 0 1 5.1-5.9"/><path d="M1 1l22 22"/>')
            onClicked: overlayManager.toggleOverlayVisibility()
        }
    }

    // Floating Background Color + Alpha Picker Window
    Window {
        id: bgPickerWindow
        width: 248
        height: 178
        visible: false
        color: "transparent"
        flags: Qt.Window | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
        onActiveChanged: if (!active) visible = false

        Rectangle {
            anchors.fill: parent
            radius: 10
            color: "#F20F172A"
            border.color: "#475569"
            border.width: 1

            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 10
                spacing: 8

                RowLayout {
                    Layout.fillWidth: true
                    Text {
                        text: "Background Color"
                        color: "#F8FAFC"
                        font.pixelSize: 12
                        font.weight: Font.DemiBold
                        Layout.fillWidth: true
                    }
                    Button {
                        text: "✕"
                        implicitWidth: 20; implicitHeight: 20
                        flat: true
                        onClicked: bgPickerWindow.visible = false
                        contentItem: Text { text: "✕"; color: "#94A3B8"; font.pixelSize: 11; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                    }
                }

                GridLayout {
                    columns: 6
                    columnSpacing: 6
                    rowSpacing: 6
                    Repeater {
                        model: ["#1E293B", "#111827", "#0F172A", "#334155", "#292524", "#172554",
                                "#14532D", "#4C1D95", "#450A0A", "#78350F", "#E2E8F0", "#FFFFFF"]
                        delegate: Rectangle {
                            required property string modelData
                            width: 30; height: 22; radius: 4
                            color: modelData
                            border.color: appState.backgroundColor === modelData ? "#38BDF8" : "#64748B"
                            border.width: appState.backgroundColor === modelData ? 2 : 1
                            MouseArea {
                                anchors.fill: parent
                                onClicked: overlayManager.setBackgroundColor(modelData)
                            }
                        }
                    }
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 6
                    Text {
                        text: "Alpha"
                        color: "#CBD5E1"
                        font.pixelSize: 11
                    }
                    Slider {
                        id: bgAlphaSlider
                        Layout.fillWidth: true
                        from: 0.05
                        to: 1.0
                        stepSize: 0.05
                        value: appState.backgroundOpacity
                        onMoved: overlayManager.setBackgroundOpacity(value)
                    }
                    Text {
                        text: Math.round(appState.backgroundOpacity * 100) + "%"
                        color: "#94A3B8"
                        font.pixelSize: 11
                        Layout.preferredWidth: 32
                    }
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 6
                    TextField {
                        id: bgHexField
                        Layout.fillWidth: true
                        implicitHeight: 26
                        placeholderText: "#1E293B"
                        text: appState.backgroundColor
                        color: "#F8FAFC"
                        font.pixelSize: 11
                        background: Rectangle { radius: 5; color: "#1E293B"; border.color: "#334155" }
                        onAccepted: overlayManager.setBackgroundColor(text)
                    }
                    Button {
                        text: "Apply"
                        implicitHeight: 26
                        onClicked: overlayManager.setBackgroundColor(bgHexField.text)
                        background: Rectangle { radius: 5; color: "#0284C7" }
                        contentItem: Text { text: "Apply"; color: "#F8FAFC"; font.pixelSize: 11; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter; leftPadding: 8; rightPadding: 8 }
                    }
                }
            }
        }
    }

    // Floating Shape Color + Randomize Picker Window
    Window {
        id: shapePickerWindow
        width: 248
        height: 178
        visible: false
        color: "transparent"
        flags: Qt.Window | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
        onActiveChanged: if (!active) visible = false

        Rectangle {
            anchors.fill: parent
            radius: 10
            color: "#F20F172A"
            border.color: "#475569"
            border.width: 1

            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 10
                spacing: 8

                RowLayout {
                    Layout.fillWidth: true
                    Text {
                        text: "Shape Color"
                        color: "#F8FAFC"
                        font.pixelSize: 12
                        font.weight: Font.DemiBold
                        Layout.fillWidth: true
                    }
                    Button {
                        text: "✕"
                        implicitWidth: 20; implicitHeight: 20
                        flat: true
                        onClicked: shapePickerWindow.visible = false
                        contentItem: Text { text: "✕"; color: "#94A3B8"; font.pixelSize: 11; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                    }
                }

                CheckBox {
                    id: randomizeCheck
                    text: "Randomize colors for new shapes"
                    checked: appState.randomizeShapeColor
                    onToggled: overlayManager.setRandomizeShapeColor(checked)
                    contentItem: Text {
                        text: randomizeCheck.text
                        color: "#E2E8F0"
                        font.pixelSize: 11
                        verticalAlignment: Text.AlignVCenter
                        leftPadding: randomizeCheck.indicator.width + 6
                    }
                }

                GridLayout {
                    columns: 6
                    columnSpacing: 6
                    rowSpacing: 6
                    Repeater {
                        model: ["#38BDF8", "#F472B6", "#34D399", "#FBBF24", "#A78BFA", "#FB7185",
                                "#F97316", "#2DD4BF", "#60A5FA", "#E2E8F0", "#EF4444", "#22C55E"]
                        delegate: Rectangle {
                            required property string modelData
                            width: 30; height: 22; radius: 4
                            color: modelData
                            border.color: appState.shapeColor === modelData ? "#FFFFFF" : "#475569"
                            border.width: appState.shapeColor === modelData ? 2 : 1
                            MouseArea {
                                anchors.fill: parent
                                onClicked: {
                                    overlayManager.setRandomizeShapeColor(false)
                                    sceneController.applyShapeColor(modelData)
                                }
                            }
                        }
                    }
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 6
                    TextField {
                        id: shapeHexField
                        Layout.fillWidth: true
                        implicitHeight: 26
                        placeholderText: "#38BDF8"
                        text: appState.shapeColor
                        color: "#F8FAFC"
                        font.pixelSize: 11
                        background: Rectangle { radius: 5; color: "#1E293B"; border.color: "#334155" }
                        onAccepted: {
                            overlayManager.setRandomizeShapeColor(false)
                            sceneController.applyShapeColor(text)
                        }
                    }
                    Button {
                        text: "Apply"
                        implicitHeight: 26
                        onClicked: {
                            overlayManager.setRandomizeShapeColor(false)
                            sceneController.applyShapeColor(shapeHexField.text)
                        }
                        background: Rectangle { radius: 5; color: "#0284C7" }
                        contentItem: Text { text: "Apply"; color: "#F8FAFC"; font.pixelSize: 11; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter; leftPadding: 8; rightPadding: 8 }
                    }
                }
            }
        }
    }
}
