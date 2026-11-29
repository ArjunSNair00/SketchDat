import QtQuick
import QtQuick.Window
import QtQuick.Shapes

Window {
    id: overlayWindow
    objectName: "overlayWindow"
    visible: appState.overlayVisible
    color: "transparent"
    flags: Qt.Window | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus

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

    property bool isDrawingStroke: false
    property var liveStrokePoints: []
    property int lastDrawnIndex: 0

    property bool isPlacingShape: false
    property real shapeStartX: 0
    property real shapeStartY: 0
    property real shapeCurX: 0
    property real shapeCurY: 0

    MouseArea {
        id: overlayMouseArea
        anchors.fill: parent
        enabled: appState.overlayVisible && !appState.isPassThrough
        acceptedButtons: Qt.LeftButton
        cursorShape: {
            if (appState.isPassThrough) return Qt.ArrowCursor
            if (appState.isFreehand) return Qt.PointingHandCursor
            return Qt.CrossCursor
        }

        onPressed: function(mouse) {
            if (appState.isFreehand) {
                overlayWindow.isDrawingStroke = true
                overlayWindow.liveStrokePoints = [[mouse.x, mouse.y]]
                overlayWindow.lastDrawnIndex = 0
                liveStrokeCanvas.clearNext = true
                liveStrokeCanvas.requestPaint()
            } else if (appState.isShapeTool) {
                overlayWindow.isPlacingShape = true
                overlayWindow.shapeStartX = mouse.x
                overlayWindow.shapeStartY = mouse.y
                overlayWindow.shapeCurX = mouse.x
                overlayWindow.shapeCurY = mouse.y
                liveShapeCanvas.requestPaint()
            } else {
                var shiftHeld = (mouse.modifiers & Qt.ShiftModifier) !== 0
                sceneController.beginOverlayPointer(mouse.x, mouse.y, shiftHeld)
            }
        }

        onPositionChanged: function(mouse) {
            if (!pressed) return
            if (appState.isFreehand) {
                var pts = overlayWindow.liveStrokePoints
                if (pts.length > 0) {
                    var last = pts[pts.length - 1]
                    var dx = mouse.x - last[0]
                    var dy = mouse.y - last[1]
                    if (dx * dx + dy * dy < 4.0) {
                        return
                    }
                }
                pts.push([mouse.x, mouse.y])
                liveStrokeCanvas.requestPaint()
            } else if (overlayWindow.isPlacingShape) {
                overlayWindow.shapeCurX = mouse.x
                overlayWindow.shapeCurY = mouse.y
                liveShapeCanvas.requestPaint()
            } else {
                sceneController.updateOverlayPointer(mouse.x, mouse.y)
            }
        }

        onReleased: function(mouse) {
            if (appState.isFreehand) {
                var pts = overlayWindow.liveStrokePoints
                if (pts.length >= 2) {
                    sceneController.commitFreehandStroke(pts)
                }
                overlayWindow.isDrawingStroke = false
                overlayWindow.liveStrokePoints = []
                overlayWindow.lastDrawnIndex = 0
                liveStrokeCanvas.clearNext = true
                liveStrokeCanvas.requestPaint()
            } else if (overlayWindow.isPlacingShape) {
                overlayWindow.isPlacingShape = false
                liveShapeCanvas.requestPaint()
                sceneController.commitStructuredShape(
                    appState.activeTool,
                    overlayWindow.shapeStartX,
                    overlayWindow.shapeStartY,
                    mouse.x,
                    mouse.y
                )
            } else {
                sceneController.endOverlayPointer(mouse.x, mouse.y)
            }
        }
    }

    // Connectors layer
    Repeater {
        model: sceneController.connectors

        delegate: Item {
            required property var modelData
            anchors.fill: parent
            z: modelData.zIndex
            visible: modelData.visible
            opacity: modelData.opacity

            Canvas {
                id: connCanvas
                anchors.fill: parent
                property var connData: modelData
                onConnDataChanged: requestPaint()
                Component.onCompleted: requestPaint()

                onPaint: {
                    var ctx = getContext("2d")
                    ctx.clearRect(0, 0, width, height)
                    var pts = connData.points
                    if (!pts || pts.length < 2) return

                    ctx.beginPath()
                    ctx.lineCap = "round"
                    ctx.lineJoin = "round"
                    ctx.lineWidth = connData.strokeWidth
                    ctx.strokeStyle = connData.strokeColor
                    ctx.moveTo(pts[0][0], pts[0][1])

                    if (connData.style === "curved" && pts.length === 4) {
                        ctx.bezierCurveTo(
                            pts[1][0], pts[1][1],
                            pts[2][0], pts[2][1],
                            pts[3][0], pts[3][1]
                        )
                    } else {
                        for (var i = 1; i < pts.length; i++) {
                            ctx.lineTo(pts[i][0], pts[i][1])
                        }
                    }
                    ctx.stroke()

                    if (connData.arrowhead && connData.arrowPoints && connData.arrowPoints.length === 3) {
                        var ap = connData.arrowPoints
                        ctx.beginPath()
                        ctx.fillStyle = connData.strokeColor
                        ctx.moveTo(ap[0][0], ap[0][1])
                        ctx.lineTo(ap[1][0], ap[1][1])
                        ctx.lineTo(ap[2][0], ap[2][1])
                        ctx.closePath()
                        ctx.fill()
                    }
                }
            }
        }
    }

    // Scene nodes
    Repeater {
        model: sceneController.nodes

        delegate: Item {
            id: nodeWrapper
            required property var modelData

            property real nodeX: modelData.x
            property real nodeY: modelData.y
            property real nodeWidth: modelData.width
            property real nodeHeight: modelData.height
            property real nodeX2: modelData.x2
            property real nodeY2: modelData.y2
            property real nodeRotation: modelData.rotation
            property var nodePoints: modelData.points

            x: nodeX
            y: nodeY
            width: Math.max(1, nodeWidth)
            height: Math.max(1, nodeHeight)
            z: modelData.zIndex
            visible: modelData.visible
            opacity: modelData.opacity
            transformOrigin: Item.Center
            rotation: (modelData.kind === "line" || modelData.kind === "arrow") ? 0 : nodeRotation

            Connections {
                target: sceneController
                function onNodeGeometryChanged(nodeId, nx, ny, nw, nh, nx2, ny2, nrot, npts) {
                    if (nodeId !== nodeWrapper.modelData.id) return
                    var sizeChanged = (nodeWrapper.nodeWidth !== nw || nodeWrapper.nodeHeight !== nh)
                    var epChanged = (nodeWrapper.nodeX2 !== nx2 || nodeWrapper.nodeY2 !== ny2)
                    nodeWrapper.nodeX = nx
                    nodeWrapper.nodeY = ny
                    nodeWrapper.nodeWidth = nw
                    nodeWrapper.nodeHeight = nh
                    nodeWrapper.nodeX2 = nx2
                    nodeWrapper.nodeY2 = ny2
                    nodeWrapper.nodeRotation = nrot
                    if (nodeWrapper.modelData.kind === "freehand") {
                        nodeWrapper.nodePoints = npts
                        if (sizeChanged) {
                            freehandCanvas.requestPaint()
                        }
                    } else if (nodeWrapper.modelData.kind === "arrow" && (sizeChanged || epChanged)) {
                        arrowHeadCanvas.requestPaint()
                    }
                }
            }

            Rectangle {
                anchors.fill: parent
                visible: modelData.kind === "rectangle" || modelData.kind === "container"
                color: modelData.fillColor
                border.color: modelData.strokeColor
                border.width: modelData.strokeWidth
                radius: modelData.cornerRadius
                antialiasing: true
            }

            Shape {
                anchors.fill: parent
                visible: modelData.kind === "ellipse"
                antialiasing: true

                ShapePath {
                    strokeColor: modelData.strokeColor
                    strokeWidth: modelData.strokeWidth
                    fillColor: modelData.fillColor
                    capStyle: ShapePath.RoundCap

                    PathAngleArc {
                        centerX: nodeWrapper.nodeWidth / 2.0
                        centerY: nodeWrapper.nodeHeight / 2.0
                        radiusX: Math.max(1.0, (nodeWrapper.nodeWidth - modelData.strokeWidth) / 2.0)
                        radiusY: Math.max(1.0, (nodeWrapper.nodeHeight - modelData.strokeWidth) / 2.0)
                        startAngle: 0
                        sweepAngle: 360
                    }
                }
            }

            Text {
                anchors.fill: parent
                visible: modelData.kind === "text"
                text: modelData.text
                color: modelData.textColor
                font.pixelSize: modelData.fontSize
                verticalAlignment: Text.AlignVCenter
                horizontalAlignment: {
                    if (modelData.textAlign === "left") return Text.AlignLeft
                    if (modelData.textAlign === "right") return Text.AlignRight
                    return Text.AlignHCenter
                }
                wrapMode: Text.WordWrap
            }

            Image {
                anchors.fill: parent
                visible: modelData.kind === "svg" && modelData.svgSource !== ""
                source: modelData.svgSource
                sourceSize.width: Math.max(1, Math.round(nodeWrapper.nodeWidth))
                sourceSize.height: Math.max(1, Math.round(nodeWrapper.nodeHeight))
                fillMode: Image.PreserveAspectFit
                smooth: true
            }

            Shape {
                anchors.fill: parent
                visible: modelData.kind === "line" || modelData.kind === "arrow"
                antialiasing: true

                ShapePath {
                    strokeColor: modelData.strokeColor
                    strokeWidth: modelData.strokeWidth
                    fillColor: "transparent"
                    capStyle: ShapePath.RoundCap
                    startX: 0
                    startY: 0
                    PathLine {
                        x: nodeWrapper.nodeX2 - nodeWrapper.nodeX
                        y: nodeWrapper.nodeY2 - nodeWrapper.nodeY
                    }
                }
            }

            // Arrowhead for arrow primitive
            Canvas {
                id: arrowHeadCanvas
                x: (nodeWrapper.nodeX2 - nodeWrapper.nodeX) - 20
                y: (nodeWrapper.nodeY2 - nodeWrapper.nodeY) - 20
                width: 40
                height: 40
                visible: modelData.kind === "arrow"
                Component.onCompleted: {
                    if (modelData.kind === "arrow") requestPaint()
                }
                onPaint: {
                    var ctx = getContext("2d")
                    ctx.clearRect(0, 0, width, height)
                    var dx = nodeWrapper.nodeX2 - nodeWrapper.nodeX
                    var dy = nodeWrapper.nodeY2 - nodeWrapper.nodeY
                    var len = Math.hypot(dx, dy)
                    if (len < 1e-4) return
                    var ux = dx / len
                    var uy = dy / len
                    var px = -uy
                    var py = ux
                    var tipX = 20
                    var tipY = 20
                    var size = 12
                    var hw = 5.5
                    ctx.beginPath()
                    ctx.fillStyle = modelData.strokeColor
                    ctx.moveTo(tipX, tipY)
                    ctx.lineTo(tipX - ux * size + px * hw, tipY - uy * size + py * hw)
                    ctx.lineTo(tipX - ux * size - px * hw, tipY - uy * size - py * hw)
                    ctx.closePath()
                    ctx.fill()
                }
            }

            Canvas {
                id: freehandCanvas
                x: -12
                y: -12
                width: nodeWrapper.nodeWidth + 24
                height: nodeWrapper.nodeHeight + 24
                visible: modelData.kind === "freehand"

                property string strokeColor: modelData.strokeColor
                property real strokeWidth: modelData.strokeWidth

                Component.onCompleted: {
                    if (modelData.kind === "freehand") {
                        requestPaint()
                    }
                }

                onPaint: {
                    var ctx = getContext("2d")
                    ctx.reset()
                    var pts = nodeWrapper.nodePoints
                    if (!pts || pts.length < 2) return

                    var ox = nodeWrapper.nodeX - 12
                    var oy = nodeWrapper.nodeY - 12

                    ctx.beginPath()
                    ctx.lineCap = "round"
                    ctx.lineJoin = "round"
                    ctx.lineWidth = strokeWidth
                    ctx.strokeStyle = strokeColor
                    ctx.moveTo(pts[0][0] - ox, pts[0][1] - oy)
                    for (var i = 1; i < pts.length - 1; i++) {
                        var midX = (pts[i][0] + pts[i + 1][0]) / 2.0 - ox
                        var midY = (pts[i][1] + pts[i + 1][1]) / 2.0 - oy
                        ctx.quadraticCurveTo(pts[i][0] - ox, pts[i][1] - oy, midX, midY)
                    }
                    var last = pts[pts.length - 1]
                    ctx.lineTo(last[0] - ox, last[1] - oy)
                    ctx.stroke()
                }
            }

            // Selection decoration for bounding-box shapes (resize + rotation handles)
            Item {
                id: selectionOutline
                anchors.fill: parent
                anchors.margins: -5
                visible: modelData.selected && modelData.kind !== "line" && modelData.kind !== "arrow"

                Rectangle {
                    anchors.fill: parent
                    color: "transparent"
                    border.color: "#FACC15"
                    border.width: 2
                    radius: 2
                }

                // Rotation stem + handle
                Rectangle {
                    width: 2
                    height: 18
                    color: "#FACC15"
                    anchors.horizontalCenter: parent.horizontalCenter
                    anchors.bottom: parent.top
                }
                Rectangle {
                    width: 12
                    height: 12
                    radius: 6
                    color: "#38BDF8"
                    border.color: "#0F172A"
                    border.width: 1.5
                    anchors.horizontalCenter: parent.horizontalCenter
                    anchors.bottom: parent.top
                    anchors.bottomMargin: 15
                }

                // Four corner resize handles
                Rectangle {
                    width: 10; height: 10; radius: 2
                    color: "#FACC15"; border.color: "#0F172A"; border.width: 1
                    anchors.left: parent.left; anchors.top: parent.top
                    anchors.leftMargin: -5; anchors.topMargin: -5
                }
                Rectangle {
                    width: 10; height: 10; radius: 2
                    color: "#FACC15"; border.color: "#0F172A"; border.width: 1
                    anchors.right: parent.right; anchors.top: parent.top
                    anchors.rightMargin: -5; anchors.topMargin: -5
                }
                Rectangle {
                    width: 10; height: 10; radius: 2
                    color: "#FACC15"; border.color: "#0F172A"; border.width: 1
                    anchors.left: parent.left; anchors.bottom: parent.bottom
                    anchors.leftMargin: -5; anchors.bottomMargin: -5
                }
                Rectangle {
                    width: 10; height: 10; radius: 2
                    color: "#FACC15"; border.color: "#0F172A"; border.width: 1
                    anchors.right: parent.right; anchors.bottom: parent.bottom
                    anchors.rightMargin: -5; anchors.bottomMargin: -5
                }

                Rectangle {
                    anchors.left: parent.left
                    anchors.bottom: parent.top
                    anchors.bottomMargin: 30
                    color: "#E60F172A"
                    border.color: "#FACC15"
                    border.width: 1
                    radius: 6
                    implicitWidth: badgeText.implicitWidth + 14
                    implicitHeight: badgeText.implicitHeight + 8

                    Text {
                        id: badgeText
                        anchors.centerIn: parent
                        text: modelData.label + " (" + Math.round(nodeWrapper.nodeWidth) + "x" + Math.round(nodeWrapper.nodeHeight) + ")"
                        color: "#FEF08A"
                        font.pixelSize: 11
                        font.weight: Font.Medium
                    }
                }
            }

            // Endpoint handles for selected line / arrow
            Item {
                visible: modelData.selected && (modelData.kind === "line" || modelData.kind === "arrow")
                Rectangle {
                    x: -6; y: -6
                    width: 12; height: 12; radius: 6
                    color: "#FACC15"; border.color: "#0F172A"; border.width: 1.5
                }
                Rectangle {
                    x: (nodeWrapper.nodeX2 - nodeWrapper.nodeX) - 6
                    y: (nodeWrapper.nodeY2 - nodeWrapper.nodeY) - 6
                    width: 12; height: 12; radius: 6
                    color: "#FACC15"; border.color: "#0F172A"; border.width: 1.5
                }
            }
        }
    }

    // Live structured shape placement preview
    Canvas {
        id: liveShapeCanvas
        anchors.fill: parent
        z: 9998
        visible: overlayWindow.isPlacingShape

        onPaint: {
            var ctx = getContext("2d")
            ctx.clearRect(0, 0, width, height)
            if (!overlayWindow.isPlacingShape) return

            var x1 = overlayWindow.shapeStartX
            var y1 = overlayWindow.shapeStartY
            var x2 = overlayWindow.shapeCurX
            var y2 = overlayWindow.shapeCurY
            var tool = appState.activeTool

            ctx.save()
            ctx.lineWidth = 2.5
            ctx.strokeStyle = "#38BDF8"
            ctx.setLineDash([6, 4])

            if (tool === "rectangle") {
                ctx.strokeRect(Math.min(x1, x2), Math.min(y1, y2), Math.abs(x2 - x1), Math.abs(y2 - y1))
            } else if (tool === "ellipse") {
                ctx.beginPath()
                ctx.ellipse(Math.min(x1, x2), Math.min(y1, y2), Math.abs(x2 - x1), Math.abs(y2 - y1))
                ctx.stroke()
            } else if (tool === "line" || tool === "arrow") {
                ctx.beginPath()
                ctx.moveTo(x1, y1)
                ctx.lineTo(x2, y2)
                ctx.stroke()
            }
            ctx.restore()
        }
    }

    // Incremental live freehand stroke preview
    Canvas {
        id: liveStrokeCanvas
        anchors.fill: parent
        z: 9999
        visible: overlayWindow.isDrawingStroke

        property bool clearNext: false

        onPaint: {
            var ctx = getContext("2d")
            if (clearNext) {
                ctx.clearRect(0, 0, width, height)
                clearNext = false
            }
            var pts = overlayWindow.liveStrokePoints
            if (!pts || pts.length < 2) return

            var startIdx = Math.max(0, overlayWindow.lastDrawnIndex)
            if (startIdx >= pts.length - 1) return

            ctx.beginPath()
            ctx.lineCap = "round"
            ctx.lineJoin = "round"
            ctx.lineWidth = 3.5
            ctx.strokeStyle = "#FBBF24"
            ctx.moveTo(pts[startIdx][0], pts[startIdx][1])
            for (var i = startIdx + 1; i < pts.length; i++) {
                ctx.lineTo(pts[i][0], pts[i][1])
            }
            ctx.stroke()
            overlayWindow.lastDrawnIndex = pts.length - 1
        }
    }
}

