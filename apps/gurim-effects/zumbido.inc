/* Cancelador de zumbido da rede elétrica. Nas pausas da fala mede a altura e a fase de cada múltiplo de 50 ou
   60 Hz e subtrai uma cópia deles. Um notch estreito ressoa na própria frequência quando a voz passa por perto
   (3 Hz de largura = 80 dB por segundo): cada palavra terminava com um apito de 120 Hz. Aqui nada ressoa, porque
   o que se subtrai não depende da fala. */
enum { ZUM_MAX=80, ZUM_PASSO=60, ZUM_MINIMOS=16 };
typedef struct {
    float *portas[3];
    double taxa, fase, freq;
    float cosseno[ZUM_MAX], seno[ZUM_MAX], giro_c[ZUM_MAX], giro_s[ZUM_MAX];
    float soma_c[ZUM_MAX], soma_s[ZUM_MAX];            /* correlação do bloco */
    float med_c[ZUM_MAX], med_s[ZUM_MAX], pot[ZUM_MAX]; /* média lenta e potência média */
    float alvo_c[ZUM_MAX], alvo_s[ZUM_MAX], uso_c[ZUM_MAX], uso_s[ZUM_MAX], delta_c[ZUM_MAX], delta_s[ZUM_MAX];
    float minimos[ZUM_MINIMOS], rede;
    double energia;
    int total, bloco, n, passo, vistos, contagem, indice;
} Zumbido;

static void zum_giro(Zumbido *z)
{
    for (int h=0;h<z->total;++h) {
        double w=6.283185307179586*fmod(z->fase*(h+1),1.), g=6.283185307179586*z->freq*(h+1)/z->taxa;
        z->cosseno[h]=(float)cos(w); z->seno[h]=(float)sin(w);
        z->giro_c[h]=(float)cos(g);  z->giro_s[h]=(float)sin(g);
    }
}

static void zum_zerar(Zumbido *z, float rede)
{
    float *portas[3]; double taxa=z->taxa;
    memcpy(portas,z->portas,sizeof portas);
    memset(z,0,sizeof *z);
    memcpy(z->portas,portas,sizeof portas);
    z->taxa=taxa; z->rede=rede; z->freq=rede;
    z->total=(int)fmin(ZUM_MAX,fmin(4200.,taxa*.45)/rede);
    z->bloco=(int)lround(taxa*3./rede);      /* três voltas da rede: os múltiplos não se misturam */
    for (int i=0;i<ZUM_MINIMOS;++i) z->minimos[i]=1e9f;
    zum_giro(z);
}

static void *zum_novo(const Plugin *d, U hz)
{
    (void)d;
    Zumbido *z=hz<8000?NULL:calloc(1,sizeof *z);
    if (z) { z->taxa=(double)hz; zum_zerar(z,60.f); }
    return z;
}
static void zum_conectar(void *ptr, U i, float *porta) { if (i<3) ((Zumbido *)ptr)->portas[i]=porta; }
static void zum_ativar(void *ptr) { zum_zerar(ptr,((Zumbido *)ptr)->rede); }

