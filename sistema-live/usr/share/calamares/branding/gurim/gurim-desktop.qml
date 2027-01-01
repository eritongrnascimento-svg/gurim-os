/* Gurim OS: escolha da área de trabalho (módulo packagechooserq@desktop do Calamares). */
import QtQuick 2.15
import QtQuick.Layouts 1.15

Rectangle {
    id: raiz
    color: "#0A1430"
    readonly property color texto: "#E8ECF6"
    readonly property color suave: "#B9C0D2"
    readonly property color destaque: "#F6B800"
    readonly property string escolha: config.packageChoice
    function onActivate() { (escolha === "KDE Plasma" ? plasma : gde).forceActiveFocus() }
    function onLeave() {}

    component Miniatura: Rectangle {      // desenho de uma área de trabalho: barra, janela e dock
        property color cor: "#4F7BD9"
        property bool ilha: false
        color: Qt.rgba(cor.r, cor.g, cor.b, 0.16); radius: 3; clip: true
        Rectangle { width: parent.width; height: 9; color: Qt.rgba(0, 0, 0, 0.30); visible: ilha }
        Rectangle { visible: ilha; anchors.horizontalCenter: parent.horizontalCenter; y: 3; width: 64; height: 13; radius: 7; color: "#050A18"; border.width: 1; border.color: Qt.rgba(1, 1, 1, 0.18) }
        Rectangle {
            anchors.centerIn: parent; anchors.verticalCenterOffset: -2
            width: parent.width * 0.52; height: parent.height * 0.50; radius: 4
            color: "#0F1A36"; border.width: 1; border.color: Qt.rgba(1, 1, 1, 0.20)
            Row { x: 8; y: 6; spacing: 4; Repeater { model: ["#F5B400", "#3FC44C", "#F2524B"]; Rectangle { width: 5; height: 5; radius: 3; color: modelData } } }
            Column { x: 10; y: 20; spacing: 6; Repeater { model: [0.72, 0.50, 0.62]; Rectangle { width: 120 * modelData; height: 4; radius: 2; color: Qt.rgba(1, 1, 1, 0.20) } } }
        }
        Rectangle {
            anchors.horizontalCenter: parent.horizontalCenter; anchors.bottom: parent.bottom; anchors.bottomMargin: ilha ? 6 : 0
            width: ilha ? 112 : parent.width; height: 17; radius: ilha ? 5 : 0
            color: Qt.rgba(0, 0, 0, 0.34); border.width: ilha ? 1 : 0; border.color: Qt.rgba(1, 1, 1, 0.16)
            Row {
                spacing: 6; anchors.verticalCenter: parent.verticalCenter; x: ilha ? (parent.width - width) / 2 : 8
                Repeater { model: 5; Rectangle { width: 10; height: 10; radius: 3; color: index === 0 ? cor : Qt.rgba(1, 1, 1, 0.28) } }
            }
        }
    }

    component Cartao: Rectangle {
        id: c
        property string valor
        property string nome
        property string sub
        property string selo
        property string resumo
        property var pontos: []
        property alias cor: mini.cor
        property alias ilha: mini.ilha
        readonly property bool marcado: raiz.escolha === valor
        Layout.fillWidth: true; Layout.fillHeight: true; Layout.preferredWidth: 1
        radius: 4
        color: marcado ? Qt.rgba(0.965, 0.722, 0, 0.09) : Qt.rgba(1, 1, 1, area.containsMouse ? 0.08 : 0.045)
        border.width: marcado || activeFocus ? 2 : 1
        border.color: marcado ? raiz.destaque : activeFocus ? "#8FB0F5" : Qt.rgba(1, 1, 1, 0.18)
        activeFocusOnTab: true
        Accessible.role: Accessible.RadioButton
        Accessible.name: nome + ", " + sub + ". " + selo + ". " + resumo
        Accessible.checked: marcado
        function escolher() { config.packageChoice = valor; forceActiveFocus() }
        Keys.onSpacePressed: escolher()
        Keys.onLeftPressed: gde.escolher()
        Keys.onRightPressed: plasma.escolher()
        MouseArea { id: area; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: c.escolher() }

        ColumnLayout {
            anchors.fill: parent; anchors.margins: 14; spacing: 8
            Miniatura { id: mini; Layout.fillWidth: true; Layout.preferredHeight: Math.max(90, Math.min(240, c.height * 0.47)) }
            RowLayout {
                Layout.topMargin: 4; Layout.fillWidth: true
                Text { text: c.selo; color: c.marcado ? raiz.destaque : raiz.suave; font.family: "JetBrains Mono"; font.pixelSize: 11; font.letterSpacing: 1.6; font.capitalization: Font.AllUppercase; Layout.fillWidth: true }
                Rectangle {
                    width: 18; height: 18; radius: 9; color: "transparent"; border.width: c.marcado ? 2 : 1; border.color: c.marcado ? raiz.destaque : Qt.rgba(1, 1, 1, 0.40)
                    Rectangle { anchors.centerIn: parent; width: 8; height: 8; radius: 4; color: raiz.destaque; visible: c.marcado }
                }
            }
            Text { text: c.nome; color: "white"; font.pixelSize: 22; font.weight: Font.Bold; Layout.fillWidth: true; wrapMode: Text.WordWrap }
            Text { text: c.sub; color: raiz.suave; font.pixelSize: 13; Layout.fillWidth: true; wrapMode: Text.WordWrap }
            Text { text: c.resumo; color: raiz.texto; font.pixelSize: 14; lineHeight: 1.2; Layout.fillWidth: true; Layout.topMargin: 2; wrapMode: Text.WordWrap }
            Repeater {
                model: c.pontos
                RowLayout {
                    Layout.fillWidth: true; spacing: 8
                    Rectangle { width: 5; height: 5; radius: 1; color: raiz.destaque; Layout.alignment: Qt.AlignTop; Layout.topMargin: 7 }
                    Text { text: modelData; color: raiz.suave; font.pixelSize: 13; Layout.fillWidth: true; wrapMode: Text.WordWrap }
                }
            }
            Item { Layout.fillHeight: true }
        }
    }

    ColumnLayout {
        anchors.fill: parent; anchors.margins: 18; spacing: 12
        Text { text: "Escolha a área de trabalho"; color: "white"; font.pixelSize: 28; font.weight: Font.Bold; Layout.fillWidth: true }
        Text { text: "Os dois ficam instalados. Você começa pelo escolhido e pode trocar depois no Desktop Manager."; color: raiz.suave; font.pixelSize: 14; Layout.fillWidth: true; wrapMode: Text.WordWrap }
        RowLayout {
            Layout.fillWidth: true; Layout.fillHeight: true; spacing: 14
            Cartao {
                id: gde; valor: "Gurim Desktop"; nome: "Gurim Desktop"; sub: "GDE · Gurim Desktop Environment"; selo: "Nativo · Beta"; cor: "#F6B800"; ilha: true
                resumo: "A área de trabalho própria do Gurim, que passa a ser o padrão."
                pontos: ["Ainda é beta: podem aparecer falhas.", "O KDE Plasma continua na tela de entrada, como reserva."]
            }
            Cartao {
                id: plasma; valor: "KDE Plasma"; nome: "KDE Plasma"; sub: "Alternativa estável"; selo: "Estável · Temporário"; cor: "#4F7BD9"
                resumo: "A versão estável do Gurim, usada até aqui."
                pontos: ["Importante: é temporária e em breve será substituída pelo Gurim Desktop."]
            }
        }
    }
}
