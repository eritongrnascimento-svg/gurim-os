/* Cliente nativo que mantém os dispositivos virtuais e a cadeia DSP do Gurim. */
#include <errno.h>
#include <signal.h>
#include <stdio.h>
#include <string.h>
#include <pipewire/pipewire.h>

static void encerrar(void *dados, int sinal)
{
    (void)sinal;
    pw_main_loop_quit(dados);
}

int main(int argc, char **argv)
{
    if (argc != 2) {
        fprintf(stderr, "Uso: %s CONFIGURACAO\n", argv[0]);
        return 2;
    }
    pw_init(NULL, NULL);
    struct pw_main_loop *principal = pw_main_loop_new(NULL);
    if (!principal) {
        fprintf(stderr, "Não foi possível criar o loop do PipeWire.\n");
        pw_deinit();
        return 1;
    }

    struct pw_loop *loop = pw_main_loop_get_loop(principal);
    int resultado = 1;
    struct spa_source *terminar = pw_loop_add_signal(loop, SIGTERM, encerrar, principal);
    struct spa_source *interromper = pw_loop_add_signal(loop, SIGINT, encerrar, principal);
    struct pw_properties *propriedades = pw_properties_new(
        PW_KEY_CONFIG_NAME, argv[1],
        PW_KEY_APP_NAME, "Gurim Effects",
        PW_KEY_CORE_DAEMON, "false",
        NULL);
    if (propriedades) {
        struct pw_context *contexto = pw_context_new(loop, propriedades, 0);
        if (contexto) {
            resultado = pw_main_loop_run(principal) < 0;
            pw_context_destroy(contexto);
        } else {
            fprintf(stderr, "Não foi possível carregar a cadeia de áudio: %s\n", strerror(errno));
        }
    }
    if (interromper)
        pw_loop_destroy_source(loop, interromper);
    if (terminar)
        pw_loop_destroy_source(loop, terminar);
    pw_main_loop_destroy(principal);
    pw_deinit();
    return resultado;
}