static void zum_aprender(Zumbido *z)
{
    float e=(float)(z->energia/z->bloco), menor=1e9f, k=2.f/(float)z->bloco;
    /* Menor energia dos últimos 8 s: perto dela só há o ruído de fundo. */
    if (++z->contagem>=10) { z->contagem=0; z->indice=(z->indice+1)%ZUM_MINIMOS; z->minimos[z->indice]=1e9f; }
    z->minimos[z->indice]=fminf(z->minimos[z->indice],e);
    for (int i=0;i<ZUM_MINIMOS;++i) menor=fminf(menor,z->minimos[i]);
    int pausa=e<=menor*2.5f && e>1e-12f;
    /* A rede oscila alguns centésimos de Hz. A fase comum aos múltiplos corrige isso a cada bloco; durante a fala
       vale só o de 50 ou 60 Hz, abaixo da voz, e só se ele estiver com a altura de sempre. */
    if (z->vistos>3) {
        double erro=0., peso=1e-15, a=z->soma_c[0]*k, b=z->soma_s[0]*k, m0=hypot(z->med_c[0],z->med_s[0]);
        int ate=pausa?z->total:(fabs(hypot(a,b)-m0)<.3*m0?1:0);
        for (int h=0;h<ate;++h) {
            double c=z->soma_c[h]*k, s=z->soma_s[h]*k, mc=z->med_c[h], ms=z->med_s[h], m=mc*mc+ms*ms;
            if (m<4.*fmax(0.,z->pot[h]-m)) continue;    /* múltiplo que ainda não se firmou */
            erro+=(h+1)*(s*mc-c*ms); peso+=(double)(h+1)*(h+1)*m;
        }
        double giro=fmax(-.6,fmin(.6,erro/peso))/6.283185307179586;
        z->fase+=.35*giro; z->fase-=floor(z->fase);
        z->freq+=.05*giro*z->taxa/z->bloco;
        z->freq=fmax(z->rede*.99,fmin(z->rede*1.01,z->freq));
    }
    if (!pausa && z->vistos>3) {        /* o de 50 ou 60 Hz fica abaixo da voz: acompanha a altura mesmo na fala */
        float c=z->soma_c[0]*k, s=z->soma_s[0]*k;
        if (hypotf(c-z->med_c[0],s-z->med_s[0])<.3f*hypotf(z->med_c[0],z->med_s[0])) {
            z->med_c[0]+=.1f*(c-z->med_c[0]); z->med_s[0]+=.1f*(s-z->med_s[0]);
            z->alvo_c[0]=z->med_c[0]; z->alvo_s[0]=z->med_s[0];
        }
    }
    if (pausa) {
        if (z->vistos<1000) ++z->vistos;
        float mu=fmaxf(.06f,1.f/(float)z->vistos);
        for (int h=0;h<z->total;++h) {
            float c=z->soma_c[h]*k, s=z->soma_s[h]*k;
            z->med_c[h]+=mu*(c-z->med_c[h]); z->med_s[h]+=mu*(s-z->med_s[h]);
            z->pot[h]+=mu*(c*c+s*s-z->pot[h]);
        }
        for (int h=0;h<z->total;++h) {
            float m=z->med_c[h]*z->med_c[h]+z->med_s[h]*z->med_s[h];
            float ruido=fmaxf(0.f,z->pot[h]-m)*mu;          /* só subtrai o que se repete na mesma fase */
            float g=z->vistos<4||m<1e-16f?0.f:fmaxf(0.f,1.f-4.f*ruido/m);
            z->alvo_c[h]=g*z->med_c[h]; z->alvo_s[h]=g*z->med_s[h];
        }
    }
    float passos=(float)(z->bloco/ZUM_PASSO);
    for (int h=0;h<z->total;++h) {
        z->delta_c[h]=(z->alvo_c[h]-z->uso_c[h])/passos; z->delta_s[h]=(z->alvo_s[h]-z->uso_s[h])/passos;
        z->soma_c[h]=z->soma_s[h]=0.f;
    }
    z->energia=0.; z->n=0;
    zum_giro(z);
}

static void zum_rodar(void *ptr, U n)
{
    Zumbido *z=ptr;
    float rede=*z->portas[2]<55.f?50.f:60.f;
    if (rede!=z->rede) zum_zerar(z,rede);
    const int total=z->total;
    for (U i=0;i<n;++i) {
        float x=z->portas[0][i]; if (!isfinite(x)) x=0.f;
        float y=0.f;
        for (int h=0;h<total;++h) {
            float c=z->cosseno[h], s=z->seno[h];
            y+=z->uso_c[h]*c-z->uso_s[h]*s;
            z->soma_c[h]+=x*c; z->soma_s[h]-=x*s;
            z->cosseno[h]=c*z->giro_c[h]-s*z->giro_s[h];
            z->seno[h]=s*z->giro_c[h]+c*z->giro_s[h];
        }
        y=x-y;
        z->energia+=(double)y*y;
        z->portas[1][i]=y;
        z->fase+=z->freq/z->taxa; if (z->fase>=1.) z->fase-=1.;
        if (++z->passo>=ZUM_PASSO) {
            z->passo=0;
            for (int h=0;h<total;++h) { z->uso_c[h]+=z->delta_c[h]; z->uso_s[h]+=z->delta_s[h]; }
        }
        if (++z->n>=z->bloco) { zum_aprender(z); z->passo=0; }
    }
}

static const int zum_tipos[]={9,10,5};
static const char *zum_nomes[]={"In","Out","Freq"};
static const Limite zum_limites[]={{0},{0},{3,50.f,60.f}};
static const Plugin zumbido_rede={
    59331,"gurim_zumbido",4,"Gurim Zumbido","Gurim","Gurim Effects",
    3,zum_tipos,zum_nomes,zum_limites,NULL,zum_novo,zum_conectar,zum_ativar,
    zum_rodar,NULL,NULL,NULL,free
};
