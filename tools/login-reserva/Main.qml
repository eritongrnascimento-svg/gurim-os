import QtQuick

// Tela de entrada reserva do Gurim OS. Só QtQuick: tem de abrir com qualquer área de trabalho instalada.
Rectangle {
    id: raiz
    width: 1280; height: 800; color: "#060C1C"
    property int sessao: Math.max(0, sessionModel.lastIndex)
    property int conta: Math.max(0, userModel.lastIndex)
    property string aviso: ""
    readonly property color texto: "white"
    readonly property color suave: "#C3CBE0"
    readonly property color ouro: "#FFC21A"

    function entrar() {
        raiz.aviso = ""
        sddm.login(nome.text, senha.text, raiz.sessao)
    }
    Connections {
        target: sddm
        function onLoginFailed() { senha.text = ""; raiz.aviso = "Senha incorreta. Tente de novo."; senha.forceActiveFocus() }
    }
    Image { anchors.fill: parent; source: config.background; fillMode: Image.PreserveAspectCrop }
    Rectangle { anchors.fill: parent; color: "#060C1C"; opacity: 0.45 }

    component Campo: Rectangle {
        property alias text: entrada.text
        property alias echoMode: entrada.echoMode
        property alias entrada: entrada
        property string dica: ""
        signal aceito()
        width: parent.width; height: 42; radius: 4; color: "#101A33"
        border.width: entrada.activeFocus ? 2 : 1; border.color: entrada.activeFocus ? raiz.ouro : "#3A4A75"
        function forceActiveFocus() { entrada.forceActiveFocus() }
        TextInput {
            id: entrada
            anchors.fill: parent; anchors.margins: 11; color: raiz.texto; font.pixelSize: 16; clip: true
            verticalAlignment: TextInput.AlignVCenter; selectByMouse: true; activeFocusOnTab: true
            onAccepted: parent.aceito()
        }
        Text { anchors.verticalCenter: parent.verticalCenter; x: 11; text: parent.dica; color: raiz.suave; font.pixelSize: 15; visible: entrada.text === "" }
    }
    component Botao: Rectangle {
        id: b
        property string rotulo: ""
        property bool forte: false
        signal acionado()
        implicitWidth: t.implicitWidth + 30; implicitHeight: 38; radius: 4; activeFocusOnTab: true
        color: forte ? raiz.ouro : "#101A33"; border.width: activeFocus ? 2 : 1; border.color: activeFocus ? "white" : (forte ? raiz.ouro : "#3A4A75")
        Text { id: t; anchors.centerIn: parent; text: b.rotulo; color: b.forte ? "#0B1020" : raiz.texto; font.pixelSize: 14; font.weight: Font.DemiBold }
        MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: b.acionado() }
        Keys.onReturnPressed: acionado(); Keys.onEnterPressed: acionado(); Keys.onSpacePressed: acionado()
    }

    Rectangle {
        x: parent.width * 0.052; y: Math.max(parent.height * 0.37, (parent.height - height) / 2); width: 380; height: col.implicitHeight + 48; radius: 12; color: "#0B1228"; border.width: 1; border.color: "#2A3863"
        Column {
            id: col
            anchors { left: parent.left; right: parent.right; top: parent.top; margins: 24 }
            spacing: 12
            Text { text: "Gurim OS"; color: raiz.texto; font.pixelSize: 24; font.weight: Font.Bold }
            Text { text: "Digite a sua senha para entrar"; color: raiz.suave; font.pixelSize: 14 }
            Campo { id: nome; dica: "Nome da conta"; text: userModel.lastUser; onAceito: senha.forceActiveFocus() }
            Flow {
                width: parent.width; spacing: 6; visible: contas.count > 1 && contas.count < 7
                Repeater { id: contas; model: userModel
                    Botao { required property string name; required property string realName
                        rotulo: realName || name; onAcionado: { nome.text = name; senha.forceActiveFocus() } } }
            }
            Campo { id: senha; dica: "Senha"; echoMode: TextInput.Password; onAceito: raiz.entrar() }
            Text { text: raiz.aviso || (keyboard.capsLock ? "Caps Lock ligado" : ""); visible: text !== ""; color: "#FF9C9C"; font.pixelSize: 14 }
            Botao { width: parent.width; forte: true; rotulo: "Entrar"; onAcionado: raiz.entrar() }
            Flow {
                width: parent.width; spacing: 6; visible: sessoes.count > 1
                Repeater { id: sessoes; model: sessionModel
                    Botao { required property int index; required property string name
                        rotulo: (raiz.sessao === index ? "● " : "") + name; onAcionado: raiz.sessao = index } }
            }
        }
    }
    Row {
        anchors { right: parent.right; bottom: parent.bottom; margins: 24 }
        spacing: 10
        Botao { rotulo: "Reiniciar"; visible: sddm.canReboot; onAcionado: sddm.reboot() }
        Botao { rotulo: "Desligar"; visible: sddm.canPowerOff; onAcionado: sddm.powerOff() }
    }
    Component.onCompleted: {
        if (nome.text === "" && userModel.count > 0)
            nome.text = userModel.data(userModel.index(0, 0), 257) || ""   // 257: nome da conta
        if (nome.text === "") nome.forceActiveFocus(); else senha.forceActiveFocus()
    }
}
