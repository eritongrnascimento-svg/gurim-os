/* Redução de fundo com histerese e antecipação de 4 ms. */
typedef struct {
    float *portas[4];
    float abrir, fechar, piso, limiar_anterior, reducao_anterior;
    float ataque, retorno, silenciar, detectar, decair, envelope, nivel, grave, passo_grave;
    unsigned tamanho, cursor, reserva, retencao;
    int aberto;
    float atraso[];
} GateVoz;

static void *gate_novo(const Plugin *d, U hz)
{
    (void)d;
    if (hz < 8000 || hz > 384000)
        return NULL;
    unsigned tamanho=(unsigned)((hz*4+999)/1000);
    GateVoz *g=calloc(1,sizeof *g+tamanho*sizeof(float));
    if (!g)
        return NULL;
    g->tamanho=tamanho;
    g->reserva=(unsigned)(hz*12/100);
    g->ataque=coeficiente(hz,.0013f);
    g->retorno=coeficiente(hz,.09f);
    g->silenciar=coeficiente(hz,.028f);
    g->detectar=coeficiente(hz,.00065f);
    g->decair=coeficiente(hz,.022f);
    g->passo_grave=1.f-expf(-6.283185307f*115.f/hz);
    g->limiar_anterior=1.f;
    return g;
}

static void gate_conectar(void *ptr, U i, float *porta)
{
    GateVoz *g=ptr;
    if (i<4)
        g->portas[i]=porta;
}

static void gate_ativar(void *ptr)
{
    GateVoz *g=ptr;
    g->cursor=g->retencao=0;
    g->aberto=0;
    g->envelope=g->grave=0.f;
    g->nivel=0.f;
    memset(g->atraso,0,g->tamanho*sizeof(float));
}

static void gate_rodar(void *ptr, U n)
{
    GateVoz *g=ptr;
    float limiar=*g->portas[2], reducao=*g->portas[3];
    if (limiar!=g->limiar_anterior || reducao!=g->reducao_anterior) {
        g->abrir=powf(10.f,limiar*.05f);
        g->fechar=.631f*g->abrir;
        g->piso=reducao>=80.f?0.f:powf(10.f,-reducao*.05f);
        g->limiar_anterior=limiar;
        g->reducao_anterior=reducao;
    }
    for (U i=0;i<n;++i) {
        float bruto=g->portas[0][i];
        float x=isfinite(bruto)?bruto:0.f;
        g->grave+=g->passo_grave*(x-g->grave);
        float v=fabsf(x-g->grave);
        g->envelope+=(v-g->envelope)*(v>g->envelope?g->detectar:g->decair);
        if (g->envelope>=g->abrir || (g->aberto && g->envelope>=g->fechar)) {
            g->aberto=1;
            g->retencao=g->reserva;
        } else if (g->retencao) {
            --g->retencao;
        } else {
            g->aberto=0;
        }
        float alvo=g->aberto?1.f:g->piso;
        float retorno=g->piso==0.f?g->silenciar:g->retorno;
        g->nivel+=(alvo-g->nivel)*(alvo>g->nivel?g->ataque:retorno);
        if (alvo==0.f && g->nivel<.001f)
            g->nivel=0.f;
        float atraso=g->atraso[g->cursor];
        g->atraso[g->cursor]=x;
        if (++g->cursor==g->tamanho)
            g->cursor=0;
        g->portas[1][i]=atraso*g->nivel;
    }
}

static const int gate_tipos[]={9,10,5,5};
static const char *gate_nomes[]={"In","Out","Threshold (dB)","Reduction (dB)"};
static const Limite gate_limites[]={{0},{0},{3,-65.f,-30.f},{3,12.f,80.f}};
static const Plugin gate_voz={
    59327,"gurim_noise_gate",4,"Gurim Noise Gate","Gurim","Gurim Effects",
    4,gate_tipos,gate_nomes,gate_limites,NULL,gate_novo,gate_conectar,gate_ativar,
    gate_rodar,NULL,NULL,NULL,free
};

/* Reduz rajadas agudas pelo balanço de energia entre a voz e os agudos. */
typedef struct {
    float *in, *out;
    float b0,b1,b2,a1,a2,z1,z2;
    float alta, total, ganho, resposta, retorno, suavizar, base, passo_base;
} DeesserVoz;

static void *deesser_novo(const Plugin *d, U hz)
{
    (void)d;
    if (hz<12000)
        return NULL;
    DeesserVoz *a=calloc(1,sizeof *a);
    if (!a)
        return NULL;
    float w=6.283185307f*4600.f/hz;
    float cos_w=cosf(w);
    float alpha=.70710678f*sinf(w);
    a->b0=.5f*(1.f+cos_w)/(1.f+alpha);
    a->b1=-2.f*a->b0;
    a->b2=a->b0;
    a->a1=-2.f*cos_w/(1.f+alpha);
    a->a2=(1.f-alpha)/(1.f+alpha);
    a->resposta=coeficiente(hz,.002f);
    a->retorno=coeficiente(hz,.055f);
    a->suavizar=coeficiente(hz,.003f);
    a->passo_base=1.f-expf(-6.283185307f*3200.f/hz);
    return a;
}

