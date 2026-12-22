/* Vigia do DeepFilterNet (libdeep_filter_ladspa).
   O plugin processa numa thread própria e entrega o resultado por uma fila. Quando a thread
   perde um prazo ("Underrun detected"), a fila cresce e o atraso nunca volta a cair
   (medido em 13/12: 60 ms ao ligar, 670 ms depois de 2 h).
   O vigia mede o atraso real comparando o envelope da entrada com o da saída (10 ms por
   ponto, a cada 3 s, só quando há fala: correlação ≥ 0,5). Se passar 100 ms do atraso
   inicial (ou 250 ms no total) duas vezes seguidas, cria uma instância nova fora da thread
   de áudio e troca numa pausa. Zeros na saída não servem: o plugin zera o silêncio. */
#include <pthread.h>
#include <stdatomic.h>

/* Vêm do executável (df_sono.c); em outro programa ficam sem efeito. */
static void sono_bloco(void)
{
    static void (*f)(void);
    static atomic_int visto;
    if (!atomic_load(&visto)) {
        f = (void (*)(void))dlsym(RTLD_DEFAULT, "gurim_df_bloco");
        atomic_store(&visto, 1);
    }
    if (f)
        f();
}

static unsigned sono_nova(void)
{
    unsigned (*f)(void) = (unsigned (*)(void))dlsym(RTLD_DEFAULT, "gurim_df_nova");
    return f ? f() : 0;
}

static void sono_aposentar(unsigned numero)
{
    void (*f)(unsigned) = (void (*)(unsigned))dlsym(RTLD_DEFAULT, "gurim_df_aposentar");
    if (f && numero)
        f(numero);
}

#ifndef VIGIA_MARGEM
#define VIGIA_MARGEM 10   /* 100 ms acima do atraso inicial (o teste usa menos) */
#endif

enum {
    VIGIA_PORTAS = 8,
    VIGIA_PONTO = 480,         /* 10 ms por ponto do envelope */
    VIGIA_ANEL = 512,          /* 5,12 s de histórico */
    VIGIA_JANELA = 200,        /* 2 s comparados */
    VIGIA_LAG = 100,           /* até 1 s de atraso */
    VIGIA_CADA = 300,          /* uma medida a cada 3 s */
    VIGIA_TETO = 25,           /* 250 ms no total */
    VIGIA_PAUSA = 4800,        /* 100 ms de saída baixa para trocar sem cortar a fala */
    VIGIA_ESPERA_MAX = 144000  /* 3 s: troca mesmo sem pausa */
};

typedef struct {
    const Plugin *filtro;
    void *estado, *novo, *velho;
    unsigned geracao, geracao_nova;   /* número de cada instância para o df_sono.c */
    float *portas[VIGIA_PORTAS];
    atomic_int ocupado, pronto;
    float env_in[VIGIA_ANEL], env_out[VIGIA_ANEL], soma_in, soma_out;
    unsigned cont, pontos, desde, base, alto;
    int tem_base;
    unsigned long espera, quieto;
    int ultimo_atraso;   /* em pontos de 10 ms; −1 sem medida (para o teste) */
} Vigia;

static void vigia_conectar(Vigia *v, U porta, float *dados)
{
    if (porta >= VIGIA_PORTAS)
        return;
    v->portas[porta] = dados;
    v->filtro->conectar(v->estado, porta, dados);
}

static void vigia_soltar(const Plugin *f, void *estado)
{
    if (!estado)
        return;
    if (f->parar)
        f->parar(estado);
    f->liberar(estado);
}

static void *vigia_criar(void *ptr)
{
    Vigia *v = ptr;
    vigia_soltar(v->filtro, v->velho);
    v->velho = NULL;
    v->geracao_nova = sono_nova();
    void *e = v->filtro->novo(v->filtro, 48000);
    if (!e) {
        atomic_store(&v->ocupado, 0);
        return NULL;
    }
    for (U i = 0; i < VIGIA_PORTAS && i < v->filtro->total; ++i)
        if (v->portas[i])
            v->filtro->conectar(e, i, v->portas[i]);
    if (v->filtro->ativar)
        v->filtro->ativar(e);
    v->novo = e;
    atomic_store(&v->pronto, 1);
    return NULL;
}

static void vigia_pedir(Vigia *v)
{
    if (atomic_exchange(&v->ocupado, 1))
        return;
    pthread_t t;
    pthread_attr_t a;
    pthread_attr_init(&a);
    pthread_attr_setdetachstate(&a, PTHREAD_CREATE_DETACHED);
    if (pthread_create(&t, &a, vigia_criar, v))
        atomic_store(&v->ocupado, 0);
    pthread_attr_destroy(&a);
}

static void vigia_zerar(Vigia *v)
{
    v->cont = v->pontos = v->desde = v->base = v->alto = 0;
    v->tem_base = 0;
    v->soma_in = v->soma_out = 0.f;
    v->espera = v->quieto = 0;
}

