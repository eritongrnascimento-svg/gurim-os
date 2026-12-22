/* Captura a tela pelo KWin (org.kde.KWin.ScreenShot2) e grava os pixels crus.
   O executável precisa ser o Exec= de um .desktop com
   X-KDE-DBUS-Restricted-Interfaces=org.kde.KWin.ScreenShot2.
   Fala com a libdbus por dlopen, sem precisar do pacote de desenvolvimento.
   Uso: gurim-captura-kwin <modo> [args] --raw ARQUIVO [--cursor 0|1] [--decoracao 0|1] [--sombra 0|1]
   Modos: workspace | tela | janela | area X Y L A | interativa-janela | interativa-tela | tela-nome NOME | janela-id UUID
   Na saída padrão: uma linha JSON com width, height, stride, format e scale.
*/
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

typedef struct DBusConnection DBusConnection;
typedef struct DBusMessage DBusMessage;
typedef uint32_t dbus_bool_t;
typedef uint32_t dbus_uint32_t;

typedef struct DBusError {
    const char *name;
    const char *message;
    unsigned int dummy1 : 1;
    unsigned int dummy2 : 1;
    unsigned int dummy3 : 1;
    unsigned int dummy4 : 1;
    unsigned int dummy5 : 1;
    void *padding1;
} DBusError;

typedef struct DBusMessageIter {
    void *dummy1;
    void *dummy2;
    uint32_t dummy3;
    int dummy4, dummy5, dummy6, dummy7, dummy8, dummy9, dummy10, dummy11;
    int pad1;
    void *pad2;
    void *pad3;
} DBusMessageIter;

enum { DBUS_BUS_SESSION = 0 };
#define DBUS_TYPE_INVALID 0
#define DBUS_TYPE_BYTE ((int)'y')
#define DBUS_TYPE_BOOLEAN ((int)'b')
#define DBUS_TYPE_INT32 ((int)'i')
#define DBUS_TYPE_UINT32 ((int)'u')
#define DBUS_TYPE_DOUBLE ((int)'d')
#define DBUS_TYPE_STRING ((int)'s')
#define DBUS_TYPE_ARRAY ((int)'a')
#define DBUS_TYPE_VARIANT ((int)'v')
#define DBUS_TYPE_DICT_ENTRY ((int)'e')
#define DBUS_TYPE_UNIX_FD ((int)'h')

static void (*p_error_init)(DBusError *);
static dbus_bool_t (*p_error_is_set)(const DBusError *);
static void (*p_error_free)(DBusError *);
static DBusConnection *(*p_bus_get)(int, DBusError *);
static DBusMessage *(*p_new_call)(const char *, const char *, const char *, const char *);
static void (*p_iter_init_append)(DBusMessage *, DBusMessageIter *);
static dbus_bool_t (*p_iter_append)(DBusMessageIter *, int, const void *);
static dbus_bool_t (*p_iter_open)(DBusMessageIter *, int, const char *, DBusMessageIter *);
static dbus_bool_t (*p_iter_close)(DBusMessageIter *, DBusMessageIter *);
static dbus_bool_t (*p_iter_init)(DBusMessage *, DBusMessageIter *);
static int (*p_iter_type)(DBusMessageIter *);
static void (*p_iter_recurse)(DBusMessageIter *, DBusMessageIter *);
static dbus_bool_t (*p_iter_next)(DBusMessageIter *);
static void (*p_iter_get_basic)(DBusMessageIter *, void *);
static char *(*p_iter_signature)(DBusMessageIter *);
static void (*p_free)(void *);
static DBusMessage *(*p_send_block)(DBusConnection *, DBusMessage *, int, DBusError *);
static void (*p_msg_unref)(DBusMessage *);
static const char *(*p_msg_error_name)(DBusMessage *);

static void *precisa(void *p, const char *nome) {
    if (!p) {
        fprintf(stderr, "libdbus sem %s\n", nome);
        exit(1);
    }
    return p;
}

