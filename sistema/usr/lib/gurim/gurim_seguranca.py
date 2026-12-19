"""Gurim Segurança — verificações e saúde dos discos (sem interface).

Porte para o Gurim OS (apt/dpkg) das verificações do FlowSetup/ArchSecurity. Mesmo
princípio do original: cada resultado traz o que significa, a evidência da ferramenta
e o que fazer — sem inventar saúde, nota de segurança ou "sistema 100% protegido".
"""
from dataclasses import dataclass
import glob
import json
import os
import re
import shutil
import subprocess
import time

AUXILIAR = "/usr/libexec/gurim-seguranca-auxiliar"
ENV = {**os.environ, "LC_ALL": "C"}

# Situações, da mais grave para a mais tranquila (a interface colore por elas)
GRAVE, REVISAR, INFO, OK, LIMITADO = "grave", "revisar", "info", "ok", "limitado"


@dataclass
class Verificacao:
    id: str
    nome: str
    descricao: str
    ferramenta: str = ""
    pacote: str = ""
    admin: bool = False
    padrao: bool = True
    tempo: int = 240


VERIFICACOES = (
    Verificacao("firewall", "Firewall", "Confere se o firewall (UFW) está ativo e bloqueando conexões de entrada.",
                "ufw", "ufw", admin=True),
    Verificacao("seguranca", "Correções de segurança pendentes",
                "Atualizações que vêm do canal de segurança da distribuição e ainda não foram instaladas.", "apt"),
    Verificacao("atualizacoes", "Atualizações disponíveis", "Tudo que pode ser atualizado, segundo o último catálogo baixado.", "apt"),
    Verificacao("externos", "Pacotes de fora dos repositórios",
                "Pacotes instalados que nenhum repositório configurado fornece (.deb baixados, PPAs removidos).", "apt"),
    Verificacao("repositorios", "Repositórios e chaves",
                "Procura repositórios sem verificação de assinatura, sem HTTPS e chaves no formato antigo (trusted.gpg).", "apt"),
    Verificacao("dependencias", "Banco de pacotes e dependências",
                "Pacotes quebrados, configuração pela metade e dependências faltando (dpkg --audit e apt-get check).", "dpkg"),
    Verificacao("integridade", "Arquivos do sistema alterados",
                "Compara os arquivos instalados com a assinatura MD5 registrada por cada pacote (dpkg --verify).",
                "dpkg", admin=True, tempo=1800),
    Verificacao("secureboot", "Secure Boot", "Mostra se o computador iniciou com o Secure Boot ligado.", "mokutil", "mokutil"),
    Verificacao("processos", "Processos suspeitos",
                "Executáveis rodando a partir de pastas temporárias, apagados do disco ou com consumo muito alto.", "ps"),
    Verificacao("portas", "Portas abertas", "Serviços aceitando conexões de outras máquinas da rede.", "ss"),
    Verificacao("logins", "Logins e autenticação (24 h)",
                "Falhas de senha, sudo negado e acessos remotos nas últimas 24 horas.", "journalctl"),
    Verificacao("logs", "Erros do sistema (24 h)", "Eventos de erro ou mais graves registrados nas últimas 24 horas.", "journalctl"),
    Verificacao("rootkits", "Indícios de rootkit", "Varredura do rkhunter. Pode gerar falsos positivos.",
                "rkhunter", "rkhunter", admin=True, padrao=False, tempo=1800),
    Verificacao("malware", "Antimalware nos programas",
                "ClamAV em /usr/bin, /usr/local/bin e ~/.local/bin, com a base oficial. Não apaga nada.",
                "clamscan", "clamav", padrao=False, tempo=1800),
)
POR_ID = {v.id: v for v in VERIFICACOES}


@dataclass
class Resultado:
    id: str
    nome: str
    situacao: str
    titulo: str          # frase curta: "Ativo, bloqueando entradas", "3 correções pendentes"
    explicacao: str
    evidencia: str
    recomendacao: str
    acao: str = ""       # id de uma ação que a interface oferece (ativar-firewall, atualizar…)

    def texto(self):
        return (f"{self.nome} — {self.titulo}\n\nO que significa\n{self.explicacao}\n\nO que fazer\n"
                f"{self.recomendacao}\n\nEvidência\n{self.evidencia or '(nenhuma saída)'}")


# ============================================================ execução
class Cancelado(Exception):
    pass