/* Atraso em pontos (0..VIGIA_LAG) com a melhor correlação; −1 se não houver fala. */
static int vigia_medir(const Vigia *v)
{
    unsigned fim = v->pontos;                      /* posição do próximo ponto */
    unsigned ini = fim - VIGIA_LAG - VIGIA_JANELA; /* janela da entrada */
    float mx = 0.f, vx = 0.f;
    for (unsigned i = 0; i < VIGIA_JANELA; ++i)
        mx += v->env_in[(ini + i) % VIGIA_ANEL];
    mx /= VIGIA_JANELA;
    for (unsigned i = 0; i < VIGIA_JANELA; ++i) {
        float d = v->env_in[(ini + i) % VIGIA_ANEL] - mx;
        vx += d * d;
    }
    if (vx < VIGIA_JANELA * .04f)   /* entrada sem variação (sem fala) */
        return -1;
    float melhor = -2.f;
    int lag = -1;
    for (unsigned l = 0; l <= VIGIA_LAG; ++l) {
        float my = 0.f, vy = 0.f, cxy = 0.f;
        for (unsigned i = 0; i < VIGIA_JANELA; ++i)
            my += v->env_out[(ini + l + i) % VIGIA_ANEL];
        my /= VIGIA_JANELA;
        for (unsigned i = 0; i < VIGIA_JANELA; ++i) {
            float dx = v->env_in[(ini + i) % VIGIA_ANEL] - mx;
            float dy = v->env_out[(ini + l + i) % VIGIA_ANEL] - my;
            cxy += dx * dy;
            vy += dy * dy;
        }
        float c = vy > 0.f ? cxy / sqrtf(vx * vy) : -1.f;
        if (c > melhor) {
            melhor = c;
            lag = (int)l;
        }
    }
    return melhor >= .5f ? lag : -1;
}

/* Chamado depois de cada bloco processado, na thread de áudio. */
static void vigia_depois(Vigia *v, const float *entrada, const float *saida, U n)
{
    float pico = 0.f;
    for (U i = 0; i < n; ++i) {
        float x = fabsf(entrada[i]), y = fabsf(saida[i]);
        v->soma_in += isfinite(x) ? x : 0.f;
        v->soma_out += isfinite(y) ? y : 0.f;
        if (y > pico)
            pico = y;
        if (++v->cont < VIGIA_PONTO)
            continue;
        unsigned p = v->pontos % VIGIA_ANEL;
        v->env_in[p] = log10f(1e-4f + v->soma_in / VIGIA_PONTO);
        v->env_out[p] = log10f(1e-4f + v->soma_out / VIGIA_PONTO);
        v->soma_in = v->soma_out = 0.f;
        v->cont = 0;
        ++v->pontos;
        if (v->pontos < VIGIA_LAG + VIGIA_JANELA || ++v->desde < VIGIA_CADA)
            continue;
        v->desde = 0;
        int atraso = vigia_medir(v);
        v->ultimo_atraso = atraso;
        if (atraso < 0 || atomic_load(&v->ocupado))
            continue;
        if (!v->tem_base) {
            v->tem_base = 1;
            v->base = (unsigned)atraso;
            continue;
        }
        if ((unsigned)atraso > v->base + VIGIA_MARGEM || atraso > VIGIA_TETO)
            ++v->alto;
        else
            v->alto = 0;
        if (v->alto >= 2)
            vigia_pedir(v);
    }
    if (!atomic_load(&v->pronto))
        return;
    v->espera += n;
    v->quieto = pico < .01f ? v->quieto + n : 0;
    if (v->quieto < VIGIA_PAUSA && v->espera < VIGIA_ESPERA_MAX)
        return;
    for (U i = 0; i < VIGIA_PORTAS && i < v->filtro->total; ++i)
        if (v->portas[i])
            v->filtro->conectar(v->novo, i, v->portas[i]);
    v->velho = v->estado;   /* liberado pela próxima criação ou no fim */
    v->estado = v->novo;
    v->novo = NULL;
    sono_aposentar(v->geracao);   /* a thread da antiga nunca termina: que ao menos durma */
    v->geracao = v->geracao_nova;
    vigia_zerar(v);
    atomic_store(&v->pronto, 0);
    atomic_store(&v->ocupado, 0);
}

static void vigia_liberar(Vigia *v)
{
    while (atomic_load(&v->ocupado) && !atomic_load(&v->pronto))
        usleep(1000);
    vigia_soltar(v->filtro, v->novo);
    vigia_soltar(v->filtro, v->velho);
    vigia_soltar(v->filtro, v->estado);
}

static const char *deep_nomes[] = {
    "Audio In", "Audio Out", "Attenuation Limit (dB)", "Min processing threshold (dB)",
    "Max ERB processing threshold (dB)", "Max DF processing threshold (dB)",
    "Min Processing Buffer (frames)", "Post Filter Beta"};

static const Plugin *deep_original(void *biblioteca)
{
    const Plugin *(*descritor)(U) = dlsym(biblioteca, "ladspa_descriptor");
    if (!descritor)
        return NULL;
    const Plugin *f;
    for (U i = 0; (f = descritor(i)); ++i)
        if (strcmp(f->rotulo, "deep_filter_mono") == 0)
            break;
    if (!f || f->total != VIGIA_PORTAS)
        return NULL;
    for (U i = 0; i < VIGIA_PORTAS; ++i)
        if (strcmp(f->nomes[i], deep_nomes[i]))
            return NULL;
    return f;
}
