// Fica num arquivo separado: os macros do Xlib (None, Bool, Status...) colidem com o Qt.
#include "x11janelas.h"

#include <X11/Xatom.h>
#include <X11/Xlib.h>
#include <X11/Xutil.h>

#include <algorithm>

namespace {
// Janelas podem sumir entre a lista e a leitura das propriedades: ignora o erro.
int ignorarErro(Display *, XErrorEvent *) { return 0; }

Display *conexao()
{
    static Display *display = [] {
        XSetErrorHandler(ignorarErro);
        return XOpenDisplay(nullptr);
    }();
    return display;
}

std::vector<unsigned long> propriedade(Display *d, Window janela, const char *nome, Atom tipo)
{
    std::vector<unsigned long> valores;
    Atom real = 0;
    int formato = 0;
    unsigned long quantidade = 0, resto = 0;
    unsigned char *dados = nullptr;
    const Atom atomo = XInternAtom(d, nome, False);
    if (XGetWindowProperty(d, janela, atomo, 0, 4096, False, tipo, &real, &formato,
                           &quantidade, &resto, &dados) == Success && dados) {
        if (formato == 32) {
            // Com formato 32 o Xlib entrega um vetor de long, mesmo em 64 bits
            const auto *v = reinterpret_cast<unsigned long *>(dados);
            valores.assign(v, v + quantidade);
        }
    }
    if (dados)
        XFree(dados);
    return valores;
}
}

bool x11Disponivel()
{
    return conexao() != nullptr;
}

std::vector<JanelaX11> janelasX11()
{
    std::vector<JanelaX11> resultado;
    Display *d = conexao();
    if (!d)
        return resultado;
    const Window raiz = DefaultRootWindow(d);
    const auto ativa = propriedade(d, raiz, "_NET_ACTIVE_WINDOW", XA_WINDOW);
    const Window foco = ativa.empty() ? 0 : ativa.front();
    const Atom telaCheia = XInternAtom(d, "_NET_WM_STATE_FULLSCREEN", False);

    for (const unsigned long janela : propriedade(d, raiz, "_NET_CLIENT_LIST", XA_WINDOW)) {
        JanelaX11 info;
        const auto pid = propriedade(d, janela, "_NET_WM_PID", XA_CARDINAL);
        info.pid = pid.empty() ? 0 : static_cast<int>(pid.front());
        const auto estado = propriedade(d, janela, "_NET_WM_STATE", XA_ATOM);
        info.telaCheia = std::find(estado.begin(), estado.end(), telaCheia) != estado.end();
        info.foco = janela == foco;
        XClassHint dica{};
        if (XGetClassHint(d, janela, &dica)) {
            if (dica.res_class)
                info.classe = dica.res_class;
            if (dica.res_name)
                XFree(dica.res_name);
            if (dica.res_class)
                XFree(dica.res_class);
        }
        resultado.push_back(std::move(info));
    }
    XSync(d, False);
    return resultado;
}