def executar(args, tempo=120, cancelar=None):
    """(código, saída, erro). Código 124 = tempo esgotado/cancelado."""
    try:
        p = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                             env=ENV, errors="replace")
    except OSError as e:
        return 127, "", str(e)
    inicio = time.monotonic()
    while True:
        try:
            out, err = p.communicate(timeout=0.25)
            return p.returncode, out, err
        except subprocess.TimeoutExpired:
            if (cancelar and cancelar()) or time.monotonic() - inicio > tempo:
                p.terminate()
                try:
                    out, err = p.communicate(timeout=3)
                except subprocess.TimeoutExpired:
                    p.kill()
                    out, err = p.communicate()
                return 124, out, err + "\nInterrompido (cancelado ou tempo limite). Resultado parcial."


def auxiliar(*args, tempo=600, cancelar=None):
    return executar(["pkexec", AUXILIAR, *args], tempo, cancelar)


def negou_senha(codigo):
    return codigo in (126, 127)


def limitado(v, motivo, evidencia=""):
    return Resultado(v.id, v.nome, LIMITADO, "Não verificado", motivo, evidencia,
                     "Resolva o motivo acima e repita a verificação.")


# ============================================================ verificações
def _firewall(v, cancelar):
    if not shutil.which("ufw"):
        return Resultado(v.id, v.nome, GRAVE, "Firewall não instalado",
                         "Sem firewall, qualquer serviço que abra uma porta fica acessível para a rede.", "",
                         "Instale e ative o firewall pelo botão abaixo.", "instalar:ufw")
    c, out, err = auxiliar("firewall-status", tempo=60, cancelar=cancelar)
    if negou_senha(c):
        return limitado(v, "A senha não foi confirmada.")
    if c:
        return limitado(v, "Não foi possível ler o estado do firewall.", out + err)
    if "Status: active" not in out:
        return Resultado(v.id, v.nome, GRAVE, "Firewall desligado",
                         "O UFW está instalado mas desligado: conexões de entrada não são filtradas.", out.strip(),
                         "Ative o firewall. O padrão do Gurim bloqueia entradas e libera saídas — "
                         "navegação, jogos e lives continuam funcionando.", "ativar-firewall")
    if re.search(r"Default:\s*deny \(incoming\)|Default:\s*reject \(incoming\)", out):
        return Resultado(v.id, v.nome, OK, "Ativo, bloqueando entradas",
                         "Conexões de entrada só passam se houver uma regra liberando.", out.strip(),
                         "Nada a fazer. Use o Gufw para liberar uma porta específica, se precisar.")
    return Resultado(v.id, v.nome, REVISAR, "Ativo, mas aceitando entradas",
                     "O firewall está ligado com política padrão que permite conexões de entrada.", out.strip(),
                     "Mude a política de entrada para negar (botão abaixo) e libere só as portas necessárias.",
                     "ativar-firewall")


def _apt_atualizaveis():
    c, out, err = executar(["apt", "list", "--upgradable"], 120)
    linhas = [l for l in out.splitlines() if "/" in l and "upgradable" in l]
    return c, linhas, err


def _seguranca(v, cancelar):
    c, linhas, err = _apt_atualizaveis()
    if c:
        return limitado(v, "Não foi possível consultar o apt.", err)
    seg = [l for l in linhas if re.search(r"/\S*-security", l)]
    idade = _idade_catalogo()
    nota = f"\n\nCatálogo de pacotes baixado há {idade}." if idade else ""
    if seg:
        return Resultado(v.id, v.nome, GRAVE, f"{len(seg)} correção(ões) de segurança pendente(s)",
                         "Estes pacotes têm falhas de segurança corrigidas pela distribuição; a versão instalada "
                         "ainda é a vulnerável." + nota,
                         "\n".join(seg), "Instale as atualizações (Gurim Store › Atualizações ou o botão abaixo).",
                         "atualizar")
    return Resultado(v.id, v.nome, OK, "Nenhuma correção pendente",
                     "Todas as correções de segurança publicadas até o último catálogo estão instaladas." + nota,
                     "", "Mantenha as atualizações em dia. Se o catálogo estiver antigo, atualize-o.")


def _idade_catalogo():
    arquivos = glob.glob("/var/lib/apt/lists/*_InRelease")
    if not arquivos:
        return ""
    horas = (time.time() - max(os.path.getmtime(a) for a in arquivos)) / 3600
    return f"{horas:.0f} hora(s)" if horas < 48 else f"{horas / 24:.0f} dia(s)"


