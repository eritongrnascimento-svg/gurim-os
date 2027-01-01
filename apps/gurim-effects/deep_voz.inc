/* gurim_deep_voz: o DeepFilterNet limpa; o RNNoise só diz se há voz (não toca no som).
   Antes as duas IAs limpavam em série, com a segunda limitada a 10 dB: sobrava ruído na fala
   e o eco da sala ("voz dentro de um tambor"). Medidas em testes/effects-024.
   A probabilidade de voz serve para:
   - deixar o DeepFilterNet dormir em pausas longas (é quem gasta CPU);
   - com "Voice Gate" em 1, fechar a saída sem voz, seja qual for a altura do ruído.
   A detecção usa a entrada, e a saída sai pelo menos 20 ms depois: a porta abre antes da fala. */
enum {
    DV_ENTRADA, DV_SAIDA, DV_GATE = VIGIA_PORTAS, DV_CHIADO, DV_PORTAS,
    DV_BLOCO = 8192,      /* maior bloco do PipeWire */
    DV_SEGURA = 35,       /* 350 ms abertos depois da última voz */
    DV_COCHILO = 250      /* 2,5 s sem voz: o DeepFilterNet para */
};

typedef struct {
    void *biblioteca;
    Vigia v;
    RnCanal *detector;
    Chiado *chiado;
    const float *entrada, *gate, *reducao;
    float limpo[DV_BLOCO];     /* entrada do DeepFilterNet, já sem o ruído constante */
    float *saida;
    float ganho, abrir, fechar, energia, piso;
    unsigned sem_voz, atento;
} DeepVoz;

static const int dv_tipos[] = {9, 10, 5, 5, 5, 5, 5, 5, 5, 5};
static const char *dv_nomes[] = {
    "In", "Out", "Attenuation Limit (dB)", "Min processing threshold (dB)",
    "Max ERB processing threshold (dB)", "Max DF processing threshold (dB)",
    "Min Processing Buffer (frames)", "Post Filter Beta", "Voice Gate", "Noise Reduction (dB)"};
static const Limite dv_limites[] = {
    {0, 0, 0}, {0, 0, 0}, {0x143, 0, 100}, {0x43, -15, 35}, {0x143, -15, 35},
    {0x143, -15, 35}, {0x43, 0, 10}, {0x43, 0, .05f}, {3, 0, 1}, {3, 0, 30}};

static void dv_liberar(void *ptr)
{
    DeepVoz *d = ptr;
    if (d->v.filtro)
        vigia_liberar(&d->v);
    if (d->detector)
        rn_liberar(d->detector);
    free(d->chiado);
    if (d->biblioteca)
        dlclose(d->biblioteca);
    free(d);
}

static void *dv_novo(const Plugin *descricao, U hz)
{
    (void)descricao;
    if (hz != 48000)
        return NULL;
    DeepVoz *d = calloc(1, sizeof *d);
    if (!d)
        return NULL;
    d->abrir = 1.f - expf(-1.f / (48000 * .004f));
    d->fechar = 1.f - expf(-1.f / (48000 * .060f));
    d->ganho = 1.f;
    d->piso = 1.f;
    d->chiado = chi_novo();
    d->detector = rn_novo(NULL, hz);   /* sem ele, fica só a limpeza */
    d->biblioteca = abrir_ladspa_local("libdeep_filter_ladspa.so");
    const Plugin *filtro = d->biblioteca ? deep_original(d->biblioteca) : NULL;
    if (filtro) {
        d->v.geracao = sono_nova();
        d->v.estado = filtro->novo(filtro, hz);
        if (d->v.estado) {
            d->v.filtro = filtro;
            if (d->chiado)
                vigia_conectar(&d->v, DV_ENTRADA, d->limpo);
            return d;
        }
    }
    dv_liberar(d);
    return NULL;
}

