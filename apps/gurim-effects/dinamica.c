#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdio.h>
#include <limits.h>
// Gurim Effects. Interface binária LADSPA 1.1, uma instância por canal.
#include <math.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <fcntl.h>
#include <sys/mman.h>
#include <unistd.h>
typedef unsigned long U;
typedef struct { int tipo; float min,max; } Limite;
typedef struct Plugin {
 U id; const char *rotulo; int propriedades;
 const char *nome,*autor,*licenca; U total; const int *tipos;
 const char **nomes; const Limite *limites; void *dados;
 void *(*novo)(const struct Plugin*,U);
 void (*conectar)(void*,U,float*);
 void (*ativar)(void*);
 void (*processar)(void*,U);
 void (*somar)(void*,U);
 void (*ganho)(void*,float);
 void (*parar)(void*);
 void (*liberar)(void*);
} Plugin;

typedef struct {
 float *p[8], ataque, soltar, lento, filtro, comp_ataque, comp_soltar;
 float env, sibilo, grave, porta, auto_ganho, comp;
} Canal;

static void reset(void *ptr) {
 Canal *c=ptr;
 c->env=c->sibilo=c->grave=0;
 c->porta=c->auto_ganho=c->comp=1;
}
static void *novo(const Plugin *d,U hz) {
 (void)d;
 Canal *c=calloc(1,sizeof *c);
 if(!c || !hz){free(c);return NULL;}
 c->ataque=1-expf(-500.f/hz);
 c->soltar=1-expf(-8.f/hz);
 c->lento=1-expf(-1.f/hz);
 c->filtro=1-expf(-34558.f/hz);
 c->comp_ataque=1-expf(-50.f/hz);   /* compressor do Easy Effects: ataque 20 ms */
 c->comp_soltar=1-expf(-10.f/hz);   /* e soltura 100 ms */
 reset(c);
 return c;
}
static void conectar(void *ptr,U i,float *p) {
 if(i<8)((Canal*)ptr)->p[i]=p;
}
static void processar(void *ptr,U n) {
 Canal *c=ptr;
 float **p=c->p;
 float limiar=*p[2], teto=*p[6], ganho=*p[7];
 int comprimir=*p[3]>.5f, deesser=*p[4]>.5f, automatico=*p[5]>.5f;
 for(U i=0;i<n;i++) {
  float x=p[0][i];
  if(!isfinite(x)) x=0;
  float a=fabsf(x);
  c->env+=(a-c->env)*(a>c->env?c->ataque:c->soltar);
  float alvo=limiar>0 ? .13f+.87f*fminf(1,c->env/limiar) : 1;
  c->porta+=(alvo-c->porta)*(alvo>c->porta?c->ataque:c->soltar);
  if(deesser){
   c->grave+=c->filtro*(x-c->grave);
   float agudo=x-c->grave;
   float s=fabsf(agudo);
   c->sibilo+=(s-c->sibilo)*(s>c->sibilo?c->ataque:c->soltar);
   float peso=fminf(.55f,fmaxf(0,(c->sibilo-.36f*c->env)/(.01f+c->env)));
   x-=peso*agudo;
  }
  if(automatico && c->env>.018f) {
   float g=fmaxf(.5f,fminf(2,.14f/c->env));
   c->auto_ganho+=(g-c->auto_ganho)*c->lento;
  }
  float nivel=c->env*c->auto_ganho;
  /* limiar −12 dB (0,251) e razão 4:1, como no Easy Effects que ficou sem chiado (13/12) */
  float g=comprimir && nivel>.2512f ? powf(nivel/.2512f,-.75f) : 1;
  c->comp+=(g-c->comp)*(g<c->comp?c->comp_ataque:c->comp_soltar);
  x*=c->porta*c->comp*c->auto_ganho*ganho;
  if(teto>0 && fabsf(x)>.8f*teto)
   x=copysignf(teto*(1-.2f/(1+5*(fabsf(x)/teto-.8f))),x);
  p[1][i]=x;
 }
}
static const int tipos[]={9,10,5,5,5,5,5,5};
static const char *nomes[]={"In","Out","Gate","Comp","DeEsser","AGC","Ceiling","Gain"};
static const Limite limites[]={{0},{0},{3,0,.1f},{3,0,1},{3,0,1},{3,0,1},{3,0,1},{3,0,4}};
static const Plugin plugin={59321,"gurim_dynamics",4,"Gurim Dynamics","Gurim","Gurim Effects",
 8,tipos,nomes,limites,NULL,novo,conectar,reset,processar,NULL,NULL,NULL,free};