def _atualizacoes(v, cancelar):
    c, linhas, err = _apt_atualizaveis()
    if c:
        return limitado(v, "Não foi possível consultar o apt.", err)
    fp = []
    if shutil.which("flatpak"):
        r = executar(["flatpak", "remote-ls", "--updates", "--app", "--columns=application,version"], 90, cancelar)
        fp = [l for l in r[1].splitlines() if l.strip()]
    total = len(linhas) + len(fp)
    if not total:
        return Resultado(v.id, v.nome, OK, "Tudo em dia", "Nenhuma atualização disponível no último catálogo.", "",
                         "Nada a fazer.")
    return Resultado(v.id, v.nome, INFO, f"{total} atualização(ões)",
                     "Há versões novas. Atualização disponível, sozinha, não indica falha de segurança.",
                     "\n".join(linhas + [f"Flatpak: {l}" for l in fp]), "Atualize quando puder.", "atualizar")


def _externos(v, cancelar):
    c, out, err = executar(["apt", "list", "--installed"], 120, cancelar)
    if c:
        return limitado(v, "Não foi possível consultar o apt.", err)
    locais = [l.split("/")[0] for l in out.splitlines() if "[installed,local]" in l]
    if not locais:
        return Resultado(v.id, v.nome, OK, "Todos vêm de repositórios",
                         "Cada pacote instalado é fornecido por algum repositório configurado.", "", "Nada a fazer.")
    return Resultado(v.id, v.nome, REVISAR, f"{len(locais)} pacote(s) de fora",
                     "Estes pacotes não vêm de nenhum repositório configurado: .deb baixados de sites, PPAs "
                     "removidos ou versões antigas que saíram do repositório. Não é prova de nada malicioso, "
                     "mas eles não recebem correções de segurança pelas atualizações do sistema.",
                     "\n".join(sorted(locais)),
                     "Confira se reconhece cada um. Atualize pelo site do fabricante ou remova os que não usa "
                     "(Gurim Store › Instalados).")


def _repositorios(v, cancelar):
    achados, fontes = [], []
    for caminho in ["/etc/apt/sources.list", *sorted(glob.glob("/etc/apt/sources.list.d/*"))]:
        if not caminho.endswith((".list", ".sources")) or not os.path.isfile(caminho):
            continue
        try:
            texto = open(caminho, encoding="utf-8", errors="replace").read()
        except OSError:
            continue
        ativo = "\n".join(l for l in texto.splitlines() if l.strip() and not l.lstrip().startswith("#"))
        if not ativo:
            continue
        fontes.append(caminho)
        nome = os.path.basename(caminho)
        if re.search(r"trusted\s*[=:]\s*yes", ativo, re.I):
            achados.append(f"{nome}: assinatura NÃO verificada (trusted=yes)")
        if re.search(r"allow-insecure\s*[=:]\s*yes|allow-weak\s*[=:]\s*yes", ativo, re.I):
            achados.append(f"{nome}: aceita repositório inseguro (allow-insecure/allow-weak)")
        for url in re.findall(r"http://[^\s\]]+", ativo):
            if not re.search(r"(archive|security|ports)\.ubuntu\.com|packages\.linuxmint\.com|deb\.debian\.org", url):
                achados.append(f"{nome}: sem HTTPS ({url}) — a assinatura ainda protege, mas a lista de pacotes é visível na rede")
    if os.path.exists("/etc/apt/trusted.gpg") and os.path.getsize("/etc/apt/trusted.gpg") > 0:
        achados.append("/etc/apt/trusted.gpg: chaves no formato antigo valem para TODOS os repositórios")
    graves = [a for a in achados if "NÃO verificada" in a or "inseguro" in a]
    if not achados:
        return Resultado(v.id, v.nome, OK, f"{len(fontes)} fonte(s), todas assinadas",
                         "Os repositórios exigem assinatura válida.", "\n".join(fontes), "Nada a fazer.")
    return Resultado(v.id, v.nome, GRAVE if graves else REVISAR, f"{len(achados)} ponto(s) para revisar",
                     "Repositório sem verificação de assinatura permite que alguém na rede entregue pacotes "
                     "alterados. Chaves no trusted.gpg antigo deixam um repositório assinar pacotes de outro.",
                     "\n".join(achados), "Remova trusted=yes das fontes e mova as chaves para /etc/apt/keyrings "
                                         "com signed-by. Desative repositórios que não usa.")


