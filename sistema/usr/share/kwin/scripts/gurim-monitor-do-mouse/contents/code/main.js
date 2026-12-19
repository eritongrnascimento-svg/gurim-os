// Gurim OS: janela nova (normal, não diálogo) que abriu num monitor diferente do mouse vai para o
// monitor do mouse. Vale também para apps que guardam a posição antiga (o DaVinci Resolve abria no
// 2º monitor). Diálogos seguem a janela de origem; tela cheia (jogos) fica onde o app pediu.
function levarAoMouse(janela) {
    if (!janela || !janela.normalWindow || janela.transient || janela.fullScreen || janela.skipTaskbar)
        return;
    if (workspace.screens.length < 2)
        return;
    var alvo = workspace.screenAt(workspace.cursorPos);
    if (alvo && janela.output !== alvo)
        workspace.sendClientToScreen(janela, alvo);
}
workspace.windowAdded.connect(levarAoMouse);
