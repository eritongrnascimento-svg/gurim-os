/* A thread do libdeep_filter_ladspa acorda a cada 2 ms para ver se chegou áudio, nunca termina
   (nem quando a instância é solta) e por isso gastava CPU o dia inteiro. Aqui, no executável, a espera
   dela é interceptada: sem áudio por 0,3 s, dorme de verdade até o próximo bloco. A thread de uma
   instância já trocada dorme para sempre. As outras bibliotecas continuam com a espera normal.
   A thread do filtro também pede ao rtkit prioridade alta (nice -15). Em prioridade comum ela perdia a
   vez com o processador cheio, o filtro atrasava e o atraso ia se acumulando. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <limits.h>
#include <linux/futex.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdint.h>
#include <string.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>

#define EXPORTAR __attribute__((visibility("default")))
enum { ESPERAS = 150 };   /* 150 x 2 ms */

static atomic_uint blocos, dormindo, geracao, aposentada;
/* A thread de áudio também espera dentro do filtro quando ele atrasa. Ela não pode dormir como a do
   filtro: depois de uma troca ficava presa em pause(), com o microfone mudo até reiniciar. */
static _Thread_local int sou_audio;

/* Numa thread à parte: o pedido passa pelo D-Bus e não pode atrasar o som. A libdbus já é dependência
   do PipeWire; sem ela ou sem o rtkit, o filtro segue em prioridade comum. */
static void *pedir_prioridade(void *dado)
{
    typedef struct { const char *nome, *texto; unsigned bits; void *resto; } Erro;   /* DBusError */
    enum { SISTEMA = 1, UINT64 = 't', INT32 = 'i', FIM = 0 };
    void *b = dlopen("libdbus-1.so.3", RTLD_NOW | RTLD_LOCAL);
    if (!b)
        return NULL;
    void (*iniciar)(Erro *) = (void (*)(Erro *))dlsym(b, "dbus_error_init");
    void (*limpar)(Erro *) = (void (*)(Erro *))dlsym(b, "dbus_error_free");
    unsigned (*threads)(void) = (unsigned (*)(void))dlsym(b, "dbus_threads_init_default");
    void *(*abrir)(int, Erro *) = (void *(*)(int, Erro *))dlsym(b, "dbus_bus_get_private");
    void (*sair)(void *, unsigned) = (void (*)(void *, unsigned))dlsym(b, "dbus_connection_set_exit_on_disconnect");
    void *(*nova)(const char *, const char *, const char *, const char *) =
        (void *(*)(const char *, const char *, const char *, const char *))dlsym(b, "dbus_message_new_method_call");
    unsigned (*anexar)(void *, int, ...) = (unsigned (*)(void *, int, ...))dlsym(b, "dbus_message_append_args");
    void *(*enviar)(void *, void *, int, Erro *) =
        (void *(*)(void *, void *, int, Erro *))dlsym(b, "dbus_connection_send_with_reply_and_block");
    void (*soltar)(void *) = (void (*)(void *))dlsym(b, "dbus_message_unref");
    void (*fechar)(void *) = (void (*)(void *))dlsym(b, "dbus_connection_close");
    void (*largar)(void *) = (void (*)(void *))dlsym(b, "dbus_connection_unref");
    if (!iniciar || !limpar || !threads || !abrir || !sair || !nova || !anexar || !enviar || !soltar || !fechar || !largar)
        return NULL;
    threads();
    Erro erro;
    iniciar(&erro);
    void *c = abrir(SISTEMA, &erro);
    if (c) {
        sair(c, 0);
        void *m = nova("org.freedesktop.RealtimeKit1", "/org/freedesktop/RealtimeKit1",
                       "org.freedesktop.RealtimeKit1", "MakeThreadHighPriority");
        uint64_t tid = (uint64_t)(uintptr_t)dado;
        int32_t nivel = -15;
        if (m) {
            if (anexar(m, UINT64, &tid, INT32, &nivel, FIM)) {
                void *r = enviar(c, m, 2000, &erro);
                if (r)
                    soltar(r);
            }
            soltar(m);
        }
        fechar(c);
        largar(c);
    }
    limpar(&erro);
    return NULL;
}

static void priorizar(void)
{
    pthread_t t;
    pthread_attr_t a;
    if (pthread_attr_init(&a))
        return;
    pthread_attr_setdetachstate(&a, PTHREAD_CREATE_DETACHED);
    if (pthread_create(&t, &a, pedir_prioridade, (void *)(uintptr_t)syscall(SYS_gettid)))
        (void)t;
    pthread_attr_destroy(&a);
}

/* Chamada pela thread de áudio antes de cada bloco entregue ao filtro. Não bloqueia. */
EXPORTAR void gurim_df_bloco(void)
{
    sou_audio = 1;
    atomic_fetch_add(&blocos, 1);
    if (atomic_load(&dormindo))
        syscall(SYS_futex, &blocos, FUTEX_WAKE_PRIVATE, INT_MAX, NULL, NULL, 0);
}

/* Antes de criar uma instância; devolve o número dela. */
EXPORTAR unsigned gurim_df_nova(void)
{
    return atomic_fetch_add(&geracao, 1) + 1;
}

/* A instância e as anteriores a ela não são mais usadas. */
EXPORTAR void gurim_df_aposentar(unsigned numero)
{
    atomic_store(&aposentada, numero);
}

static int dormir(clockid_t relogio, int modo, const struct timespec *pedido, struct timespec *resto)
{
    long r = syscall(SYS_clock_nanosleep, relogio, modo, pedido, resto);
    return r < 0 ? errno : 0;
}

static int esperar(void *quem, clockid_t relogio, int modo, const struct timespec *pedido, struct timespec *resto)
{
    static _Thread_local int tipo;   /* 0 = não sei, 1 = thread do filtro, -1 = outra */
    static _Thread_local unsigned minha, visto, parada;
    if (sou_audio)
        return dormir(relogio, modo, pedido, resto);
    if (!tipo) {
        Dl_info info;
        tipo = dladdr(quem, &info) && info.dli_fname && strstr(info.dli_fname, "libdeep_filter_ladspa") ? 1 : -1;
        minha = atomic_load(&geracao);
        if (tipo > 0)
            priorizar();
    }
    if (tipo < 0)
        return dormir(relogio, modo, pedido, resto);
    if (minha && minha <= atomic_load(&aposentada))
        for (;;)
            pause();
    unsigned agora = atomic_load(&blocos);
    parada = agora == visto ? parada + 1 : 0;
    visto = agora;
    if (parada < ESPERAS)
        return dormir(relogio, modo, pedido, resto);
    atomic_fetch_add(&dormindo, 1);
    /* o núcleo confere "blocos == agora" antes de dormir: nenhum aviso se perde */
    syscall(SYS_futex, &blocos, FUTEX_WAIT_PRIVATE, agora, NULL, NULL, 0);
    atomic_fetch_sub(&dormindo, 1);
    parada = 0;
    return 0;
}

EXPORTAR int nanosleep(const struct timespec *pedido, struct timespec *resto)
{
    int erro = esperar(__builtin_return_address(0), CLOCK_REALTIME, 0, pedido, resto);
    if (erro)
        errno = erro;
    return erro ? -1 : 0;
}

EXPORTAR int clock_nanosleep(clockid_t relogio, int modo, const struct timespec *pedido, struct timespec *resto)
{
    return esperar(__builtin_return_address(0), relogio, modo, pedido, resto);
}
