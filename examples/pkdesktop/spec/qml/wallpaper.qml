import QtQuick
import QtQuick.Shapes

// Työpöydän taustakuva (Qonduit-isäntä, Desktop): liukuväri hehkuineen tai kuva teeman (spec/theme.xml, luku 9) mukaan. Moduuli lähettää tämän `set_shell_qml`-viestillä
// (target wallpaper, protokolla 13.6). host.data.wallpaper: type (gradient | image), mode (fill | fit | center | tile), from, to, glows [{x, y, radius, color}]
// (x, y ja radius suhteessa ruudun leveyteen ja korkeuteen; säde suhteessa suurempaan sivuun), image (data-URL, kun type on image). Kuvan päälle ei piirretä hehkuja.
// Läpinäkyvä hiirelle; ikkunat ja ikonit piirtyvät tämän päälle. Ilman tätä isäntä piirtää taustan itse.
Item {
    id: root
    readonly property var wp: host.data.wallpaper ? host.data.wallpaper : ({ type: "gradient", mode: "fill", from: "#000000", to: "#000000", glows: [], image: "" })
    readonly property real big: Math.max(width, height)
    readonly property bool showImage: wp.type === "image" && wp.image !== ""

    Shape {   // perusväri: vinosti ylänurkasta alanurkkaan
        anchors.fill: parent
        ShapePath {
            strokeWidth: -1
            fillGradient: LinearGradient {
                x1: 0; y1: 0; x2: root.width; y2: root.height
                GradientStop { position: 0; color: root.wp.from }
                GradientStop { position: 1; color: root.wp.to }
            }
            PathRectangle { x: 0; y: 0; width: root.width; height: root.height }
        }
    }

    Repeater {   // hehkut
        model: root.showImage ? [] : root.wp.glows
        delegate: Shape {
            required property var modelData
            anchors.fill: root
            ShapePath {
                strokeWidth: -1
                fillGradient: RadialGradient {
                    centerX: modelData.x * root.width
                    centerY: modelData.y * root.height
                    centerRadius: Math.max(1, root.big * modelData.radius)
                    focalX: centerX
                    focalY: centerY
                    GradientStop { position: 0; color: modelData.color }
                    GradientStop { position: 1; color: Qt.rgba(Qt.color(modelData.color).r, Qt.color(modelData.color).g, Qt.color(modelData.color).b, 0) }
                }
                PathRectangle { x: 0; y: 0; width: root.width; height: root.height }
            }
        }
    }

    Image {   // kuva
        objectName: "image"
        visible: root.showImage
        anchors.fill: parent
        source: root.showImage ? root.wp.image : ""
        fillMode: root.wp.mode === "fit" ? Image.PreserveAspectFit : root.wp.mode === "tile" ? Image.Tile : root.wp.mode === "center" ? Image.Pad : Image.PreserveAspectCrop
        horizontalAlignment: Image.AlignHCenter
        verticalAlignment: Image.AlignVCenter
        smooth: true
    }
}
