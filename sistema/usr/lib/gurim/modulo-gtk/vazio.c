/* Gurim OS: substitui o window-decorations-gtk-module do kde-config-gtk-style.
 * Aquele módulo desenha os botões das janelas GTK copiando a decoração do KWin; com o
 * tema Aurorae do Gurim o desenho sai vazio e os botões somem. Este módulo não faz nada:
 * os botões vêm do CSS do Gurim (~/.config/gtk-3.0/gurim-botoes). Compilado no hook 57. */
void gtk_module_init(int *argc, char ***argv) { (void) argc; (void) argv; }