def _dependencias(v, cancelar):
    c1, o1, e1 = executar(["dpkg", "--audit"], 120, cancelar)
    c2, o2, e2 = executar(["apt-get", "check", "-q", "-o", "Debug::NoLocking=1"], 120, cancelar)
    problemas = (o1 + e1).strip()
    if c2:
        problemas += ("\n" if problemas else "") + (o2 + e2).strip()
    if not problemas:
        return Resultado(v.id, v.nome, OK, "Banco de pacotes consistente",
                         "Nenhum pacote pela metade e nenhuma dependência faltando.", (o2 + e2).strip(), "Nada a fazer.")
    return Resultado(v.id, v.nome, REVISAR, "Inconsistências encontradas",
                     "Há pacotes com instalação incompleta ou dependências quebradas. Isso causa falhas em "
                     "atualizações, não indica invasão.", problemas,
                     "Use “Reparar pacotes” abaixo: termina o que ficou pela metade e completa as dependências, "
                     "sem remover nada.", "reparar-pacotes")


def _integridade(v, cancelar):
    c, out, err = auxiliar("integridade", tempo=v.tempo, cancelar=cancelar)
    if negou_senha(c):
        return limitado(v, "A senha não foi confirmada.")
    if c == 124:
        return limitado(v, "A verificação foi interrompida.", out)
    linhas = [l for l in out.splitlines() if l.strip()]
    # Formato: "??5?????? c /etc/arquivo" — "c" = arquivo de configuração (editar é normal)
    binarios = [l for l in linhas if not re.match(r"^\S+\s+c\s", l) and "5" in l.split()[0]]
    configs = [l for l in linhas if re.match(r"^\S+\s+c\s", l)]
    faltando = [l for l in linhas if "missing" in l]
    if not binarios and not faltando:
        return Resultado(v.id, v.nome, OK, "Programas do sistema intactos",
                         f"Nenhum programa difere do pacote original. {len(configs)} arquivo(s) de configuração "
                         "foram editados — isso é normal (ajustes do Gurim e seus).", "\n".join(configs[:200]),
                         "Nada a fazer.")
    pacotes = _pacotes_reinstalaveis([l.split()[-1] for l in binarios + faltando])
    return Resultado(v.id, v.nome, REVISAR, f"{len(binarios)} programa(s) alterado(s), {len(faltando)} ausente(s)",
                     "Estes arquivos (não de configuração) estão diferentes do que o pacote instalou. Pode ser "
                     "uma correção aplicada de propósito (o Gurim ajusta alguns arquivos do Kirigami e do "
                     "instalador), um disco com problema ou, raramente, alteração maliciosa.",
                     "\n".join(binarios + faltando), "Veja a qual pacote o arquivo pertence (dpkg -S caminho). "
                                                    "Se não reconhecer a alteração, reinstale o pacote pelo "
                                                    "botão abaixo (os ajustes do Gurim feitos por desvio do dpkg "
                                                    "ficam de fora).",
                     ("reinstalar:" + ",".join(pacotes)) if pacotes else "")


def _pacotes_reinstalaveis(arquivos):
    """Pacotes donos dos arquivos alterados, sem os que o Gurim ajusta de propósito (dpkg-divert)."""
    desviados = set()
    c, out, _ = executar(["dpkg-divert", "--list"], 30)
    for l in out.splitlines():
        m = re.match(r"(?:local )?diversion of (\S+) to (\S+)", l)
        if m:
            desviados.update(m.groups())
    def donos(caminhos):
        if not caminhos:
            return set()
        _c, out, _ = executar(["dpkg-query", "-S", *caminhos], 60)
        achados = set()
        for l in out.splitlines():
            if l.startswith("diversion ") or ": " not in l:
                continue
            for d in l.split(": ", 1)[0].split(","):
                achados.add(d.strip())
        return achados
    # pacote com qualquer arquivo desviado pelo Gurim fica de fora (reinstalar desfaria o ajuste)
    ajustados = donos(sorted(d for d in desviados if not d.endswith((".mint-original", ".lume-original"))))
    alvos = [a for a in arquivos if a.startswith("/") and a not in desviados]
    return sorted(donos(alvos) - ajustados)[:60]


