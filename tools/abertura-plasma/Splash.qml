// Abertura do Plasma com o voo do Gurim: continua a animação de quando o PC liga e a da tela de entrada,
// com as mesmas medidas da entrada do Gurim Desktop (gurim-desktop, "cortina"). Só usa o Qt.
import QtQuick

Rectangle {
    id: raiz
    property int stage     // quem muda é o KSplash
    readonly property real u: Math.max(0.6, Math.min(width / 1920, height / 1080))
    property real t: 0
    color: "#060C1C"

    FrameAnimation { running: true; onTriggered: raiz.t = elapsedTime }

    Item {
        anchors.fill: parent
        // Numa entrada rápida o passarinho nem chega a aparecer.
        opacity: Math.max(0, Math.min(1, (raiz.t - 0.35) / 0.5))

        Image {
            source: "images/halo.png"
            width: 480 * raiz.u; height: width
            x: (parent.width - width) / 2; y: parent.height / 2 - 85 * raiz.u - height / 2
        }
        Item {
            width: 259 * raiz.u; height: width; clip: true
            x: (parent.width - width) / 2
            y: parent.height / 2 - 85 * raiz.u - height / 2 + Math.sin(raiz.t * 2.6) * 6 * raiz.u
            Image {
                source: "images/ave.png"     // 16 poses lado a lado
                height: parent.height; width: height * 16
                x: -(Math.floor(raiz.t * 55) % 16) * parent.width
                smooth: true; mipmap: true
            }
        }
    }
}
