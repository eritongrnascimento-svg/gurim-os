/* Gurim OS — Menu Gurim: menu compacto do sistema, no lugar do "menu da maçã" do macOS.
 * Um clique no gaturamo abre: sobre, configurações, loja, monitor, forçar encerramento,
 * repousar, reiniciar, desligar, bloquear e encerrar sessão. Os apps ficam no Dock
 * (Plasma Drawer) — aqui só o que é do sistema. */
import QtQuick
import QtQuick.Layouts
import org.kde.plasma.plasmoid
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.components as PC3
import org.kde.kirigami as Kirigami
import org.kde.plasma.plasma5support as P5Support

PlasmoidItem {
    id: root

    preferredRepresentation: compactRepresentation
    switchWidth: Kirigami.Units.gridUnit * 10
    switchHeight: Kirigami.Units.gridUnit * 10
    toolTipMainText: i18n("Menu Gurim")
    toolTipSubText: i18n("Sobre este computador, configurações e energia")

    component Item_: PC3.ItemDelegate {
        id: entrada
        property string cmd: ""
        property string atalho: ""
        Layout.fillWidth: true
        contentItem: RowLayout {
            spacing: Kirigami.Units.smallSpacing * 2
            Kirigami.Icon {
                source: entrada.icon.name
                implicitWidth: Kirigami.Units.iconSizes.small
                implicitHeight: implicitWidth
            }
            PC3.Label { text: entrada.text; Layout.fillWidth: true; elide: Text.ElideRight }
            PC3.Label { text: entrada.atalho; opacity: 0.55; visible: text !== "" }
        }
        onClicked: executar.rodar(cmd)
    }
    component Separador: Kirigami.Separator {
        Layout.fillWidth: true
        Layout.topMargin: Kirigami.Units.smallSpacing
        Layout.bottomMargin: Kirigami.Units.smallSpacing
        opacity: 0.4
    }

    P5Support.DataSource {
        id: executar
        engine: "executable"
        connectedSources: []
        onNewData: (fonte) => disconnectSource(fonte)
        function rodar(cmd) {
            root.expanded = false
            connectSource(cmd)
        }
    }

    compactRepresentation: MouseArea {
        id: botao
        hoverEnabled: true
        onClicked: root.expanded = !root.expanded
        Layout.minimumWidth: Kirigami.Units.iconSizes.small + Kirigami.Units.smallSpacing * 2
        Rectangle {
            anchors.centerIn: parent
            width: parent.height * 0.92; height: width; radius: Kirigami.Units.cornerRadius
            color: Kirigami.Theme.textColor
            opacity: botao.containsMouse || root.expanded ? 0.12 : 0
            Behavior on opacity { NumberAnimation { duration: Kirigami.Units.shortDuration } }
        }
        Kirigami.Icon {
            anchors.centerIn: parent
            width: Math.round(parent.height * 0.62); height: width
            source: Plasmoid.configuration.icon || "gurim-logo-symbolic"
            active: botao.containsMouse
        }
    }

    fullRepresentation: ColumnLayout {
        Layout.minimumWidth: Kirigami.Units.gridUnit * 15
        Layout.preferredWidth: Kirigami.Units.gridUnit * 16
        spacing: 0

        Item_ { text: i18n("Sobre este computador"); icon.name: "help-about"; cmd: "gurim-sobre" }
        Separador {}
        Item_ { text: i18n("Configurações do sistema…"); icon.name: "preferences-system"; cmd: "systemsettings" }
        Item_ { text: i18n("Gurim Store…"); icon.name: "system-software-install"; cmd: "lume-store" }
        Item_ { text: i18n("Aparência e layout…"); icon.name: "preferences-desktop-theme"; cmd: "gurim-layout" }
        Separador {}
        Item_ { text: i18n("Monitor do sistema"); icon.name: "utilities-system-monitor"; cmd: "gurim-monitor"; atalho: "Meta+Esc" }
        Item_ { text: i18n("Forçar encerramento…"); icon.name: "process-stop"; cmd: "qdbus6 org.kde.KWin /KWin org.kde.KWin.killWindow"; atalho: "Ctrl+Alt+Esc" }
        Separador {}
        Item_ { text: i18n("Repousar"); icon.name: "system-suspend"; cmd: "systemctl suspend" }
        Item_ { text: i18n("Reiniciar…"); icon.name: "system-reboot"; cmd: "qdbus6 org.kde.LogoutPrompt /LogoutPrompt promptReboot" }
        Item_ { text: i18n("Desligar…"); icon.name: "system-shutdown"; cmd: "qdbus6 org.kde.LogoutPrompt /LogoutPrompt promptShutDown" }
        Separador {}
        Item_ { text: i18n("Bloquear tela"); icon.name: "system-lock-screen"; cmd: "loginctl lock-session"; atalho: "Meta+L" }
        Item_ { text: i18n("Encerrar sessão…"); icon.name: "system-log-out"; cmd: "qdbus6 org.kde.LogoutPrompt /LogoutPrompt promptLogout" }
    }
}