def _secureboot(v, cancelar):
    if not os.path.isdir("/sys/firmware/efi"):
        return Resultado(v.id, v.nome, INFO, "Modo BIOS (legado)",
                         "O computador iniciou sem UEFI; o Secure Boot não existe neste modo.", "",
                         "Nada obrigatório. Em PCs modernos, o modo UEFI com Secure Boot protege o boot contra "
                         "alterações.")
    c, out, err = executar(["mokutil", "--sb-state"], 20) if shutil.which("mokutil") else (127, "", "")
    texto = (out + err).strip()
    if "enabled" in texto.lower():
        return Resultado(v.id, v.nome, OK, "Ligado", "Só carregadores e kernels assinados podem iniciar.", texto,
                         "Nada a fazer. Drivers externos (NVIDIA via DKMS) precisam da chave MOK registrada.")
    if "disabled" in texto.lower():
        return Resultado(v.id, v.nome, INFO, "Desligado",
                         "O firmware aceita qualquer carregador de boot. Comum em PCs gamer e com dual boot.", texto,
                         "Opcional: ligar no firmware (UEFI). Com driver NVIDIA, registre a chave MOK antes.")
    return limitado(v, "Não foi possível ler o estado do Secure Boot.", texto)


def _processos(v, cancelar):
    c, out, err = executar(["ps", "-eo", "pid=,user=,comm=,pcpu=,pmem=,args="], 20)
    if c:
        return limitado(v, "Não foi possível listar os processos.", err)
    achados, sem_acesso = [], 0
    for linha in out.splitlines():
        partes = linha.split(None, 5)
        if len(partes) < 5:
            continue
        pid, usuario, nome, cpu, mem = partes[:5]
        motivos = []
        try:
            exe = os.readlink(f"/proc/{int(pid)}/exe")
            if exe.startswith(("/tmp/", "/var/tmp/", "/dev/shm/")) or "memfd:" in exe:
                motivos.append("executável em pasta temporária ou só na memória")
            if exe.endswith(" (deleted)"):
                motivos.append("executável apagado do disco (normal logo após uma atualização)")
        except (OSError, ValueError):
            sem_acesso += 1
            exe = "caminho não acessível (processo de outro usuário)"
        try:
            if float(cpu) > 80 or float(mem) > 60:
                motivos.append("uso muito alto de CPU/RAM (desempenho, não necessariamente ameaça)")
        except ValueError:
            pass
        if motivos:
            achados.append(f"PID {pid} · {nome} ({usuario})\nCaminho: {exe}\nMotivo: {'; '.join(motivos)}\n"
                           f"CPU {cpu}% · RAM {mem}%")
    rodape = f"\n\n{sem_acesso} processo(s) de outros usuários sem caminho legível."
    if not achados:
        return Resultado(v.id, v.nome, OK, "Nada fora do comum",
                         "Nenhum processo rodando de pasta temporária, apagado ou consumindo demais.", rodape.strip(),
                         "Nada a fazer.")
    temporarios = any("temporária" in a for a in achados)
    return Resultado(v.id, v.nome, REVISAR if temporarios else INFO, f"{len(achados)} processo(s) para olhar",
                     "Programas legítimos também podem aparecer aqui (ex.: um app atualizado e ainda aberto). "
                     "Nenhum processo foi encerrado.", "\n\n".join(achados) + rodape,
                     "Confira caminho e motivo. Executável em /tmp que você não reconhece merece atenção: "
                     "anote o caminho e encerre pelo Monitor do sistema.")


def _portas(v, cancelar):
    c, out, err = executar(["ss", "-tulnpH"], 20)
    if c:
        return limitado(v, "Não foi possível listar as portas.", err)
    expostas = []
    for l in out.splitlines():
        cols = l.split()
        if len(cols) < 5:
            continue
        local = cols[4]
        if re.match(r"^(0\.0\.0\.0|\*|\[::\]|::|\[::ffff:0\.0\.0\.0\])(%\S+)?:\d+$", local):
            proc = re.search(r'users:\(\("([^"]+)"', l)
            expostas.append(f"{cols[0].upper():4} {local:24} {proc.group(1) if proc else '(processo de outro usuário)'}")
    if not expostas:
        return Resultado(v.id, v.nome, OK, "Nenhum serviço aberto para a rede",
                         "Só há serviços escutando no próprio computador (localhost).", out.strip()[:3000],
                         "Nada a fazer.")
    return Resultado(v.id, v.nome, REVISAR if len(expostas) > 3 else INFO, f"{len(expostas)} porta(s) aberta(s) para a rede",
                     "Estes serviços aceitam conexões de outras máquinas (se o firewall permitir). Serviços "
                     "legítimos fazem isso: Steam (transmissão local), KDE Connect, compartilhamento de rede.",
                     "\n".join(expostas),
                     "Confira se reconhece cada serviço. Mantenha o firewall ativo; desative o que não usa.")