static void carregar(void) {
    void *lib = dlopen("libdbus-1.so.3", RTLD_NOW);
    if (!lib) {
        fprintf(stderr, "Não abri a libdbus: %s\n", dlerror());
        exit(1);
    }
#define SYM(var, nome) var = precisa(dlsym(lib, nome), nome)
    SYM(p_error_init, "dbus_error_init");
    SYM(p_error_is_set, "dbus_error_is_set");
    SYM(p_error_free, "dbus_error_free");
    SYM(p_bus_get, "dbus_bus_get");
    SYM(p_new_call, "dbus_message_new_method_call");
    SYM(p_iter_init_append, "dbus_message_iter_init_append");
    SYM(p_iter_append, "dbus_message_iter_append_basic");
    SYM(p_iter_open, "dbus_message_iter_open_container");
    SYM(p_iter_close, "dbus_message_iter_close_container");
    SYM(p_iter_init, "dbus_message_iter_init");
    SYM(p_iter_type, "dbus_message_iter_get_arg_type");
    SYM(p_iter_recurse, "dbus_message_iter_recurse");
    SYM(p_iter_next, "dbus_message_iter_next");
    SYM(p_iter_get_basic, "dbus_message_iter_get_basic");
    SYM(p_iter_signature, "dbus_message_iter_get_signature");
    SYM(p_free, "dbus_free");
    SYM(p_send_block, "dbus_connection_send_with_reply_and_block");
    SYM(p_msg_unref, "dbus_message_unref");
    SYM(p_msg_error_name, "dbus_message_get_error_name");
#undef SYM
}

static void opcao(DBusMessageIter *dict, const char *chave, int ligado) {
    DBusMessageIter entry, variant;
    const char *k = chave;
    dbus_bool_t v = ligado ? 1 : 0;
    p_iter_open(dict, DBUS_TYPE_DICT_ENTRY, NULL, &entry);
    p_iter_append(&entry, DBUS_TYPE_STRING, &k);
    p_iter_open(&entry, DBUS_TYPE_VARIANT, "b", &variant);
    p_iter_append(&variant, DBUS_TYPE_BOOLEAN, &v);
    p_iter_close(&entry, &variant);
    p_iter_close(dict, &entry);
}

static void anexar_opcoes_e_fd(DBusMessage *msg, int cursor, int decoracao, int sombra, int fd) {
    DBusMessageIter args, dict;
    p_iter_init_append(msg, &args);
    p_iter_open(&args, DBUS_TYPE_ARRAY, "{sv}", &dict);
    opcao(&dict, "include-cursor", cursor);
    opcao(&dict, "include-decoration", decoracao);
    opcao(&dict, "include-shadow", sombra);
    opcao(&dict, "native-resolution", 1);
    opcao(&dict, "hide-caller-windows", 1);
    p_iter_close(&args, &dict);
    p_iter_append(&args, DBUS_TYPE_UNIX_FD, &fd);
}

static void anexar_prefixo_int(DBusMessage *msg, int x, int y, uint32_t w, uint32_t h,
                               int cursor, int decoracao, int sombra, int fd) {
    DBusMessageIter args, dict;
    p_iter_init_append(msg, &args);
    p_iter_append(&args, DBUS_TYPE_INT32, &x);
    p_iter_append(&args, DBUS_TYPE_INT32, &y);
    p_iter_append(&args, DBUS_TYPE_UINT32, &w);
    p_iter_append(&args, DBUS_TYPE_UINT32, &h);
    p_iter_open(&args, DBUS_TYPE_ARRAY, "{sv}", &dict);
    opcao(&dict, "include-cursor", cursor);
    opcao(&dict, "include-decoration", decoracao);
    opcao(&dict, "include-shadow", sombra);
    opcao(&dict, "native-resolution", 1);
    opcao(&dict, "hide-caller-windows", 1);
    p_iter_close(&args, &dict);
    p_iter_append(&args, DBUS_TYPE_UNIX_FD, &fd);
}

static void anexar_prefixo_str_u(DBusMessage *msg, int com_texto, const char *texto, int com_kind, uint32_t kind,
                                 int cursor, int decoracao, int sombra, int fd) {
    DBusMessageIter args, dict;
    p_iter_init_append(msg, &args);
    if (com_texto) {
        p_iter_append(&args, DBUS_TYPE_STRING, &texto);
    }
    if (com_kind) {
        p_iter_append(&args, DBUS_TYPE_UINT32, &kind);
    }
    p_iter_open(&args, DBUS_TYPE_ARRAY, "{sv}", &dict);
    opcao(&dict, "include-cursor", cursor);
    opcao(&dict, "include-decoration", decoracao);
    opcao(&dict, "include-shadow", sombra);
    opcao(&dict, "native-resolution", 1);
    opcao(&dict, "hide-caller-windows", 1);
    p_iter_close(&args, &dict);
    p_iter_append(&args, DBUS_TYPE_UNIX_FD, &fd);
}

static void json_escape(FILE *o, const char *s) {
    fputc('"', o);
    for (; s && *s; s++) {
        if (*s == '"' || *s == '\\') {
            fputc('\\', o);
        }
        if (*s >= 32) {
            fputc(*s, o);
        }
    }
    fputc('"', o);
}