// Matriz estéreo com reforço relativo do componente lateral e margem para picos.
static void largura(void *ptr,U n) {
 float **p=((Canal*)ptr)->p;
 for(U i=0;i<n;i++){
  float l=p[0][i],r=p[1][i];
  p[2][i]=.90f*l-.10f*r;
  p[3][i]=.90f*r-.10f*l;
 }
}
static const int stipos[]={9,9,10,10};
static const char *snomes[]={"L","R","Left","Right"};
static const Limite slim[]={{0},{0},{0},{0}};
static const Plugin stereo={59322,"gurim_width",4,"Gurim Width","Gurim","Gurim Effects",
 4,stipos,snomes,slim,NULL,novo,conectar,reset,largura,NULL,NULL,NULL,free};

/* Controle de volume do microfone. O cliente mantém apenas um valor
   compartilhado por sessão. A thread de áudio não usa IPC bloqueante. */
typedef struct {
    float *entrada, *saida, nivel, rampa;
    const unsigned char *alvo;
} VolumeMic;

static void *volume_novo(const Plugin *d, U hz)
{
    (void)d;
    VolumeMic *v = calloc(1, sizeof *v);
    if (!v || !hz) {
        free(v);
        return NULL;
    }
    v->nivel = 1.f;
    v->rampa = 1.f - expf(-500.f / hz);
    const char *caminho = getenv("GURIM_VOLUME_MIC");
    if (caminho) {
        int fd = open(caminho, O_RDONLY | O_CLOEXEC);
        if (fd >= 0) {
            void *mapa = mmap(NULL, 1, PROT_READ, MAP_SHARED, fd, 0);
            if (mapa != MAP_FAILED) {
                v->alvo = mapa;
                v->nivel = fminf(*v->alvo, 100) * .01f;
            }
            close(fd);
        }
    }
    return v;
}

static void volume_porta(void *ptr, U i, float *dados)
{
    VolumeMic *v = ptr;
    if (i == 0)
        v->entrada = dados;
    else if (i == 1)
        v->saida = dados;
}

static void volume_processar(void *ptr, U n)
{
    VolumeMic *v = ptr;
    float alvo = v->alvo ? fminf(__atomic_load_n(v->alvo, __ATOMIC_RELAXED), 100) * .01f : 1.f;
    for (U i = 0; i < n; ++i) {
        v->nivel += v->rampa * (alvo - v->nivel);
        if (fabsf(v->nivel - alvo) < .0001f)
            v->nivel = alvo;
        v->saida[i] = fmaxf(-1.f, fminf(1.f, v->entrada[i])) * v->nivel;
    }
}

static void volume_liberar(void *ptr)
{
    VolumeMic *v = ptr;
    if (v->alvo)
        munmap((void *)v->alvo, 1);
    free(v);
}

static const int volume_tipos[] = {9, 10};
static const char *volume_nomes[] = {"In", "Out"};
static const Limite volume_limites[] = {{0}, {0}};
static const Plugin volume = {
    59323, "gurim_mic_volume", 4, "Gurim Microphone Volume", "Gurim", "Gurim Effects",
    2, volume_tipos, volume_nomes, volume_limites, NULL, volume_novo, volume_porta,
    NULL, volume_processar, NULL, NULL, NULL, volume_liberar
};

/* Adaptador RNNoise de 10 ms. A fila tem tamanho fixo e aceita qualquer
   quantidade de amostras por chamada do PipeWire. */