static void deesser_conectar(void *ptr, U i, float *porta)
{
    DeesserVoz *a=ptr;
    if (i==0)
        a->in=porta;
    else if (i==1)
        a->out=porta;
}

static void deesser_ativar(void *ptr)
{
    DeesserVoz *a=ptr;
    a->alta=a->total=a->z1=a->z2=a->ganho=a->base=0.f;
}

static void deesser_rodar(void *ptr, U n)
{
    DeesserVoz *a=ptr;
    for (U i=0;i<n;++i) {
        float v=a->in[i];
        float x=isfinite(v)?v:0.f;
        float alta=a->b0*x+a->z1;
        a->z1=a->b1*x-a->a1*alta+a->z2;
        a->z2=a->b2*x-a->a2*alta;
        float h=alta*alta, t=x*x;
        a->alta+=(h-a->alta)*(h>a->alta?a->resposta:a->retorno);
        a->total+=(t-a->total)*(t>a->total?a->resposta:a->retorno);
        float excesso=faixa01((a->alta/(a->total+1e-9f)-.21f)*1.8f);
        /* Fundo muito baixo não controla o ganho da próxima sílaba. */
        float vigor=faixa01((a->alta-3e-7f)*320000.f);
        float reducao=.65f*excesso*vigor;
        a->ganho+=(reducao-a->ganho)*(reducao>a->ganho?a->suavizar:a->retorno);
        a->base+=a->passo_base*(x-a->base);
        a->out[i]=x-a->ganho*(x-a->base);
    }
}

static const Plugin deesser_voz={
    59328,"gurim_deesser_voz",4,"Gurim De-esser","Gurim","Gurim Effects",
    2,volume_tipos,volume_nomes,volume_limites,NULL,deesser_novo,deesser_conectar,
    deesser_ativar,deesser_rodar,NULL,NULL,NULL,free
};

/* Notch IIR de largura constante em Hz. Coeficientes em precisão dupla
   mantêm a rejeição estreita perto da rede sem alargar os harmônicos altos. */
typedef struct {
    float *portas[4];
    double taxa, b0,b1,b2,a1,a2,z1,z2;
    float frequencia, largura;
} NotchRede;

static void *notch_novo(const Plugin *d, U hz)
{
    (void)d;
    if (hz<8000)
        return NULL;
    NotchRede *r=calloc(1,sizeof *r);
    if (r)
        r->taxa=(double)hz;
    return r;
}

static void notch_conectar(void *ptr, U i, float *porta)
{
    NotchRede *r=ptr;
    if (i<4)
        r->portas[i]=porta;
}

static void notch_ativar(void *ptr)
{
    NotchRede *r=ptr;
    r->z1=r->z2=0.;
}

static void notch_rodar(void *ptr, U n)
{
    NotchRede *r=ptr;
    float f=fmaxf(20.f,fminf(500.f,*r->portas[2]));
    float largura=fmaxf(1.f,fminf(12.f,*r->portas[3]));
    if (f!=r->frequencia || largura!=r->largura) {
        double omega=6.283185307179586*(double)f/r->taxa;
        double alpha=sin(omega)*(double)largura/(2.*(double)f);
        double norma=1./(1.+alpha);
        r->b0=r->b2=norma;
        r->b1=r->a1=-2.*cos(omega)*norma;
        r->a2=(1.-alpha)*norma;
        r->frequencia=f;
        r->largura=largura;
    }
    for (U i=0;i<n;++i) {
        float entrada=r->portas[0][i];
        double x=isfinite(entrada)?entrada:0.;
        double y=r->b0*x+r->z1;
        r->z1=r->b1*x-r->a1*y+r->z2;
        r->z2=r->b2*x-r->a2*y;
        r->portas[1][i]=(float)y;
    }
    if (fabs(r->z1)+fabs(r->z2)<1e-24)
        r->z1=r->z2=0.;
}

static const char *notch_nomes[]={"In","Out","Freq","Width"};
static const Limite notch_limites[]={{0},{0},{3,20.f,500.f},{3,1.f,12.f}};
static const Plugin notch_rede={
    59330,"gurim_notch_rede",4,"Gurim Notch","Gurim","Gurim Effects",
    4,gate_tipos,notch_nomes,notch_limites,NULL,notch_novo,notch_conectar,notch_ativar,
    notch_rodar,NULL,NULL,NULL,free
};