def _logins(v, cancelar):
    c, out, err = executar(["journalctl", "--since", "24 hours ago", "--no-pager", "-o", "short-iso",
                            "-g", r"authentication failure|Failed password|incorrect password|NOT in sudoers|"
                                  r"Accepted (password|publickey)|Invalid user|FAILED SU"], 60, cancelar)
    texto = "\n".join(l for l in out.splitlines() if l.strip() and not l.startswith("-- "))
    if c not in (0, 1):
        return limitado(v, "Não foi possível ler o registro do sistema.", err)
    falhas = len(re.findall(r"authentication failure|Failed password|incorrect password|Invalid user", texto))
    remotos = len(re.findall(r"Accepted (password|publickey)", texto))
    if not falhas and not remotos:
        return Resultado(v.id, v.nome, OK, "Sem falhas de login",
                         "Nenhuma senha errada, sudo negado ou acesso remoto nas últimas 24 horas.",
                         "", "Nada a fazer.")
    situacao = GRAVE if falhas >= 10 or remotos else REVISAR if falhas else INFO
    return Resultado(v.id, v.nome, situacao, f"{falhas} falha(s), {remotos} acesso(s) remoto(s)",
                     "Senha digitada errado algumas vezes é normal. Muitas falhas seguidas ou acesso remoto "
                     "(SSH) que você não fez merecem atenção.", "\n".join(texto.splitlines()[-120:]),
                     "Se não reconhecer os acessos remotos, troque a senha e desligue o SSH "
                     "(sudo systemctl disable --now ssh).")


def _logs(v, cancelar):
    c, out, err = executar(["journalctl", "--since", "24 hours ago", "-p", "err", "-n", "300", "--no-pager",
                            "-o", "short-iso"], 60, cancelar)
    # só a primeira linha de cada evento (core dumps trazem dezenas de linhas de módulos)
    linhas = [l for l in out.splitlines() if re.match(r"^\d{4}-\d\d-\d\d", l)][-300:]
    if c:
        return limitado(v, "Não foi possível ler o registro do sistema.", err)
    if not linhas:
        return Resultado(v.id, v.nome, OK, "Nenhum erro registrado", "Nenhum evento de erro nas últimas 24 horas.",
                         "", "Nada a fazer.")
    disco = [l for l in linhas if re.search(r"I/O error|blk_update_request|ata\d+.*(error|failed)|nvme.*(timeout|reset)|EXT4-fs error|BTRFS (error|warning)", l)]
    return Resultado(v.id, v.nome, GRAVE if disco else INFO,
                     (f"{len(linhas)}+ eventos" if len(linhas) >= 300 else f"{len(linhas)} evento(s)")
                     + (f", {len(disco)} de disco" if disco else ""),
                     "Erros de drivers, aplicativos e serviços aparecem aqui. A maioria é inofensiva; erros de "
                     "disco (E/S) são a exceção e pedem cópia dos dados.", "\n".join((disco or linhas)[-150:]),
                     "Com erro de disco, veja a aba Saúde dos discos e faça backup. Os demais: observe se repetem.")


def _rootkits(v, cancelar):
    if not shutil.which("rkhunter"):
        return Resultado(v.id, v.nome, LIMITADO, "Ferramenta não instalada", "O rkhunter não está instalado.", "",
                         "Instale pelo botão abaixo e repita.", "instalar:rkhunter")
    c, out, err = auxiliar("rootkits", tempo=v.tempo, cancelar=cancelar)
    if negou_senha(c):
        return limitado(v, "A senha não foi confirmada.")
    avisos = [l for l in (out + err).splitlines() if "Warning" in l]
    if c in (0,) and not avisos:
        return Resultado(v.id, v.nome, OK, "Nenhum indício", "O rkhunter não apontou avisos.", (out + err).strip()[-3000:],
                         "Nada a fazer. Nenhuma ferramenta garante ausência total de ameaças.")
    if c in (0, 1):
        return Resultado(v.id, v.nome, REVISAR, f"{len(avisos)} aviso(s)",
                         "O rkhunter costuma avisar sobre arquivos alterados por atualizações legítimas.",
                         "\n".join(avisos) or (out + err)[-3000:],
                         "Compare cada caminho com o pacote original (dpkg -S). Não aceite a nova base "
                         "(rkhunter --propupd) só para esconder o aviso.")
    return limitado(v, "A varredura não terminou.", (out + err)[-3000:])


