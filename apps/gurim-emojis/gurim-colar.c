/* gurim-colar: aperta o atalho de colar no app em foco, pelo "teclado falso" do KWin (org_kde_kwin_fake_input).
 *
 * O Gurim Emojis põe o emoji na área de transferência (wl-copy), devolve o foco ao app de antes e chama
 * este ajudante: Ctrl+V nos apps comuns, Ctrl+Shift+V nos terminais.
 * O KWin só libera esse protocolo a programas cujo .desktop declara
 *   X-KDE-Wayland-Interfaces=org_kde_kwin_fake_input
 * e compara pelo caminho do executável: por isso é um binário próprio (o Python seria /usr/bin/python3).
 *
 * Uso: gurim-colar [--atraso MS] [--terminal | --shift-insert]
 *      espera MS antes de colar (padrão 120); --terminal = Ctrl+Shift+V; --shift-insert = Shift+Insert
 * Saída: 0 colou; 2 o KWin não ofereceu o protocolo (sessão X11, outro compositor ou sem permissão).
 */
#include <linux/input-event-codes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <wayland-client.h>

#include "fake-input-client.h"

static struct org_kde_kwin_fake_input *entrada;
static uint32_t versao;

static void global(void *d, struct wl_registry *r, uint32_t nome, const char *iface, uint32_t v)
{
    (void)d;
    if (strcmp(iface, org_kde_kwin_fake_input_interface.name) == 0 && v >= 4) {
        versao = v >= 5 ? 5 : 4;   /* 4 trouxe keyboard_key; 5 trouxe destroy */
        entrada = wl_registry_bind(r, nome, &org_kde_kwin_fake_input_interface, versao);
    }
}

static void global_saiu(void *d, struct wl_registry *r, uint32_t nome)
{
    (void)d; (void)r; (void)nome;
}

static const struct wl_registry_listener ouvinte = {global, global_saiu};

static void dormir(long ms)
{
    struct timespec t = {ms / 1000, (ms % 1000) * 1000000L};
    nanosleep(&t, NULL);
}

static void tecla(struct wl_display *tela, uint32_t codigo, int apertada)
{
    org_kde_kwin_fake_input_keyboard_key(entrada, codigo,
        apertada ? WL_KEYBOARD_KEY_STATE_PRESSED : WL_KEYBOARD_KEY_STATE_RELEASED);
    wl_display_flush(tela);
    dormir(12);
}

int main(int argc, char **argv)
{
    long atraso = 120;
    int terminal = 0, shift_insert = 0;
    for (int i = 1; i < argc; i++) {
        if (strcmp(argv[i], "--atraso") == 0 && i + 1 < argc)
            atraso = strtol(argv[++i], NULL, 10);
        else if (strcmp(argv[i], "--terminal") == 0)
            terminal = 1;
        else if (strcmp(argv[i], "--shift-insert") == 0)
            shift_insert = 1;
        else {
            fprintf(stderr, "uso: gurim-colar [--atraso MS] [--terminal | --shift-insert]\n");
            return 1;
        }
    }
    if (atraso < 0 || atraso > 5000)
        atraso = 120;

    struct wl_display *tela = wl_display_connect(NULL);
    if (!tela) {
        fprintf(stderr, "gurim-colar: sem sessão Wayland\n");
        return 2;
    }
    struct wl_registry *reg = wl_display_get_registry(tela);
    wl_registry_add_listener(reg, &ouvinte, NULL);
    wl_display_roundtrip(tela);
    if (!entrada) {
        fprintf(stderr, "gurim-colar: o KWin não liberou o teclado falso (org_kde_kwin_fake_input)\n");
        wl_display_disconnect(tela);
        return 2;
    }
    org_kde_kwin_fake_input_authenticate(entrada, "Gurim Emojis", "Inserir o emoji escolhido no app em foco");
    wl_display_roundtrip(tela);

    dormir(atraso);   /* o painel some e o KWin devolve o foco ao app de antes */
    if (shift_insert) {
        tecla(tela, KEY_LEFTSHIFT, 1);
        tecla(tela, KEY_INSERT, 1);
        tecla(tela, KEY_INSERT, 0);
        tecla(tela, KEY_LEFTSHIFT, 0);
    } else {
        tecla(tela, KEY_LEFTCTRL, 1);
        if (terminal)
            tecla(tela, KEY_LEFTSHIFT, 1);
        tecla(tela, KEY_V, 1);
        tecla(tela, KEY_V, 0);
        if (terminal)
            tecla(tela, KEY_LEFTSHIFT, 0);
        tecla(tela, KEY_LEFTCTRL, 0);
    }
    wl_display_roundtrip(tela);

    if (versao >= 5)
        org_kde_kwin_fake_input_destroy(entrada);
    else
        wl_proxy_destroy((struct wl_proxy *)entrada);   /* a versão 4 não tem o pedido destroy */
    wl_registry_destroy(reg);
    wl_display_disconnect(tela);
    return 0;
}