static void dv_conectar(void *ptr, U porta, float *dados)
{
    DeepVoz *d = ptr;
    if (porta == DV_ENTRADA)
        d->entrada = dados;
    else if (porta == DV_SAIDA)
        d->saida = dados;
    else if (porta == DV_GATE)
        d->gate = dados;
    else if (porta == DV_CHIADO)
        d->reducao = dados;
    if (porta < DV_GATE && !(porta == DV_ENTRADA && d->chiado))
        vigia_conectar(&d->v, porta, dados);
}

static void dv_ativar(void *ptr)
{
    DeepVoz *d = ptr;
    d->sem_voz = 0;
    d->ganho = 1.f;
    if (d->chiado)
        chi_ativar(d->chiado);
    if (d->v.filtro->ativar)
        d->v.filtro->ativar(d->v.estado);
}

static void dv_parar(void *ptr)
{
    Vigia *v = &((DeepVoz *)ptr)->v;
    if (v->filtro->parar)
        v->filtro->parar(v->estado);
}

static void dv_ouvir(DeepVoz *d, U n)
{
    RnCanal *r = d->detector;
    for (U i = 0; i < n; ++i) {
        float x = isfinite(d->entrada[i]) ? d->entrada[i] : 0.f;
        d->energia += x * x;
        r->entrada[r->pos++] = x * 32768.f;
        if (r->pos != QUADRO_RN)
            continue;
        r->pos = 0;
        float e = d->energia / QUADRO_RN;
        d->energia = 0.f;
        /* cochilando, o detector só trabalha se o som sair do ambiente (4 dB) e por 1 s depois */
        if (e > 2.5f * d->piso && e > 1e-8f)
            d->atento = 100;
        else if (d->atento)
            --d->atento;
        float p = d->sem_voz > DV_COCHILO && !d->atento
                ? 0.f : r->processar(r->estado, r->saida, r->entrada);
        /* piso do ambiente: desce na hora, sobe devagar (uns 4 s) */
        d->piso = e < d->piso ? e : d->piso + (e - d->piso) * .0025f;
        /* quem já falava continua com pouca certeza; para começar exige mais.
           Um salto de 12 dB acorda o filtro (consoante antes da vogal), sem abrir a porta sozinho */
        if (!isfinite(p) || p > (d->sem_voz < DV_SEGURA ? .30f : .55f))
            d->sem_voz = 0;
        else if (e > 16.f * d->piso && e > 1e-7f && d->sem_voz > DV_COCHILO)
            d->sem_voz = DV_COCHILO - 20;
        else if (d->sem_voz < 100000)
            ++d->sem_voz;
    }
}

static void dv_processar(void *ptr, U n)
{
    DeepVoz *d = ptr;
    if (d->detector)
        dv_ouvir(d, n);
    if (d->chiado) {   /* também cochilando: é na pausa que se aprende o ruído */
        if (n > DV_BLOCO) {
            memset(d->saida, 0, n * sizeof(float));
            return;
        }
        chi_rodar(d->chiado, d->entrada, d->limpo, n, d->reducao ? *d->reducao : 0.f);
    }
    if (d->sem_voz > DV_COCHILO) {
        memset(d->saida, 0, n * sizeof(float));
        d->ganho = 0.f;
        return;
    }
    sono_bloco();
    d->v.filtro->processar(d->v.estado, n);
    vigia_depois(&d->v, d->v.portas[DV_ENTRADA], d->v.portas[DV_SAIDA], n);
    float alvo = d->gate && *d->gate > .5f && d->sem_voz > DV_SEGURA ? 0.f : 1.f;
    for (U i = 0; i < n; ++i) {
        d->ganho += (alvo - d->ganho) * (alvo > d->ganho ? d->abrir : d->fechar);
        d->saida[i] *= d->ganho;
    }
}

static const Plugin deep_voz = {
    59326, "gurim_deep_voz", 0, "Gurim DeepFilterNet Voz", "Gurim", "Gurim Effects",
    DV_PORTAS, dv_tipos, dv_nomes, dv_limites, NULL, dv_novo, dv_conectar,
    dv_ativar, dv_processar, NULL, NULL, dv_parar, dv_liberar
};