static int ler_resposta(DBusMessage *reply, uint32_t *w, uint32_t *h, uint32_t *stride, uint32_t *format, double *scale,
                        char *extra, size_t extra_n) {
    DBusMessageIter args, arr, entry, var;
    if (!p_iter_init(reply, &args) || p_iter_type(&args) != DBUS_TYPE_ARRAY) {
        fprintf(stderr, "Resposta do KWin sem mapa.\n");
        return 0;
    }
    *w = *h = *stride = *format = 0;
    *scale = 1;
    extra[0] = 0;
    p_iter_recurse(&args, &arr);
    while (p_iter_type(&arr) == DBUS_TYPE_DICT_ENTRY) {
        char *chave = NULL;
        p_iter_recurse(&arr, &entry);
        if (p_iter_type(&entry) == DBUS_TYPE_STRING) {
            p_iter_get_basic(&entry, &chave);
        }
        p_iter_next(&entry);
        if (chave && p_iter_type(&entry) == DBUS_TYPE_VARIANT) {
            char *sig = p_iter_signature(&entry);
            p_iter_recurse(&entry, &var);
            int tipo = p_iter_type(&var);
            if (tipo == DBUS_TYPE_UINT32 || tipo == DBUS_TYPE_INT32) {
                uint32_t n = 0;
                p_iter_get_basic(&var, &n);
                if (!strcmp(chave, "width")) *w = n;
                else if (!strcmp(chave, "height")) *h = n;
                else if (!strcmp(chave, "stride")) *stride = n;
                else if (!strcmp(chave, "format")) *format = n;
            } else if (tipo == DBUS_TYPE_DOUBLE && !strcmp(chave, "scale")) {
                p_iter_get_basic(&var, scale);
            } else if (tipo == DBUS_TYPE_STRING && (!strcmp(chave, "screen") || !strcmp(chave, "windowId"))) {
                char *val = NULL;
                p_iter_get_basic(&var, &val);
                snprintf(extra, extra_n, "%s", val ? val : "");
            }
            if (sig) p_free(sig);
        }
        p_iter_next(&arr);
    }
    return *w > 0 && *h > 0 && *stride > 0;
}

static int gravar_tudo(int fd, const char *caminho, uint64_t bytes) {
    FILE *o = fopen(caminho, "wb");
    if (!o) {
        fprintf(stderr, "Não gravei %s: %s\n", caminho, strerror(errno));
        return 0;
    }
    char buf[1 << 16];
    uint64_t falta = bytes;
    while (falta) {
        size_t quer = falta > sizeof buf ? sizeof buf : (size_t)falta;
        ssize_t n = read(fd, buf, quer);
        if (n < 0) {
            if (errno == EINTR) continue;
            fprintf(stderr, "Leitura da captura falhou: %s\n", strerror(errno));
            fclose(o);
            return 0;
        }
        if (n == 0) break;
        if (fwrite(buf, 1, (size_t)n, o) != (size_t)n) {
            fclose(o);
            return 0;
        }
        falta -= (uint64_t)n;
    }
    fclose(o);
    if (falta) {
        fprintf(stderr, "Captura incompleta: faltam %llu bytes.\n", (unsigned long long)falta);
        return 0;
    }
    return 1;
}

static void uso(void) {
    fprintf(stderr,
            "Uso: gurim-captura-kwin <workspace|tela|janela|area X Y L A|interativa-janela|interativa-tela|tela-nome NOME|janela-id UUID> --raw ARQUIVO [--cursor 0|1] [--decoracao 0|1] [--sombra 0|1]\n");
}