def _malware(v, cancelar):
    if not shutil.which("clamscan"):
        return Resultado(v.id, v.nome, LIMITADO, "Ferramenta não instalada", "O ClamAV não está instalado.", "",
                         "Instale pelo botão abaixo e repita.", "instalar:clamav")
    pastas = [p for p in ("/usr/bin", "/usr/local/bin", os.path.expanduser("~/.local/bin")) if os.path.isdir(p)]
    c, out, err = executar(["clamscan", "--infected", "--recursive", "--official-db-only=yes", *pastas],
                           v.tempo, cancelar)
    if c == 1:
        return Resultado(v.id, v.nome, GRAVE, "Arquivo suspeito encontrado",
                         "O ClamAV reconheceu uma assinatura de malware. Pode ser falso positivo; nada foi apagado.",
                         out.strip(), "Não execute o arquivo até confirmar a origem. Veja de qual pacote ele vem "
                                      "(dpkg -S caminho).")
    if c == 0:
        return Resultado(v.id, v.nome, OK, "Nada encontrado", f"Pastas verificadas: {', '.join(pastas)}.",
                         out.strip()[-2000:], "Nada a fazer. A varredura cobre só os programas, não a pasta pessoal.")
    return limitado(v, "Base do ClamAV ausente ou desatualizada (use Atualizar base do ClamAV).", (out + err)[-2000:])


FUNCOES = {"firewall": _firewall, "seguranca": _seguranca, "atualizacoes": _atualizacoes, "externos": _externos,
           "repositorios": _repositorios, "dependencias": _dependencias, "integridade": _integridade,
           "secureboot": _secureboot, "processos": _processos, "portas": _portas, "logins": _logins,
           "logs": _logs, "rootkits": _rootkits, "malware": _malware}


def verificar(id_, cancelar=None):
    v = POR_ID[id_]
    try:
        return FUNCOES[id_](v, cancelar)
    except Exception as e:  # uma verificação com problema não derruba as outras
        return limitado(v, "A verificação falhou.", f"{e.__class__.__name__}: {e}")


# ============================================================ discos (SMART)
def discos():
    c, out, err = executar(["lsblk", "--json", "--bytes", "-o",
                            "NAME,PATH,TYPE,SIZE,MODEL,TRAN,ROTA,MOUNTPOINTS,FSTYPE,FSAVAIL,FSUSED,FSSIZE"], 20)
    if c:
        raise RuntimeError(err or "falha ao consultar os discos")
    return [d for d in json.loads(out).get("blockdevices", [])
            if d["type"] == "disk" and not d["name"].startswith(("zram", "loop", "ram", "sr"))]


def uso_disco(disco):
    usado = livre = 0
    montagens = []

    def andar(n):
        nonlocal usado, livre
        mps = [m for m in (n.get("mountpoints") or []) if m and m.startswith("/")]
        if mps and n.get("fsused") is not None:
            usado += int(n["fsused"] or 0)
            livre += int(n["fsavail"] or 0)
            montagens.extend(mps)
        for f in n.get("children", []) or []:
            andar(f)
    andar(disco)
    return usado, livre, montagens


def gb(v):
    if v is None:
        return "—"
    v = int(v)
    return f"{v / 1e12:.2f} TB" if v >= 1e12 else f"{v / 1e9:.1f} GB"