enum { QUADRO_RN = 480 };

typedef struct {
    void *biblioteca, *estado;
    void (*destruir)(void *);
    float (*processar)(void *, float *, const float *);
    float *in, *out;
    float entrada[QUADRO_RN], saida[QUADRO_RN];
    unsigned pos;
} RnCanal;

static void rn_liberar(void *ptr)
{
    RnCanal *rn = ptr;
    if (rn->estado)
        rn->destruir(rn->estado);
    if (rn->biblioteca)
        dlclose(rn->biblioteca);
    free(rn);
}

static void *abrir_ladspa_local(const char *arquivo)
{
    Dl_info info;
    if (!dladdr((void *)abrir_ladspa_local, &info))
        return NULL;
    const char *barra = strrchr(info.dli_fname, '/');
    if (!barra)
        return NULL;
    char caminho[PATH_MAX];
    int tamanho = snprintf(caminho, sizeof caminho, "%.*s/ladspa/%s",
                           (int)(barra - info.dli_fname), info.dli_fname, arquivo);
    if (tamanho <= 0 || (size_t)tamanho >= sizeof caminho)
        return NULL;
    return dlopen(caminho, RTLD_NOW | RTLD_LOCAL);
}

static void *rn_novo(const Plugin *d, U hz)
{
    (void)d;
    if (hz != 48000)
        return NULL;
    RnCanal *rn = calloc(1, sizeof *rn);
    if (!rn)
        return NULL;
    rn->biblioteca = abrir_ladspa_local("librnnoise.so");
    if (!rn->biblioteca)
        rn->biblioteca = abrir_ladspa_local("librnnoise_ladspa.so");
    if (!rn->biblioteca)
        goto falhou;
    int (*tamanho_quadro)(void) = dlsym(rn->biblioteca, "rnnoise_get_frame_size");
    void *(*criar)(void *) = dlsym(rn->biblioteca, "rnnoise_create");
    rn->destruir = dlsym(rn->biblioteca, "rnnoise_destroy");
    rn->processar = dlsym(rn->biblioteca, "rnnoise_process_frame");
    if (!tamanho_quadro || tamanho_quadro() != QUADRO_RN || !criar || !rn->destruir || !rn->processar)
        goto falhou;
    rn->estado = criar(NULL);
    if (rn->estado)
        return rn;
falhou:
    rn_liberar(rn);
    return NULL;
}

static void rn_porta(void *ptr, U i, float *dados)
{
    RnCanal *rn = ptr;
    if (i == 0)
        rn->in = dados;
    else if (i == 1)
        rn->out = dados;
}

static void rn_rodar(void *ptr, U total)
{
    RnCanal *rn = ptr;
    for (U i = 0; i < total; ++i) {
        float amostra = rn->in[i];
        rn->entrada[rn->pos] = isfinite(amostra) ? amostra * 32768.f : 0.f;
        rn->out[i] = rn->saida[rn->pos] * (1.f / 32768.f);
        if (++rn->pos == QUADRO_RN) {
            rn->processar(rn->estado, rn->saida, rn->entrada);
            rn->pos = 0;
        }
    }
}

static const Plugin filtro_rn = {
    59324, "gurim_rnnoise", 4, "Gurim RNNoise", "Gurim", "Gurim Effects",
    2, volume_tipos, volume_nomes, volume_limites, NULL,
    rn_novo, rn_porta, NULL, rn_rodar, NULL, NULL, NULL, rn_liberar
};

#include "loudness.inc"
#include "deep_vigia.inc"
#include "chiado.inc"
#include "deep_voz.inc"
#include "gate_voz.inc"
#include "zumbido.inc"

const Plugin *ladspa_descriptor(U i)
{
    static const Plugin *const plugins[] = {&plugin, &stereo, &volume, &filtro_rn, &loudness, &deep_voz, &gate_voz, &deesser_voz, &zumbido_rede};
    return i < sizeof plugins / sizeof plugins[0] ? plugins[i] : NULL;
}
