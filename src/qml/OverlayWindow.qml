import QtQuick
import QtQuick.Window
import QtQuick.Shapes

Window {
    id: overlayWindow
    objectName: "overlayWindow"
    visible: appState.overlayVisible
    color: "transparent"
    flags: Qt.Window | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus

    Shortcut { sequence: "Escape"; onActivated: sceneController.handleEscape() }
    Shortcut { sequence: "1"; onActivated: overlayManager.selectTool("select") }
    Shortcut { sequence: "2"; onActivated: overlayManager.setLassoSelectMode(!appState.lassoSelectMode) }
    Shortcut { sequence: "3"; onActivated: overlayManager.selectTool("rectangle") }
    Shortcut { sequence: "4"; onActivated: overlayManager.selectTool("ellipse") }
    Shortcut { sequence: "5"; onActivated: overlayManager.selectTool("line") }
    Shortcut { sequence: "6"; onActivated: overlayManager.selectTool("arrow") }
    Shortcut { sequence: "7"; onActivated: overlayManager.selectTool("dotted") }
    Shortcut { sequence: "8"; onActivated: overlayManager.selectTool("freehand") }
    Shortcut { sequence: "9"; onActivated: overlayManager.selectTool("passthrough") }
    Shortcut { sequence: StandardKey.Undo; onActivated: sceneController.undo() }
    Shortcut { sequence: "Ctrl+Shift+Z"; onActivated: sceneController.redo() }
    Shortcut { sequence: "Ctrl+Y"; onActivated: sceneController.arrangeToGrid() }
    Shortcut { sequence: StandardKey.Cut; onActivated: sceneController.cutSelected() }
    Shortcut { sequence: StandardKey.Delete; onActivated: sceneController.deleteSelected() }
    Shortcut { sequence: StandardKey.Copy; onActivated: sceneController.copySelected() }
    Shortcut { sequence: StandardKey.Paste; onActivated: sceneController.pasteClipboard() }
    Shortcut { sequence: "Ctrl+D"; onActivated: sceneController.duplicateSelected() }
    Shortcut { sequence: "Ctrl+E"; onActivated: sceneController.connectSelected(true) }
    Shortcut { sequence: "Ctrl+Shift+E"; onActivated: sceneController.connectSelected(false) }

    property bool isDrawingStroke: false
    property var liveStrokePoints: []
    property int lastDrawnIndex: 0

    property bool isPlacingShape: false
    property real shapeStartX: 0
    property real shapeStartY: 0
    property real shapeCurX: 0
    property real shapeCurY: 0

    property bool isPullingCable: false
    property real pullFixedX: 0
    property real pullFixedY: 0
    property real pullCurX: 0
    property real pullCurY: 0
    property bool pullArrowhead: false
    property bool pullDashed: false

    property bool isMarqueeSelecting: false
    property bool isLassoSelecting: false
    property bool hoveringRotate: false
    property string hoveringResize: ""
    property real hoverX: 0
    property real hoverY: 0
    property var lassoPoints: []
    property bool marqueeAdd: false
    property bool marqueeToggleOnClick: false
    property real marqueeStartX: 0
    property real marqueeStartY: 0
    property real marqueeCurX: 0
    property real marqueeCurY: 0


    // Optional canvas background (transparent by default; dark grey when enabled)
    Rectangle {
        id: canvasBackdrop
        anchors.fill: parent
        z: -1000
        color: appState.backgroundEnabled ? appState.backgroundColor : "transparent"
        opacity: appState.backgroundEnabled ? appState.backgroundOpacity : 1.0
    }

    MouseArea {
        id: overlayMouseArea
        anchors.fill: parent
        enabled: appState.overlayVisible && !appState.isPassThrough
        acceptedButtons: Qt.LeftButton
        hoverEnabled: true
        cursorShape: {
            if (appState.isPassThrough) return Qt.ArrowCursor
            if (overlayWindow.hoveringResize === "ns") return Qt.SizeVerCursor
            if (overlayWindow.hoveringResize === "ew") return Qt.SizeHorCursor
            if (overlayWindow.hoveringResize === "nwse") return Qt.SizeFDiagCursor
            if (overlayWindow.hoveringResize === "nesw") return Qt.SizeBDiagCursor
            if (overlayWindow.hoveringRotate) return Qt.OpenHandCursor
            if (appState.isFreehand) return Qt.PointingHandCursor
            return Qt.CrossCursor
        }

        function constrainShapePoint(x1, y1, mx, my, tool, shiftHeld, ctrlHeld) {
            if (tool === "rectangle" || tool === "ellipse") {
                if (shiftHeld) {
                    var side = Math.max(Math.abs(mx - x1), Math.abs(my - y1))
                    return [
                        x1 + (mx >= x1 ? side : -side),
                        y1 + (my >= y1 ? side : -side)
                    ]
                }
                return [mx, my]
            }
            if (tool === "line" || tool === "arrow" || tool === "dotted" || tool === "freehand") {
                if (shiftHeld && ctrlHeld) {
                    return [x1, my] // Vertical line
                }
                if (shiftHeld) {
                    return [mx, y1] // Horizontal line
                }
            }
            return [mx, my]
        }

        onPressed: function(mouse) {
            var ctrlHeld = (mouse.modifiers & Qt.ControlModifier) !== 0
            var shiftHeld = (mouse.modifiers & Qt.ShiftModifier) !== 0
            var altHeld = (mouse.modifiers & Qt.AltModifier) !== 0

            // Alt+Drag in any shape tool or select tool duplicates and drags the duplicate
            if (altHeld) {
                if (sceneController.beginAltDuplicateDrag(mouse.x, mouse.y)) {
                    return
                }
            }

            // Select mode: normal drag -> marquee (or move if on selected shape/handle); Ctrl+drag -> add to marquee
            if (appState.isSelectMode) {
                if (ctrlHeld) {
                    if (appState.lassoSelectMode) {
                        overlayWindow.isLassoSelecting = true
                        overlayWindow.marqueeAdd = true
                        overlayWindow.marqueeToggleOnClick = true
                        overlayWindow.lassoPoints = [[mouse.x, mouse.y]]
                    } else {
                        overlayWindow.isMarqueeSelecting = true
                        overlayWindow.marqueeAdd = true
                        overlayWindow.marqueeToggleOnClick = true
                        overlayWindow.marqueeStartX = mouse.x
                        overlayWindow.marqueeStartY = mouse.y
                        overlayWindow.marqueeCurX = mouse.x
                        overlayWindow.marqueeCurY = mouse.y
                    }
                    sceneController.beginMarqueeSelection(overlayWindow.marqueeAdd)
                    liveShapeCanvas.requestPaint()
                    return
                }
                if (shiftHeld) {
                    sceneController.trySelectOrEditAt(mouse.x, mouse.y, false)
                    return
                }
                if (sceneController.trySelectOrEditAt(mouse.x, mouse.y, false)) {
                    return
                }
                if (appState.lassoSelectMode) {
                    overlayWindow.isLassoSelecting = true
                    overlayWindow.marqueeAdd = false
                    overlayWindow.marqueeToggleOnClick = false
                    overlayWindow.lassoPoints = [[mouse.x, mouse.y]]
                } else {
                    overlayWindow.isMarqueeSelecting = true
                    overlayWindow.marqueeAdd = false
                    overlayWindow.marqueeToggleOnClick = false
                    overlayWindow.marqueeStartX = mouse.x
                    overlayWindow.marqueeStartY = mouse.y
                    overlayWindow.marqueeCurX = mouse.x
                    overlayWindow.marqueeCurY = mouse.y
                }
                sceneController.beginMarqueeSelection(overlayWindow.marqueeAdd)
                liveShapeCanvas.requestPaint()
                return
            }

            // Ctrl+drag (without Shift) in drawing tools -> add to marquee
            if (ctrlHeld && !shiftHeld) {
                overlayWindow.isMarqueeSelecting = true
                overlayWindow.marqueeAdd = true
                overlayWindow.marqueeToggleOnClick = true
                overlayWindow.marqueeStartX = mouse.x
                overlayWindow.marqueeStartY = mouse.y
                overlayWindow.marqueeCurX = mouse.x
                overlayWindow.marqueeCurY = mouse.y
                sceneController.beginMarqueeSelection(true)
                liveShapeCanvas.requestPaint()
                return
            }

            if (appState.isFreehand) {
                overlayWindow.isDrawingStroke = true
                overlayWindow.liveStrokePoints = [[mouse.x, mouse.y]]
                overlayWindow.lastDrawnIndex = 0
                liveStrokeCanvas.clearNext = true
                liveStrokeCanvas.requestPaint()
                return
            }

            var pullInfo = sceneController.tryBeginConnectorPull(mouse.x, mouse.y)
            if (pullInfo && pullInfo.length === 4) {
                overlayWindow.isPullingCable = true
                overlayWindow.pullFixedX = pullInfo[0]
                overlayWindow.pullFixedY = pullInfo[1]
                overlayWindow.pullArrowhead = pullInfo[2]
                overlayWindow.pullDashed = pullInfo[3]
                overlayWindow.pullCurX = mouse.x
                overlayWindow.pullCurY = mouse.y
                liveShapeCanvas.requestPaint()
                return
            }

            if (appState.isConnectorTool) {
                overlayWindow.isPlacingShape = true
                overlayWindow.shapeStartX = mouse.x
                overlayWindow.shapeStartY = mouse.y
                overlayWindow.shapeCurX = mouse.x
                overlayWindow.shapeCurY = mouse.y
                liveShapeCanvas.requestPaint()
            } else if (appState.isShapeTool) {
                // Shift+drag forces symmetrical shape creation; normal click on existing shape selects it
                if (!shiftHeld && sceneController.trySelectOrEditAt(mouse.x, mouse.y, false)) {
                    overlayWindow.isPlacingShape = false
                } else {
                    overlayWindow.isPlacingShape = true
                    overlayWindow.shapeStartX = mouse.x
                    overlayWindow.shapeStartY = mouse.y
                    overlayWindow.shapeCurX = mouse.x
                    overlayWindow.shapeCurY = mouse.y
                    liveShapeCanvas.requestPaint()
                }
            } else {
                sceneController.beginOverlayPointer(mouse.x, mouse.y, false)
            }
        }

        onPositionChanged: function(mouse) {
            if (!pressed) {
                overlayWindow.hoverX = mouse.x
                overlayWindow.hoverY = mouse.y
                overlayWindow.hoveringResize = sceneController.getResizeCursorAt(mouse.x, mouse.y)
                overlayWindow.hoveringRotate = (overlayWindow.hoveringResize === "") && sceneController.isRotationZoneAt(mouse.x, mouse.y)
                return
            }
            var ctrlHeld = (mouse.modifiers & Qt.ControlModifier) !== 0
            var shiftHeld = (mouse.modifiers & Qt.ShiftModifier) !== 0

            if (overlayWindow.isLassoSelecting) {
                overlayWindow.lassoPoints.push([mouse.x, mouse.y])
                sceneController.updateLassoSelection(overlayWindow.lassoPoints, overlayWindow.marqueeAdd)
                liveShapeCanvas.requestPaint()
            } else if (overlayWindow.isMarqueeSelecting) {
                overlayWindow.marqueeCurX = mouse.x
                overlayWindow.marqueeCurY = mouse.y
                sceneController.updateMarqueeSelection(
                    overlayWindow.marqueeStartX,
                    overlayWindow.marqueeStartY,
                    mouse.x,
                    mouse.y,
                    overlayWindow.marqueeAdd
                )
                liveShapeCanvas.requestPaint()
            } else if (overlayWindow.isPullingCable) {
                overlayWindow.pullCurX = mouse.x
                overlayWindow.pullCurY = mouse.y
                liveShapeCanvas.requestPaint()
            } else if (overlayWindow.isDrawingStroke) {
                var pts = overlayWindow.liveStrokePoints
                if (shiftHeld && pts.length > 0) {
                    var startPt = pts[0]
                    var c = constrainShapePoint(startPt[0], startPt[1], mouse.x, mouse.y, "freehand", shiftHeld, ctrlHeld)
                    overlayWindow.liveStrokePoints = [startPt, c]
                    overlayWindow.lastDrawnIndex = 0
                    liveStrokeCanvas.clearNext = true
                    liveStrokeCanvas.requestPaint()
                    return
                }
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
                var snapped = constrainShapePoint(
                    overlayWindow.shapeStartX,
                    overlayWindow.shapeStartY,
                    mouse.x,
                    mouse.y,
                    appState.activeTool,
                    shiftHeld,
                    ctrlHeld
                )
                overlayWindow.shapeCurX = snapped[0]
                overlayWindow.shapeCurY = snapped[1]
                liveShapeCanvas.requestPaint()
            } else {
                sceneController.updateOverlayPointer(mouse.x, mouse.y, shiftHeld)
            }
        }

        onReleased: function(mouse) {
            var ctrlHeld = (mouse.modifiers & Qt.ControlModifier) !== 0
            var shiftHeld = (mouse.modifiers & Qt.ShiftModifier) !== 0

            if (overlayWindow.isLassoSelecting) {
                overlayWindow.isLassoSelecting = false
                liveShapeCanvas.requestPaint()
                sceneController.commitLassoSelection(
                    overlayWindow.lassoPoints,
                    overlayWindow.marqueeAdd,
                    overlayWindow.marqueeToggleOnClick
                )
                overlayWindow.lassoPoints = []
            } else if (overlayWindow.isMarqueeSelecting) {
                overlayWindow.isMarqueeSelecting = false
                liveShapeCanvas.requestPaint()
                sceneController.commitMarqueeSelection(
                    overlayWindow.marqueeStartX,
                    overlayWindow.marqueeStartY,
                    mouse.x,
                    mouse.y,
                    overlayWindow.marqueeAdd,
                    overlayWindow.marqueeToggleOnClick
                )
            } else if (overlayWindow.isPullingCable) {
                overlayWindow.isPullingCable = false
                liveShapeCanvas.requestPaint()
                sceneController.endConnectorPull(mouse.x, mouse.y)
            } else if (overlayWindow.isDrawingStroke) {
                var pts = overlayWindow.liveStrokePoints
                if (shiftHeld && pts.length > 0) {
                    var startPt = pts[0]
                    var c = constrainShapePoint(startPt[0], startPt[1], mouse.x, mouse.y, "freehand", shiftHeld, ctrlHeld)
                    pts = [startPt, c]
                }
                if (pts.length >= 2) {
                    sceneController.commitFreehandStroke(pts)
                } else {
                    sceneController.beginOverlayPointer(mouse.x, mouse.y, false)
                    sceneController.endOverlayPointer(mouse.x, mouse.y)
                }
                overlayWindow.isDrawingStroke = false
                overlayWindow.liveStrokePoints = []
                overlayWindow.lastDrawnIndex = 0
                liveStrokeCanvas.clearNext = true
                liveStrokeCanvas.requestPaint()
            } else if (overlayWindow.isPlacingShape) {
                var snapped = constrainShapePoint(
                    overlayWindow.shapeStartX,
                    overlayWindow.shapeStartY,
                    mouse.x,
                    mouse.y,
                    appState.activeTool,
                    shiftHeld,
                    ctrlHeld
                )
                overlayWindow.isPlacingShape = false
                liveShapeCanvas.requestPaint()
                sceneController.commitStructuredShape(
                    appState.activeTool,
                    overlayWindow.shapeStartX,
                    overlayWindow.shapeStartY,
                    snapped[0],
                    snapped[1]
                )
            } else {
                sceneController.endOverlayPointer(mouse.x, mouse.y)
            }
        }
    }


    // Figma-style corner rotation indicator near cursor when hovering outer corner zones
    Rectangle {
        visible: overlayWindow.hoveringRotate && !appState.isPassThrough
        x: overlayWindow.hoverX + 12
        y: overlayWindow.hoverY - 24
        width: 22
        height: 22
        radius: 11
        z: 10000
        color: "#E60F172A"
        border.color: "#38BDF8"
        border.width: 1
        Text {
            anchors.centerIn: parent
            text: "↻"
            color: "#38BDF8"
            font.pixelSize: 13
            font.bold: true
        }
    }

    // Persistent single-canvas Connectors layer (zero Repeater rebuild flicker during drag)
    Canvas {
        id: connectorsCanvas
        anchors.fill: parent
        z: 500
        property var connectorList: sceneController.connectors
        property var connAnimProgress: ({})

        Component.onCompleted: requestPaint()

        Connections {
            target: sceneController
            function onConnectorsChanged() {
                connectorsCanvas.connectorList = sceneController.connectors
                connectorsCanvas.requestPaint()
            }
            function onConnectorsLiveUpdated(list) {
                connectorsCanvas.connectorList = list
                connectorsCanvas.requestPaint()
            }
            function onConnectorAnimationUpdated(progMap) {
                var copy = Object.assign({}, connectorsCanvas.connAnimProgress)
                for (var k in progMap) {
                    if (progMap[k] >= 0.999) delete copy[k]
                    else copy[k] = progMap[k]
                }
                connectorsCanvas.connAnimProgress = copy
                connectorsCanvas.requestPaint()
            }
        }

        onPaint: {
            var ctx = getContext("2d")
            ctx.clearRect(0, 0, width, height)
            var list = connectorList
            if (!list) return

            for (var idx = 0; idx < list.length; idx++) {
                var connData = list[idx]
                if (!connData.visible) continue
                var pts = connData.points
                if (!pts || pts.length < 2) continue
                var animP = connectorsCanvas.connAnimProgress[connData.id]
                if (animP === undefined) animP = 1.0
                if (animP <= 0.01) continue

                ctx.save()
                ctx.globalAlpha = connData.opacity * Math.min(1.0, animP * 1.25)
                ctx.beginPath()
                ctx.lineCap = "round"
                ctx.lineJoin = "round"
                ctx.lineWidth = connData.selected ? connData.strokeWidth + 1.2 : connData.strokeWidth
                ctx.strokeStyle = connData.selected ? "#FACC15" : connData.strokeColor
                if (connData.dashed) {
                    ctx.setLineDash([7, 6])
                }
                ctx.moveTo(pts[0][0], pts[0][1])

                if (connData.style === "curved" && pts.length === 4) {
                    if (animP >= 0.999) {
                        ctx.bezierCurveTo(pts[1][0], pts[1][1], pts[2][0], pts[2][1], pts[3][0], pts[3][1])
                    } else {
                        var segs = 16
                        var maxSeg = Math.max(1, Math.round(segs * animP))
                        for (var si = 1; si <= maxSeg; si++) {
                            var t = si / segs
                            var u = 1.0 - t
                            var bx = u*u*u*pts[0][0] + 3*u*u*t*pts[1][0] + 3*u*t*t*pts[2][0] + t*t*t*pts[3][0]
                            var by = u*u*u*pts[0][1] + 3*u*u*t*pts[1][1] + 3*u*t*t*pts[2][1] + t*t*t*pts[3][1]
                            ctx.lineTo(bx, by)
                        }
                    }
                } else {
                    for (var i = 1; i < pts.length; i++) {
                        if (animP >= 0.999) {
                            ctx.lineTo(pts[i][0], pts[i][1])
                        } else {
                            var px = pts[i-1][0] + (pts[i][0] - pts[i-1][0]) * animP
                            var py = pts[i-1][1] + (pts[i][1] - pts[i-1][1]) * animP
                            ctx.lineTo(px, py)
                        }
                    }
                }
                ctx.stroke()
                ctx.restore()

                if (animP > 0.85 && connData.arrowhead && connData.arrowPoints && connData.arrowPoints.length === 3) {
                    var ap = connData.arrowPoints
                    ctx.save()
                    ctx.globalAlpha = connData.opacity
                    ctx.beginPath()
                    ctx.fillStyle = connData.selected ? "#FACC15" : connData.strokeColor
                    ctx.moveTo(ap[0][0], ap[0][1])
                    ctx.lineTo(ap[1][0], ap[1][1])
                    ctx.lineTo(ap[2][0], ap[2][1])
                    ctx.closePath()
                    ctx.fill()
                    ctx.restore()
                }

                if (connData.selected) {
                    var pStart = pts[0]
                    var pEnd = pts[pts.length - 1]
                    ctx.save()
                    ctx.lineWidth = 2
                    ctx.strokeStyle = "#0F172A"
                    ctx.fillStyle = "#FACC15"
                    ctx.beginPath()
                    ctx.arc(pStart[0], pStart[1], 7, 0, Math.PI * 2)
                    ctx.fill()
                    ctx.stroke()

                    ctx.fillStyle = "#38BDF8"
                    ctx.beginPath()
                    ctx.arc(pEnd[0], pEnd[1], 7, 0, Math.PI * 2)
                    ctx.fill()
                    ctx.stroke()
                    ctx.restore()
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
            property real animProgress: 1.0
            property real animOpacityMul: 1.0
            property real animDx: 0.0
            property real animDy: 0.0
            property real animScale: 1.0
            property real animRotation: 0.0
            property string animType: ""

            x: nodeX + animDx
            y: nodeY + animDy
            width: Math.max(1, nodeWidth)
            height: Math.max(1, nodeHeight)
            z: modelData.zIndex
            visible: modelData.visible
            opacity: modelData.opacity * animOpacityMul
            scale: animScale
            transformOrigin: Item.Center
            rotation: ((modelData.kind === "line" || modelData.kind === "arrow") ? 0 : nodeRotation) + animRotation

            onModelDataChanged: {
                nodeX = modelData.x
                nodeY = modelData.y
                nodeWidth = modelData.width
                nodeHeight = modelData.height
                nodeX2 = modelData.x2
                nodeY2 = modelData.y2
                nodeRotation = modelData.rotation
                nodePoints = modelData.points
                if (modelData.kind === "freehand") freehandCanvas.requestPaint()
                if (modelData.kind === "arrow") arrowHeadCanvas.requestPaint()
            }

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
                function onNodeAnimationUpdated(nodeId, prog, opMul, dx, dy, sc, rotDeg, atype) {
                    if (nodeId !== nodeWrapper.modelData.id) return
                    nodeWrapper.animProgress = prog
                    nodeWrapper.animOpacityMul = opMul
                    nodeWrapper.animDx = dx
                    nodeWrapper.animDy = dy
                    nodeWrapper.animScale = sc
                    nodeWrapper.animRotation = rotDeg
                    nodeWrapper.animType = atype
                    if (nodeWrapper.modelData.kind === "freehand") freehandCanvas.requestPaint()
                    if (nodeWrapper.modelData.kind === "arrow") arrowHeadCanvas.requestPaint()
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
                        sweepAngle: 360.0 * nodeWrapper.animProgress
                    }
                }
            }

            Text {
                anchors.fill: parent
                visible: modelData.kind === "text"
                text: nodeWrapper.animProgress >= 0.999 ? modelData.text : modelData.text.slice(0, Math.max(0, Math.ceil(modelData.text.length * nodeWrapper.animProgress)))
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

            Item {
                anchors.top: parent.top
                anchors.bottom: parent.bottom
                anchors.left: parent.left
                width: parent.width * nodeWrapper.animProgress
                clip: true
                visible: modelData.kind === "svg" && modelData.svgSource !== ""

                Image {
                    width: nodeWrapper.width
                    height: nodeWrapper.height
                    source: modelData.svgSource
                    sourceSize.width: Math.max(1, Math.round(nodeWrapper.nodeWidth))
                    sourceSize.height: Math.max(1, Math.round(nodeWrapper.nodeHeight))
                    fillMode: Image.PreserveAspectFit
                    smooth: true
                }
            }

            Shape {
                anchors.fill: parent
                visible: modelData.kind === "line" || modelData.kind === "arrow"
                antialiasing: true

                ShapePath {
                    strokeColor: modelData.strokeColor
                    strokeWidth: modelData.strokeWidth
                    strokeStyle: modelData.dashed ? ShapePath.DashLine : ShapePath.SolidLine
                    fillColor: "transparent"
                    capStyle: ShapePath.RoundCap
                    startX: 0
                    startY: 0
                    PathLine {
                        x: (nodeWrapper.nodeX2 - nodeWrapper.nodeX) * nodeWrapper.animProgress
                        y: (nodeWrapper.nodeY2 - nodeWrapper.nodeY) * nodeWrapper.animProgress
                    }
                }
            }

            Canvas {
                id: arrowHeadCanvas
                x: (nodeWrapper.nodeX2 - nodeWrapper.nodeX) - 20
                y: (nodeWrapper.nodeY2 - nodeWrapper.nodeY) - 20
                width: 40
                height: 40
                visible: modelData.kind === "arrow" && nodeWrapper.animProgress > 0.85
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
                    var maxPts = nodeWrapper.animProgress >= 0.999 ? pts.length : Math.max(2, Math.round(pts.length * nodeWrapper.animProgress))
                    ctx.moveTo(pts[0][0] - ox, pts[0][1] - oy)
                    for (var i = 1; i < maxPts - 1; i++) {
                        var midX = (pts[i][0] + pts[i + 1][0]) / 2.0 - ox
                        var midY = (pts[i][1] + pts[i + 1][1]) / 2.0 - oy
                        ctx.quadraticCurveTo(pts[i][0] - ox, pts[i][1] - oy, midX, midY)
                    }
                    var last = pts[maxPts - 1]
                    ctx.lineTo(last[0] - ox, last[1] - oy)
                    ctx.stroke()
                }
            }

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

    // Live shape placement & cable-pull preview
    Canvas {
        id: liveShapeCanvas
        anchors.fill: parent
        z: 9998
        visible: overlayWindow.isPlacingShape || overlayWindow.isPullingCable || overlayWindow.isMarqueeSelecting || overlayWindow.isLassoSelecting

        onPaint: {
            var ctx = getContext("2d")
            ctx.clearRect(0, 0, width, height)

            if (overlayWindow.isLassoSelecting) {
                var lpts = overlayWindow.lassoPoints
                if (lpts && lpts.length >= 2) {
                    ctx.save()
                    ctx.fillStyle = "rgba(56, 189, 248, 0.14)"
                    ctx.strokeStyle = "#38BDF8"
                    ctx.lineWidth = 1.5
                    ctx.setLineDash([5, 4])
                    ctx.beginPath()
                    ctx.moveTo(lpts[0][0], lpts[0][1])
                    for (var li = 1; li < lpts.length; li++) {
                        ctx.lineTo(lpts[li][0], lpts[li][1])
                    }
                    ctx.closePath()
                    ctx.fill()
                    ctx.stroke()
                    ctx.restore()
                }
                return
            }
            if (overlayWindow.isMarqueeSelecting) {
                var mx = Math.min(overlayWindow.marqueeStartX, overlayWindow.marqueeCurX)
                var my = Math.min(overlayWindow.marqueeStartY, overlayWindow.marqueeCurY)
                var mw = Math.abs(overlayWindow.marqueeCurX - overlayWindow.marqueeStartX)
                var mh = Math.abs(overlayWindow.marqueeCurY - overlayWindow.marqueeStartY)
                ctx.save()
                ctx.fillStyle = "rgba(56, 189, 248, 0.14)"
                ctx.strokeStyle = "#38BDF8"
                ctx.lineWidth = 1.5
                ctx.setLineDash([5, 4])
                ctx.fillRect(mx, my, mw, mh)
                ctx.strokeRect(mx, my, mw, mh)
                ctx.restore()
                return
            }

            if (overlayWindow.isPullingCable) {
                ctx.save()
                ctx.lineWidth = 2.5
                ctx.strokeStyle = "#FACC15"
                if (overlayWindow.pullDashed) ctx.setLineDash([7, 6])
                ctx.beginPath()
                ctx.moveTo(overlayWindow.pullFixedX, overlayWindow.pullFixedY)
                ctx.lineTo(overlayWindow.pullCurX, overlayWindow.pullCurY)
                ctx.stroke()
                ctx.restore()
                return
            }

            if (!overlayWindow.isPlacingShape) return

            var x1 = overlayWindow.shapeStartX
            var y1 = overlayWindow.shapeStartY
            var x2 = overlayWindow.shapeCurX
            var y2 = overlayWindow.shapeCurY
            var tool = appState.activeTool

            ctx.save()
            ctx.lineWidth = 2.5
            ctx.strokeStyle = "#38BDF8"
            ctx.setLineDash(tool === "dotted" ? [7, 6] : [6, 4])

            if (tool === "rectangle") {
                ctx.strokeRect(Math.min(x1, x2), Math.min(y1, y2), Math.abs(x2 - x1), Math.abs(y2 - y1))
            } else if (tool === "ellipse") {
                ctx.beginPath()
                ctx.ellipse(Math.min(x1, x2), Math.min(y1, y2), Math.abs(x2 - x1), Math.abs(y2 - y1))
                ctx.stroke()
            } else if (tool === "line" || tool === "arrow" || tool === "dotted") {
                ctx.beginPath()
                ctx.moveTo(x1, y1)
                ctx.lineTo(x2, y2)
                ctx.stroke()
            }
            ctx.restore()
        }
    }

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