def resumo_smart(doc):
    """Resumo legível do JSON do smartctl (lógica do FlowSetup: nada é estimado sem dado real)."""
    smart = doc.get("smart_status", {})
    nvme = doc.get("nvme_smart_health_information_log", {})
    passou = smart.get("passed")
    critico = nvme.get("critical_warning", 0)
    attrs = {a.get("id"): a for a in doc.get("ata_smart_attributes", {}).get("table", [])}
    bruto = lambda i: attrs.get(i, {}).get("raw", {}).get("value")  # noqa: E731
    alertas = []
    if passou is False:
        alertas.append("O disco reportou FALHA no SMART. Copie seus dados agora.")
    if critico:
        alertas.append(f"Aviso crítico NVMe (código {critico}).")
    for i, nome in ((5, "setores realocados"), (197, "setores pendentes"), (198, "setores incorrigíveis")):
        if (bruto(i) or 0) > 0:
            alertas.append(f"{bruto(i)} {nome}")
    if nvme.get("media_errors"):
        alertas.append(f"{nvme['media_errors']} erro(s) de mídia NVMe")
    usado_pct = nvme.get("percentage_used")
    if usado_pct is None:
        for i in (231, 233, 202, 169, 177):  # vida restante/desgaste: varia por fabricante
            a = attrs.get(i)
            if a and "life" in a.get("name", "").lower() or a and "wear" in a.get("name", "").lower():
                usado_pct = max(0, 100 - int(a.get("value", 100)))
                break
    if usado_pct is not None and usado_pct >= 90:
        alertas.append(f"Desgaste em {usado_pct}% da vida nominal")
    temp = doc.get("temperature", {}).get("current", nvme.get("temperature"))
    if temp is not None and temp >= 65:
        alertas.append(f"Temperatura alta ({temp} °C)")
    horas = doc.get("power_on_time", {}).get("hours", nvme.get("power_on_hours"))
    escrito = None
    if "data_units_written" in nvme:
        escrito = nvme["data_units_written"] * 512_000
    else:
        for pagina in doc.get("ata_device_statistics", {}).get("pages", []):
            for e in pagina.get("table", []):
                if e.get("name", "").lower() == "logical sectors written" and doc.get("logical_block_size"):
                    escrito = e["value"] * doc["logical_block_size"]
    if passou is False or critico or any("realocados" in a or "incorrigíveis" in a or "pendentes" in a or "mídia" in a for a in alertas):
        situacao = GRAVE
    elif alertas:
        situacao = REVISAR
    elif passou is True:
        situacao = OK
    else:
        situacao = LIMITADO
    return {
        "situacao": situacao,
        "integridade": "Aprovado" if passou is True else "FALHOU" if passou is False else "Não informado",
        "modelo": doc.get("model_name", doc.get("scsi_model_name", "")),
        "serial": doc.get("serial_number", ""),
        "firmware": doc.get("firmware_version", ""),
        "temperatura": f"{temp} °C" if temp is not None else "—",
        "horas": f"{horas} h ({horas / 24:.0f} dias)" if horas is not None else "—",
        "ciclos": str(doc.get("power_cycle_count", nvme.get("power_cycles", "—"))),
        "desgaste": f"{usado_pct}% usado" if usado_pct is not None else "—",
        "escrito": gb(escrito) if escrito is not None else "—",
        "desligamentos": str(nvme.get("unsafe_shutdowns", "—")),
        "alertas": alertas,
    }


def ler_smart_todos(cancelar=None):
    """{"/dev/sda": resumo | {"erro": ...}} — uma autenticação para todos os discos."""
    c, out, err = auxiliar("smart-todos", tempo=600, cancelar=cancelar)
    if negou_senha(c):
        raise PermissionError("A senha não foi confirmada.")
    if c:
        raise RuntimeError((out + err).strip()[-500:] or "falha ao ler o SMART")
    resultado = {}
    for dev, r in json.loads(out).items():
        try:
            doc = json.loads(r.get("json") or "{}")
        except ValueError:
            doc = {}
        cod = doc.get("smartctl", {}).get("exit_status", r.get("codigo", 1))
        if not doc or cod < 0 or cod & 0b11:
            msgs = "; ".join(m.get("string", "") for m in doc.get("smartctl", {}).get("messages", []))
            resultado[dev] = {"erro": msgs or r.get("erro") or "o disco não respondeu ao SMART (USB/VM?)"}
        else:
            resultado[dev] = resumo_smart(doc)
    return resultado


def sensores():
    """Temperaturas do hwmon: [(rótulo, °C)] — CPU, GPU, NVMe, placa."""
    lista = []
    for hw in sorted(glob.glob("/sys/class/hwmon/hwmon*")):
        try:
            nome = open(os.path.join(hw, "name")).read().strip()
        except OSError:
            continue
        for entrada in sorted(glob.glob(os.path.join(hw, "temp*_input"))):
            try:
                c = int(open(entrada).read()) / 1000
            except (OSError, ValueError):
                continue
            rot_arq = entrada.replace("_input", "_label")
            try:
                rot = open(rot_arq).read().strip()
            except OSError:
                rot = ""
            if -20 < c < 130:
                amigavel = {"coretemp": "CPU", "k10temp": "CPU", "zenpower": "CPU", "amdgpu": "GPU AMD",
                            "nouveau": "GPU NVIDIA", "nvme": "NVMe", "acpitz": "Placa-mãe",
                            "iwlwifi_1": "Wi-Fi"}.get(nome, nome)
                lista.append((f"{amigavel} · {rot}" if rot else amigavel, c))
    if shutil.which("nvidia-smi"):
        c, out, _ = executar(["nvidia-smi", "--query-gpu=name,temperature.gpu", "--format=csv,noheader"], 10)
        for l in out.splitlines():
            if "," in l:
                n, t = l.rsplit(",", 1)
                try:
                    lista.append((f"GPU · {n.strip()}", float(t)))
                except ValueError:
                    pass
    return lista
