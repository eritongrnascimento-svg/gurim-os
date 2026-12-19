/* Loudness estéreo com análise compartilhada e transições suaves. */
typedef struct {
    float z1, z2, grave;
} BandaLoudness;

typedef struct {
    float *portas[4];
    BandaLoudness canal[2];
    const unsigned char *volume;
    float b0, b2, a1, a2, passo_grave;
    float ataque, retorno, passo, envelope;
    float g_grave, g_voz, g_comp, grave_alvo, voz_alvo, comp_alvo;
    unsigned contador;
} Loudness;

static float coeficiente(unsigned long hz, float segundos)
{
    return 1.f - expf(-1.f / ((float)hz * segundos));
}

static void *loudness_novo(const Plugin *d, U hz)
{
    (void)d;
    if (hz < 8000)
        return NULL;
    Loudness *l = calloc(1, sizeof *l);
    if (!l)
        return NULL;
    const float w = 6.283185307f * 2200.f / hz;
    const float alpha = sinf(w) / (2.f * .85f);
    l->b0 = alpha / (1.f + alpha);
    l->b2 = -l->b0;
    l->a1 = -2.f * cosf(w) / (1.f + alpha);
    l->a2 = (1.f - alpha) / (1.f + alpha);
    l->passo_grave = 1.f - expf(-6.283185307f * 125.f / hz);
    l->ataque = coeficiente(hz, .004f);
    l->retorno = coeficiente(hz, .145f);
    l->passo = coeficiente(hz, .055f);
    l->g_comp = l->comp_alvo = 1.f;

    const char *caminho = getenv("GURIM_VOLUME_SAIDA");
    char pcm[PATH_MAX];
    if (!caminho) {
        const char *runtime=getenv("XDG_RUNTIME_DIR");
        int n=runtime ? snprintf(pcm,sizeof pcm,"%s/gurim-effects-volume-saida",runtime) :
            snprintf(pcm,sizeof pcm,"/run/user/%lu/gurim-effects-volume-saida",(unsigned long)getuid());
        if (n>0 && (size_t)n<sizeof pcm)
            caminho=pcm;
    }
    if (caminho) {
        int fd = open(caminho, O_RDONLY | O_CLOEXEC);
        if (fd >= 0) {
            void *mapa = mmap(NULL, 1, PROT_READ, MAP_SHARED, fd, 0);
            if (mapa != MAP_FAILED)
                l->volume = mapa;
            close(fd);
        }
    }
    return l;
}

static void loudness_porta(void *ptr, U i, float *dados)
{
    Loudness *l = ptr;
    if (i < 4)
        l->portas[i] = dados;
}

static float faixa01(float valor)
{
    return fminf(1.f, fmaxf(0.f, valor));
}

static void loudness_alvos(Loudness *l, float volume)
{
    float db = 20.f * log10f(fmaxf(1e-7f, l->envelope));
    /* Mais compensação quando o nível de escuta e o sinal são baixos.
       Estímulos quase inaudíveis não ganham graves ou presença. */
    float escuta = faixa01((.8f - volume) / .55f);
    float sinal = faixa01((-14.f - db) / 20.f);
    float silencio = faixa01((db + 65.f) / 14.f);
    float compensar = fmaxf(escuta, .65f * sinal) * silencio * faixa01((-8.f - db) / 13.f);
    l->grave_alvo = .66f * compensar; /* até +4,4 dB nas baixas */
    l->voz_alvo = .50f * compensar;   /* até +3,5 dB em 2,2 kHz */

    /* Razão 3:1 acima do limiar, com transição de 6 dB. */
    float limiar = -10.f - 5.f * faixa01((volume - .50f) / .50f);
    float excesso = db - limiar;
    float ganho_db = 0.f;
    if (excesso >= 3.f)
        ganho_db = -(2.f / 3.f) * excesso;
    else if (excesso > -3.f)
        ganho_db = -(excesso + 3.f) * (excesso + 3.f) / 18.f;
    l->comp_alvo = powf(10.f, ganho_db / 20.f);
}

static float loudness_amostra(Loudness *l, BandaLoudness *b, float x)
{
    b->grave += l->passo_grave * (x - b->grave);
    float voz = l->b0 * x + b->z1;
    b->z1 = b->z2 - l->a1 * voz;
    b->z2 = l->b2 * x - l->a2 * voz;
    float y = (x + l->g_grave * b->grave + l->g_voz * voz) * l->g_comp;
    const float teto = .8912509f;
    const float joelho = .80f;
    float nivel = fabsf(y);
    if (nivel > joelho) {
        const float faixa = teto - joelho;
        nivel = teto - faixa / (1.f + (nivel - joelho) / faixa);
    }
    return copysignf(nivel, y);
}

static void loudness_processar(void *ptr, U n)
{
    Loudness *l = ptr;
    float volume = l->volume ? __atomic_load_n(l->volume, __ATOMIC_RELAXED) * .01f : .70f;
    for (U i = 0; i < n; ++i) {
        float esquerda = l->portas[0][i], direita = l->portas[1][i];
        esquerda = isfinite(esquerda) ? esquerda : 0.f;
        direita = isfinite(direita) ? direita : 0.f;
        float pico = fmaxf(fabsf(esquerda), fabsf(direita));
        l->envelope += (pico - l->envelope) * (pico > l->envelope ? l->ataque : l->retorno);
        if ((l->contador++ & 31U) == 0)
            loudness_alvos(l, volume);
        l->g_grave += l->passo * (l->grave_alvo - l->g_grave);
        l->g_voz += l->passo * (l->voz_alvo - l->g_voz);
        l->g_comp += (l->comp_alvo - l->g_comp) * (l->comp_alvo < l->g_comp ? l->ataque : l->retorno);
        l->portas[2][i] = loudness_amostra(l, &l->canal[0], esquerda);
        l->portas[3][i] = loudness_amostra(l, &l->canal[1], direita);
    }
}

static void loudness_liberar(void *ptr)
{
    Loudness *l = ptr;
    if (l->volume)
        munmap((void *)l->volume, 1);
    free(l);
}

static const Plugin loudness = {
    59325, "gurim_loudness", 4, "Gurim Loudness", "Gurim", "Gurim Effects",
    4, stipos, snomes, slim, NULL, loudness_novo, loudness_porta,
    NULL, loudness_processar, NULL, NULL, NULL, loudness_liberar
};
