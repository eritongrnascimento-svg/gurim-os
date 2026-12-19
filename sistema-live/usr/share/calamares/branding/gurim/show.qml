/* Gurim OS — apresentação durante a instalação (Calamares, slideshowAPI 2).
 * Visual "liquid glass": o gaturamo desfocado ao fundo e um cartão de vidro claro,
 * brilhante nas bordas, com texto sempre sobre fundo escuro o bastante para ler. */
import QtQuick 2.15
import QtQuick.Effects
import calamares.slideshow 1.0

Presentation {
    id: presentation

    readonly property color noite: "#0A1430"
    readonly property color cobalto: "#1F3F8F"
    readonly property color amarelo: "#F6B800"
    readonly property color texto: "#F2F5FB"

    function onActivate() { relogio.running = true }
    function onLeave() { relogio.running = false }

    Timer {
        id: relogio
        interval: 9000
        repeat: true
        running: false
        onTriggered: presentation.goToNextSlide()
    }

    // ---- fundo: papel de parede desfocado + véu noite (desenhado atrás de todos os slides)
    Item {
        id: fundo
        anchors.fill: parent
        z: -10
        Image {
            id: foto
            anchors.fill: parent
            source: "fundo.png"
            fillMode: Image.PreserveAspectCrop
            visible: false
        }
        MultiEffect {
            anchors.fill: parent
            source: foto
            blurEnabled: true
            blur: 1.0
            blurMax: 48
            saturation: 0.35
        }
        Rectangle {
            anchors.fill: parent
            gradient: Gradient {
                orientation: Gradient.Horizontal
                GradientStop { position: 0.0; color: Qt.rgba(0.04, 0.08, 0.19, 0.86) }
                GradientStop { position: 1.0; color: Qt.rgba(0.04, 0.08, 0.19, 0.45) }
            }
        }
    }

    // ---- um slide = cartão de vidro com ícone, título e texto
    component Cartao: Slide {
        id: slide
        property string icone: "gurim"
        property string titulo: ""
        property string destaque: ""
        property string corpo: ""

        Rectangle {
            id: vidro
            anchors.centerIn: parent
            width: Math.min(parent.width * 0.82, 720)
            height: coluna.implicitHeight + 64
            radius: 22
            color: Qt.rgba(1, 1, 1, 0.07)
            border.width: 1
            border.color: Qt.rgba(1, 1, 1, 0.20)

            // brilho do vidro: luz vinda do alto
            Rectangle {
                anchors.fill: parent
                anchors.margins: 1
                radius: parent.radius - 1
                gradient: Gradient {
                    GradientStop { position: 0.0; color: Qt.rgba(1, 1, 1, 0.13) }
                    GradientStop { position: 0.35; color: Qt.rgba(1, 1, 1, 0.02) }
                    GradientStop { position: 1.0; color: Qt.rgba(0.12, 0.25, 0.56, 0.10) }
                }
            }
            Rectangle {   // fio de luz na borda superior
                anchors.top: parent.top
                anchors.horizontalCenter: parent.horizontalCenter
                anchors.topMargin: 1
                width: parent.width * 0.7
                height: 1
                gradient: Gradient {
                    orientation: Gradient.Horizontal
                    GradientStop { position: 0.0; color: "transparent" }
                    GradientStop { position: 0.5; color: Qt.rgba(1, 1, 1, 0.55) }
                    GradientStop { position: 1.0; color: "transparent" }
                }
            }

            Column {
                id: coluna
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                anchors.margins: 36
                spacing: 14

                Rectangle {
                    width: 64; height: 64; radius: 18
                    color: Qt.rgba(1, 1, 1, 0.10)
                    border.color: Qt.rgba(1, 1, 1, 0.18)
                    Image {
                        anchors.centerIn: parent
                        visible: slide.icone === "gurim"
                        width: 42; height: 42
                        sourceSize.width: 84; sourceSize.height: 84
                        source: "logo.png"
                        fillMode: Image.PreserveAspectFit
                    }
                    Text {   // demais slides: símbolo (fonte de emoji do sistema)
                        anchors.centerIn: parent
                        visible: slide.icone !== "gurim"
                        text: slide.icone
                        font.pixelSize: 30
                    }
                }
                Text {
                    width: parent.width
                    wrapMode: Text.WordWrap
                    textFormat: Text.StyledText
                    color: presentation.texto
                    font.pixelSize: 30
                    font.weight: Font.Bold
                    text: slide.titulo + (slide.destaque ? " <font color='#F6B800'>" + slide.destaque + "</font>" : "")
                }
                Text {
                    width: parent.width
                    wrapMode: Text.WordWrap
                    textFormat: Text.StyledText
                    color: Qt.rgba(0.95, 0.96, 0.98, 0.88)
                    font.pixelSize: 16
                    lineHeight: 1.35
                    text: slide.corpo
                }
            }
        }
    }

    Cartao {
        icone: "gurim"
        titulo: "Bem-vindo ao Gurim"
        destaque: "OS"
        corpo: "O sistema está sendo instalado. Enquanto isso, conheça um pouco do que vem com ele."
    }
    Cartao {
        icone: "💾"
        titulo: "Btrfs com"
        destaque: "pontos de restauração"
        corpo: "O disco usa Btrfs com compressão: mais espaço livre e menos escrita no SSD.<br>"
             + "Use o Gurim Recovery para diagnosticar e reparar problemas de inicialização."
    }
    Cartao {
        icone: "🎮"
        titulo: "Feito para"
        destaque: "jogos e lives"
        corpo: "• Placa de vídeo detectada no primeiro boot: NVIDIA com o driver mais novo, AMD com Mesa atualizado<br>"
             + "• Gurim Jogos: modo jogo automático, núcleos dedicados e correção de jogos em discos NTFS<br>"
             + "• Gurim Effects para reduzir ruídos do microfone e equalizar o som"
    }
    Cartao {
        icone: "🛍️"
        titulo: "Seus apps"
        destaque: "em um lugar"
        corpo: "A Gurim Store reúne os aplicativos do sistema e do Flathub, mostra a versão de cada um "
             + "e instala, atualiza ou remove com uma barra de progresso. Pacotes .deb abrem com dois cliques."
    }
    Cartao {
        icone: "🎨"
        titulo: "Do seu"
        destaque: "jeito"
        corpo: "Escolha entre os layouts estilo macOS e Windows 11, tema claro ou escuro e a cor de destaque. "
             + "Tudo com o efeito de vidro do Gurim, sem atrapalhar a leitura."
    }
}
