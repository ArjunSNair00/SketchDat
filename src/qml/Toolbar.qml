import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Rectangle {
    id: toolbarContainer
    color: "#1E293B"
    radius: 8
    border.color: "#334155"
    border.width: 1
    implicitHeight: 34
    implicitWidth: toolbarRow.implicitWidth + 8

    RowLayout {
        id: toolbarRow
        anchors.centerIn: parent
        spacing: 2

        component ToolButtonPill: Button {
            property string toolId: ""
            property string activeColor: "#0284C7"
            property bool isActive: appState.activeTool === toolId

            implicitHeight: 28
            flat: true
            onClicked: overlayManager.selectTool(toolId)

            background: Rectangle {
                radius: 6
                color: parent.isActive ? parent.activeColor : "transparent"
            }
            contentItem: Text {
                text: parent.text
                color: parent.isActive ? "#F8FAFC" : "#94A3B8"
                font.pixelSize: 12
                font.weight: Font.DemiBold
                horizontalAlignment: Text.AlignHCenter
                verticalAlignment: Text.AlignVCenter
                leftPadding: 7
                rightPadding: 7
            }
        }

        ToolButtonPill {
            text: "Select"
            toolId: "select"
            activeColor: "#0284C7"
        }

        ToolButtonPill {
            text: "Rect"
            toolId: "rectangle"
            activeColor: "#6366F1"
        }

        ToolButtonPill {
            text: "Ellipse"
            toolId: "ellipse"
            activeColor: "#6366F1"
        }

        ToolButtonPill {
            text: "Line"
            toolId: "line"
            activeColor: "#6366F1"
        }

        ToolButtonPill {
            text: "Arrow"
            toolId: "arrow"
            activeColor: "#6366F1"
        }

        ToolButtonPill {
            text: "Draw"
            toolId: "freehand"
            activeColor: "#059669"
        }

        ToolButtonPill {
            text: "Pass-Through"
            toolId: "passthrough"
            activeColor: "#D97706"
        }

        Rectangle {
            width: 1
            height: 18
            color: "#334155"
            Layout.leftMargin: 2
            Layout.rightMargin: 2
        }

        Button {
            text: appState.overlayVisible ? "Hide" : "Show"
            implicitHeight: 28
            flat: true
            onClicked: overlayManager.toggleOverlayVisibility()

            background: Rectangle {
                radius: 6
                color: appState.overlayVisible ? "transparent" : "#475569"
            }
            contentItem: Text {
                text: parent.text
                color: appState.overlayVisible ? "#94A3B8" : "#F8FAFC"
                font.pixelSize: 12
                font.weight: Font.Medium
                horizontalAlignment: Text.AlignHCenter
                verticalAlignment: Text.AlignVCenter
                leftPadding: 6
                rightPadding: 6
            }
        }
    }
}
