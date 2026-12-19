/* O RNNoise fornece a probabilidade de fala. Somente o DeepFilterNet
   modifica o áudio. O detector não acrescenta búfer ao caminho de saída. */
enum {
    DF_ENTRADA, DF_SAIDA, DF_ATENUACAO, DF_MIN_SNR, DF_MAX_ERB,
    DF_MAX_DF, DF_BUFFER, DF_POS_FILTRO, DF_PORTAS
};

typedef struct {
    void *biblioteca;
    Vigia v;
    RnCanal *detector;
    const float *entrada;
    float controles[DF_PORTAS];
    float fala, atenuacao;
    unsigned manter;
} DeepAdaptativo;

static void deep_liberar(void *instancia)
{
    DeepAdaptativo *a=instancia;
    if (a->v.filtro)
        vigia_liberar(&a->v);
    if (a->biblioteca)
        dlclose(a->biblioteca);
    if (a->detector)
        rn_liberar(a->detector);
    free(a);
}

static void *deep_novo(const Plugin *descricao, U hz)
{
    (void)descricao;
    if (hz!=48000)
        return NULL;
    DeepAdaptativo *a=calloc(1,sizeof *a);
    if (!a)
        return NULL;
    a->biblioteca=abrir_ladspa_local("libdeep_filter_ladspa.so");
    if (!a->biblioteca)
        goto falha;
    const Plugin *filtro=deep_original(a->biblioteca);
    if (!filtro)
        goto falha;
    a->v.estado=filtro->novo(filtro,hz);
    if (!a->v.estado)
        goto falha;
    a->v.filtro=filtro;

    /* Um caminho fixo e conservador continua disponível sem o detector. */
    a->detector=rn_novo(NULL,hz);
    a->atenuacao=15.f;
    a->controles[DF_ATENUACAO]=roundf(a->atenuacao*4.f)*.25f;
    a->controles[DF_MIN_SNR]=-15.f;
    a->controles[DF_MAX_ERB]=32.f;
    a->controles[DF_MAX_DF]=20.f;
    a->controles[DF_BUFFER]=2.f;  /* 20 ms de folga contra underrun */
    a->controles[DF_POS_FILTRO]=0.f;
    for (U i=DF_ATENUACAO;i<DF_PORTAS;++i)
        vigia_conectar(&a->v,i,&a->controles[i]);
    return a;
falha:
    deep_liberar(a);
    return NULL;
}

static void deep_conectar(void *instancia, U porta, float *amostras)
{
    DeepAdaptativo *a=instancia;
    if (porta==DF_ENTRADA)
        a->entrada=amostras;
    if (porta<=DF_SAIDA)
        vigia_conectar(&a->v,porta,amostras);
}

static void deep_ativar(void *instancia)
{
    DeepAdaptativo *a=instancia;
    if (a->v.filtro->ativar)
        a->v.filtro->ativar(a->v.estado);
}

static void deep_parar(void *instancia)
{
    DeepAdaptativo *a=instancia;
    if (a->v.filtro->parar)
        a->v.filtro->parar(a->v.estado);
}

static void deep_proteger_fala(DeepAdaptativo *a, U n)
{
    RnCanal *r=a->detector;
    for (U i=0;i<n;++i) {
        float amostra=a->entrada[i];
        r->entrada[r->pos++]=isfinite(amostra)?amostra*32768.f:0.f;
        if (r->pos!=QUADRO_RN)
            continue;
        r->pos=0;
        float p=r->processar(r->estado,r->saida,r->entrada);
        if (!isfinite(p))
            p=.5f;
        if (p>.35f)
            a->manter=18; /* 180 ms para finais de palavras e pausas curtas */
        float alvo=fminf(1.f,fmaxf(0.f,(p-.10f)/.52f));
        if (a->manter) {
            --a->manter;
            alvo=fmaxf(.60f,alvo);
        }
        a->fala += (alvo-a->fala)*(alvo>a->fala?.65f:.042f);
        float atenuacao=24.f-11.f*a->fala;
        a->atenuacao += (atenuacao-a->atenuacao)*(atenuacao<a->atenuacao?.55f:.045f);
    }
    a->controles[DF_ATENUACAO]=roundf(a->atenuacao*4.f)*.25f;
}

static void deep_processar(void *instancia, U n)
{
    DeepAdaptativo *a=instancia;
    if (a->detector)
        deep_proteger_fala(a,n);
    a->v.filtro->processar(a->v.estado,n);
    vigia_depois(&a->v,a->v.portas[DF_ENTRADA],a->v.portas[DF_SAIDA],n);
}

static const Plugin deep_adaptativo = {
    59326, "gurim_deep_adaptativo", 0, "Gurim DeepFilterNet Adaptativo", "Gurim", "Gurim Effects",
    2, volume_tipos, volume_nomes, volume_limites, NULL, deep_novo, deep_conectar,
    deep_ativar, deep_processar, NULL, NULL, deep_parar, deep_liberar
};
