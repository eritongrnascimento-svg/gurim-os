/* Gurim OS: lista de etapas do instalador, com o fio de destaque na etapa atual. */
import QtQuick 2.15
import QtQuick.Layouts 1.15
import io.calamares.ui 1.0
import io.calamares.core 1.0

Rectangle {
    id: lado
    color: "#0A1430"
    implicitWidth: 224; width: 224; height: parent ? parent.height : 680
    Rectangle { anchors.right: parent.right; width: 1; height: parent.height; color: Qt.rgba(1, 1, 1, 0.09) }
    ColumnLayout {
        anchors.fill: parent; spacing: 0
        RowLayout {
            Layout.margins: 18; Layout.bottomMargin: 14; spacing: 12
            Image { source: "file:/" + Branding.imagePath(Branding.ProductLogo); sourceSize.width: 80; sourceSize.height: 80; Layout.preferredWidth: 40; Layout.preferredHeight: 40; fillMode: Image.PreserveAspectFit }
            Column {
                Text { text: Branding.string(Branding.ProductName); color: "white"; font.pixelSize: 18; font.weight: Font.Bold }
                Text { text: Branding.string(Branding.Version); color: "#B9C0D2"; font.family: "JetBrains Mono"; font.pixelSize: 11 }
            }
        }
        Text { text: "INSTALAÇÃO"; color: "#97A0B8"; font.family: "JetBrains Mono"; font.pixelSize: 11; font.letterSpacing: 2; Layout.leftMargin: 18; Layout.topMargin: 6; Layout.bottomMargin: 8 }
        Repeater {
            model: ViewManager
            Rectangle {
                readonly property bool atual: index === ViewManager.currentStepIndex
                readonly property bool feita: index < ViewManager.currentStepIndex
                Layout.fillWidth: true; Layout.rightMargin: 1; implicitHeight: 38
                color: atual ? Qt.rgba(1, 1, 1, 0.08) : "transparent"
                Rectangle { width: 3; height: parent.height; color: "#F6B800"; visible: atual }
                RowLayout {
                    anchors.fill: parent; anchors.leftMargin: 18; anchors.rightMargin: 12; spacing: 12
                    Rectangle {
                        width: 8; height: 8; radius: 4
                        color: atual || feita ? "#F6B800" : "transparent"; border.width: 1; border.color: atual || feita ? "#F6B800" : Qt.rgba(1, 1, 1, 0.45)
                    }
                    Text { text: display; color: atual ? "white" : feita ? "#E8ECF6" : "#B9C0D2"; font.pixelSize: 14; font.weight: atual ? Font.DemiBold : Font.Normal; elide: Text.ElideRight; Layout.fillWidth: true }
                }
            }
        }
        Item { Layout.fillHeight: true }
    }
}
