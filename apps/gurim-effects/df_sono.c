/* A thread do libdeep_filter_ladspa acorda a cada 2 ms para ver se chegou áudio, nunca termina
   (nem quando a instância é solta) e por isso gastava CPU o dia inteiro. Aqui, no executável, a espera
   dela é interceptada: sem áudio por 0,3 s, dorme de verdade até o próximo bloco. A thread de uma
   instância já trocada dorme para sempre. As outras bibliotecas continuam com a espera normal. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <limits.h>
#include <linux/futex.h>
#include <stdatomic.h>
#include <string.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>

#define EXPORTAR __attribute__((visibility("default")))
enum { ESPERAS = 150 };   /* 150 x 2 ms */

static atomic_uint blocos, dormindo, geracao, aposentada;

/* Chamada pela thread de áudio antes de cada bloco entregue ao filtro. Não bloqueia. */
EXPORTAR void gurim_df_bloco(void)
{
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
    if (!tipo) {
        Dl_info info;
        tipo = dladdr(quem, &info) && info.dli_fname && strstr(info.dli_fname, "libdeep_filter_ladspa") ? 1 : -1;
        minha = atomic_load(&geracao);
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
