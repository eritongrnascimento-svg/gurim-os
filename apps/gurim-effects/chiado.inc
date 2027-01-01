/* Redução do ruído constante (chiado do microfone) antes do DeepFilterNet. A IA solta o ruído cru por meio segundo
   sempre que a fala começa; aqui ele já chega baixo. O ruído de cada faixa é aprendido nas pausas e o ganho é o de
   Wiener com decisão dirigida, com um piso para não deixar som de "água". Atraso: 21 ms. */
enum { CHI_N=1024, CHI_SALTO=256, CHI_FAIXAS=CHI_N/2+1, CHI_MINIMOS=8, CHI_TROCA=120 };
typedef struct {
    float janela[CHI_N], giro_c[CHI_N/2], giro_s[CHI_N/2];
    float entrada[CHI_N], saida[CHI_N], re[CHI_N], im[CHI_N];
    float suave[CHI_FAIXAS], ruido[CHI_FAIXAS], limpo[CHI_FAIXAS], minimos[CHI_MINIMOS][CHI_FAIXAS], ganho[CHI_FAIXAS];
    int pos, quadros, indice, contagem;
} Chiado;

static void chi_fft(const Chiado *c, float *re, float *im)
{
    for (int i=1,j=0;i<CHI_N;++i) {
        int b=CHI_N>>1;
        for (;j&b;b>>=1) j^=b;
        j|=b;
        if (i<j) { float t=re[i]; re[i]=re[j]; re[j]=t; t=im[i]; im[i]=im[j]; im[j]=t; }
    }
    for (int m=1;m<CHI_N;m<<=1) {
        int passo=CHI_N/(2*m);
        for (int i=0;i<CHI_N;i+=2*m)
            for (int k=0;k<m;++k) {
                float wc=c->giro_c[k*passo], ws=c->giro_s[k*passo];
                float *ar=re+i+k, *ai=im+i+k, *br=ar+m, *bi=ai+m;
                float tr=*br*wc-*bi*ws, ti=*br*ws+*bi*wc;
                *br=*ar-tr; *bi=*ai-ti; *ar+=tr; *ai+=ti;
            }
    }
}

static void chi_ativar(Chiado *c)
{
    memset(c->entrada,0,sizeof c->entrada); memset(c->saida,0,sizeof c->saida);
    memset(c->suave,0,sizeof c->suave); memset(c->ruido,0,sizeof c->ruido); memset(c->limpo,0,sizeof c->limpo);
    for (int m=0;m<CHI_MINIMOS;++m) for (int k=0;k<CHI_FAIXAS;++k) c->minimos[m][k]=1e9f;
    for (int k=0;k<CHI_FAIXAS;++k) c->ganho[k]=1.f;
    c->pos=c->quadros=c->indice=c->contagem=0;
}

static Chiado *chi_novo(void)
{
    Chiado *c=calloc(1,sizeof *c);
    if (!c) return NULL;
    for (int i=0;i<CHI_N;++i) c->janela[i]=(float)sin(3.141592653589793*(i+.5)/CHI_N);
    for (int i=0;i<CHI_N/2;++i) {
        c->giro_c[i]=(float)cos(6.283185307179586*i/CHI_N);
        c->giro_s[i]=-(float)sin(6.283185307179586*i/CHI_N);
    }
    chi_ativar(c);
    return c;
}

static void chi_quadro(Chiado *c, float piso)
{
    float *re=c->re, *im=c->im, potencia=0.f;
    for (int i=0;i<CHI_N;++i) { re[i]=c->entrada[i]*c->janela[i]; im[i]=0.f; potencia+=re[i]*re[i]; }
    chi_fft(c,re,im);
    int mudo=potencia<1e-12f;       /* silêncio digital não é o ruído do microfone */
    if (!mudo) {
        if (c->quadros<1000) ++c->quadros;
        if (++c->contagem>=CHI_TROCA) {
            c->contagem=0; c->indice=(c->indice+1)%CHI_MINIMOS;
            for (int k=0;k<CHI_FAIXAS;++k) c->minimos[c->indice][k]=1e9f;
        }
    }
    float mu=fmaxf(.02f,1.f/(float)(c->quadros+1));
    for (int k=0;k<CHI_FAIXAS;++k) {
        float p=re[k]*re[k]+im[k]*im[k];
        if (!mudo) {
            c->suave[k]=c->quadros<3?p:.85f*c->suave[k]+.15f*p;
            if (c->quadros>12) c->minimos[c->indice][k]=fminf(c->minimos[c->indice][k],c->suave[k]);
            float menor=1e9f;
            for (int m=0;m<CHI_MINIMOS;++m) menor=fminf(menor,c->minimos[m][k]);
            /* só aprende enquanto a faixa está perto do menor valor dos últimos 5 s */
            if (c->quadros<=12 || c->suave[k]<4.f*menor) c->ruido[k]+=mu*(fminf(p,8.f*(c->ruido[k]+1e-9f)+(c->quadros<=12?1e9f:0.f))-c->ruido[k]);
            if (c->ruido[k]>6.f*menor && c->quadros>200) c->ruido[k]=2.f*menor;
        }
        float n=1.2f*c->ruido[k]+1e-12f;
        float previa=.96f*c->limpo[k]/n+.04f*fmaxf(0.f,p/n-1.f);
        float g=fmaxf(piso,previa/(1.f+previa));
        c->limpo[k]=g*g*p; c->ganho[k]=g;
    }
    for (int k=0;k<CHI_FAIXAS;++k) {
        float g=c->ganho[k];
        re[k]*=g; im[k]*=g;
        if (k && k<CHI_N/2) { re[CHI_N-k]=re[k]; im[CHI_N-k]=-im[k]; }
    }
    for (int i=0;i<CHI_N;++i) im[i]=-im[i];     /* volta: conjugado, mesma conta */
    chi_fft(c,re,im);
    memmove(c->saida,c->saida+CHI_SALTO,(CHI_N-CHI_SALTO)*sizeof(float));
    memset(c->saida+CHI_N-CHI_SALTO,0,CHI_SALTO*sizeof(float));
    for (int i=0;i<CHI_N;++i) c->saida[i]+=re[i]*c->janela[i]*(.5f/CHI_N);
    memmove(c->entrada,c->entrada+CHI_SALTO,(CHI_N-CHI_SALTO)*sizeof(float));
}

static void chi_rodar(Chiado *c, const float *in, float *out, U n, float reducao)
{
    float piso=powf(10.f,-fmaxf(0.f,fminf(30.f,reducao))*.05f);
    for (U i=0;i<n;++i) {
        float x=in[i];
        c->entrada[CHI_N-CHI_SALTO+c->pos]=isfinite(x)?x:0.f;
        out[i]=c->saida[c->pos];
        if (++c->pos==CHI_SALTO) { c->pos=0; chi_quadro(c,piso); }
    }
}
