// Lista das janelas da sessão X11 (Cinnamon/Muffin e outros gerenciadores EWMH).
// Substitui o script do KWin quando o ProGamer roda fora do KDE Plasma.
#pragma once
#include <string>
#include <vector>

struct JanelaX11 {
    int pid = 0;
    std::string classe;
    bool telaCheia = false;
    bool foco = false;
};

bool x11Disponivel();
std::vector<JanelaX11> janelasX11();
