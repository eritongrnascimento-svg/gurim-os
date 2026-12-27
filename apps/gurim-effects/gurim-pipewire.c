/* Cliente nativo que mantém os dispositivos virtuais e a cadeia DSP do Gurim. */
#include <errno.h>
#include <signal.h>
#include <stdio.h>
#include <stdatomic.h>
#include <string.h>
#include <unistd.h>
#include <pipewire/pipewire.h>

static void encerrar(void *dados, int sinal)
{
    (void)sinal;
    pw_main_loop_quit(dados);
}

/* A cada segundo a thread de áudio precisa responder. Se ela falhar seguidas vezes, está presa e o microfone
   ficou mudo: o processo termina e o aplicativo religa o motor. São contadas voltas, não o relógio: suspender
   o computador ou pausar o processo não conta como falha. */
enum { FALTAS = 3, PRESO = 70 };

struct vigia {
    struct pw_data_loop *audio;
    atomic_uint resposta;
    unsigned pedido, faltas;
};

static int responder(struct spa_loop *loop, bool assincrono, uint32_t numero, const void *dados, size_t tamanho, void *quem)
{
    (void)loop; (void)assincrono; (void)dados; (void)tamanho;
    atomic_store(&((struct vigia *)quem)->resposta, numero);
    return 0;
}

static void vigiar(void *dados, uint64_t vezes)
{
    (void)vezes;
    struct vigia *v = dados;
    if (atomic_load(&v->resposta) == v->pedido) {
        v->faltas = 0;
        v->pedido++;
        pw_data_loop_invoke(v->audio, responder, v->pedido, NULL, 0, false, v);
    } else if (++v->faltas >= FALTAS) {
        static const char aviso[] = "A thread de áudio parou de responder.\n";
        if (write(STDERR_FILENO, aviso, sizeof aviso - 1) < 0)
            _exit(PRESO);
        _exit(PRESO);   /* com a thread presa, o encerramento normal esperaria por ela para sempre */
    }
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
            struct vigia vigia = {.audio = pw_context_get_data_loop(contexto)};
            struct timespec segundo = {.tv_sec = 1};
            struct spa_source *relogio = pw_loop_add_timer(loop, vigiar, &vigia);
            if (relogio)
                pw_loop_update_timer(loop, relogio, &segundo, &segundo, false);
            resultado = pw_main_loop_run(principal) < 0;
            if (relogio)
                pw_loop_destroy_source(loop, relogio);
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