int main(int argc, char **argv) {
    const char *modo = NULL, *raw = NULL, *nome = NULL;
    int cursor = 0, decoracao = 1, sombra = 1;
    int x = 0, y = 0;
    uint32_t larg = 0, alt = 0;
    carregar();
    for (int i = 1; i < argc; i++) {
        if (!strcmp(argv[i], "--raw") && i + 1 < argc) raw = argv[++i];
        else if (!strcmp(argv[i], "--cursor") && i + 1 < argc) cursor = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--decoracao") && i + 1 < argc) decoracao = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--sombra") && i + 1 < argc) sombra = atoi(argv[++i]);
        else if (!strcmp(argv[i], "area") && i + 4 < argc) {
            modo = "area";
            x = atoi(argv[++i]);
            y = atoi(argv[++i]);
            larg = (uint32_t)atoi(argv[++i]);
            alt = (uint32_t)atoi(argv[++i]);
        } else if (!strcmp(argv[i], "tela-nome") && i + 1 < argc) {
            modo = "tela-nome";
            nome = argv[++i];
        } else if (!strcmp(argv[i], "janela-id") && i + 1 < argc) {
            modo = "janela-id";
            nome = argv[++i];
        } else if (argv[i][0] != '-') {
            modo = argv[i];
        } else {
            uso();
            return 1;
        }
    }
    if (!modo || !raw) {
        uso();
        return 1;
    }

    const char *metodo = NULL;
    int tipo = 0; /* 0 opcoes, 1 area, 2 texto, 3 kind */
    uint32_t kind = 0;
    if (!strcmp(modo, "workspace")) metodo = "CaptureWorkspace";
    else if (!strcmp(modo, "tela")) metodo = "CaptureActiveScreen";
    else if (!strcmp(modo, "janela")) metodo = "CaptureActiveWindow";
    else if (!strcmp(modo, "area")) {
        metodo = "CaptureArea";
        tipo = 1;
        if (larg == 0 || alt == 0) {
            fprintf(stderr, "Área vazia.\n");
            return 1;
        }
    } else if (!strcmp(modo, "interativa-janela")) {
        metodo = "CaptureInteractive";
        tipo = 3;
        kind = 0;
    } else if (!strcmp(modo, "interativa-tela")) {
        metodo = "CaptureInteractive";
        tipo = 3;
        kind = 1;
    } else if (!strcmp(modo, "tela-nome")) {
        metodo = "CaptureScreen";
        tipo = 2;
    } else if (!strcmp(modo, "janela-id")) {
        metodo = "CaptureWindow";
        tipo = 2;
    } else {
        uso();
        return 1;
    }

    int tubos[2];
    if (pipe(tubos) != 0) {
        perror("pipe");
        return 1;
    }

    DBusError err;
    p_error_init(&err);
    DBusConnection *bus = p_bus_get(DBUS_BUS_SESSION, &err);
    if (p_error_is_set(&err) || !bus) {
        fprintf(stderr, "D-Bus: %s\n", err.message ? err.message : "sem sessão");
        return 1;
    }
    DBusMessage *msg = p_new_call("org.kde.KWin", "/org/kde/KWin/ScreenShot2", "org.kde.KWin.ScreenShot2", metodo);
    if (!msg) return 1;
    if (tipo == 0) anexar_opcoes_e_fd(msg, cursor, decoracao, sombra, tubos[1]);
    else if (tipo == 1) anexar_prefixo_int(msg, x, y, larg, alt, cursor, decoracao, sombra, tubos[1]);
    else anexar_prefixo_str_u(msg, tipo == 2, nome, tipo == 3, kind, cursor, decoracao, sombra, tubos[1]);
    close(tubos[1]);

    int espera = (tipo == 3) ? 300000 : 60000;
    DBusMessage *reply = p_send_block(bus, msg, espera, &err);
    p_msg_unref(msg);
    if (p_error_is_set(&err) || !reply) {
        const char *nome_erro = err.name ? err.name : "";
        const char *msg_erro = err.message ? err.message : "falha";
        if (strstr(nome_erro, "Cancelled")) {
            fprintf(stderr, "cancelled\n");
            return 2;
        }
        if (strstr(nome_erro, "NoAuthorized") || strstr(msg_erro, "not authorized") || strstr(msg_erro, "NoAuthorized")) {
            fprintf(stderr, "unauthorized\n");
            return 3;
        }
        fprintf(stderr, "%s\n", msg_erro);
        return 1;
    }
    if (p_msg_error_name(reply)) {
        fprintf(stderr, "%s\n", p_msg_error_name(reply));
        return 1;
    }
    uint32_t w, h, stride, format;
    double scale = 1;
    char extra[256];
    if (!ler_resposta(reply, &w, &h, &stride, &format, &scale, extra, sizeof extra)) {
        fprintf(stderr, "Metadados incompletos.\n");
        return 1;
    }
    p_msg_unref(reply);
    uint64_t bytes = (uint64_t)stride * (uint64_t)h;
    if (bytes > 800ull << 20) {
        fprintf(stderr, "Imagem grande demais.\n");
        return 1;
    }
    if (!gravar_tudo(tubos[0], raw, bytes)) return 1;
    close(tubos[0]);
    printf("{\"width\":%u,\"height\":%u,\"stride\":%u,\"format\":%u,\"scale\":%.4f,\"extra\":", w, h, stride, format, scale);
    json_escape(stdout, extra);
    printf("}\n");
    return 0;
}
