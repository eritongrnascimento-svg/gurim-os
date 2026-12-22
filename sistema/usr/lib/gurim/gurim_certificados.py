"""Gurim Certificados: lógica (sem interface) dos certificados digitais ICP-Brasil.

    A1   arquivo .pfx/.p12 com a chave e o certificado; vai para o banco NSS de cada navegador
         (Firefox: cert9.db de cada perfil; Chrome, Chromium, Brave, Edge e Vivaldi: ~/.pki/nssdb).
    A3   token USB ou cartão com leitora: o pcscd fala com a leitora e o módulo PKCS#11 do fabricante
         (ou o OpenSC) é registrado no banco NSS de cada navegador. A chave nunca sai do token.
    ICP  a cadeia oficial da ICP-Brasil (ITI), conferida pelo SHA-512 publicado pelo próprio ITI,
         instalada nos bancos NSS e, com a senha de administrador, no sistema.

Ferramentas: certutil, pk12util e modutil (pacote libnss3-tools); pkcs11-tool e opensc-tool (opensc);
pcscd e libccid. O que pede root passa pelo ajudante /usr/libexec/gurim-certificados-ajudante (pkexec).

A senha do A1 nunca vai na linha de comando (ps mostraria): vai num arquivo 0600 no XDG_RUNTIME_DIR,
apagado logo depois. GURIM_CERT_HOME troca a pasta pessoal (testes).
"""
import configparser
import datetime as dt
import glob
import hashlib
import io
import os
import re
import shutil
import subprocess
import tempfile
import urllib.request
import zipfile

AJUDANTE = "/usr/libexec/gurim-certificados-ajudante"
PACOTES = ("libnss3-tools", "opensc", "opensc-pkcs11", "pcscd", "libccid")
CADEIA_SISTEMA = "/usr/local/share/ca-certificates/icp-brasil"
# Repositório oficial do ITI: o pacote com todas as ACs e o SHA-512 dele, publicados juntos.
ITI_ZIP = "https://acraiz.icpbrasil.gov.br/credenciadas/CertificadosAC-ICP-Brasil/ACcompactado.zip"
ITI_SHA512 = "https://acraiz.icpbrasil.gov.br/credenciadas/CertificadosAC-ICP-Brasil/hashsha512.txt"
LIMITE_ZIP = 64 * 1024 * 1024

# OIDs da ICP-Brasil no "outro nome" (otherName) do certificado (DOC-ICP-04).
OID_PF = "2.16.76.1.3.1"        # pessoa física: nascimento (8) + CPF (11) + NIS (11) + RG (15) + órgão
OID_PJ_RESP = "2.16.76.1.3.4"   # pessoa jurídica: dados do responsável (mesmo formato)
OID_PJ_NOME = "2.16.76.1.3.2"   # nome do responsável
OID_CNPJ = "2.16.76.1.3.3"      # CNPJ

# Módulos PKCS#11 de tokens e cartões. Os caminhos Linux seguem a lista reconhecida pelo
# PJeOffice Pro e locais comuns das distribuições; o primeiro caminho existente vale.
MODULOS = (
    ("OpenSC (cartões e tokens compatíveis)", (
        "/usr/lib/x86_64-linux-gnu/opensc-pkcs11.so", "/usr/lib/x86_64-linux-gnu/pkcs11/opensc-pkcs11.so",
        "/usr/lib/opensc/opensc-pkcs11.so", "/usr/lib/opensc-pkcs11.so")),
    ("SafeNet eToken (Thales)", ("/usr/lib/libeToken.so", "/usr/lib/libeTPkcs11.so",
                                 "/usr/lib/x86_64-linux-gnu/libeToken.so", "/usr/lib64/libeToken.so",
                                 "/usr/lib64/libeTPkcs11.so", "/usr/lib/libeToken.so.4")),
    ("SafeSign / GD StarSign", ("/usr/lib/libaetpkss.so", "/usr/lib/x86_64-linux-gnu/libaetpkss.so",
                                "/usr/lib/libaetpkss.so.3", "/usr/lib/libaetpkss.so.3.0",
                                "/usr/lib64/libaetpkss.so", "/usr/lib64/libaetpkss.so.3.0.x")),
    ("Watchdata", ("/usr/lib/watchdata/ICP/lib/libwdpkcs_icp.so", "/usr/lib/watchdata/lib/libwdpkcs.so",
                   "/usr/lib/libwdpkcs_Watchdata.so", "/usr/local/ngsrv/libepsng_p11.so.1.2.2",
                   "/usr/local/lib64/libwdpkcs.so", "/opt/watchdata/lib64/libwdpkcs.so",
                   "/opt/watchdata/lib/libwdpkcs.so")),
    ("Gemalto / IDPrime", ("/usr/lib/libIDPrimePKCS11.so", "/usr/lib/x86_64-linux-gnu/libIDPrimePKCS11.so")),
    ("Oberthur / IDEMIA", ("/usr/lib/libOcsCryptoki.so", "/usr/lib/x86_64-linux-gnu/libOcsCryptoki.so",
                           "/usr/local/AWP/lib/libOcsCryptoki.so")),
    ("Bit4id", ("/usr/lib/libbit4opki.so", "/usr/lib/libbit4ipki.so", "/usr/lib/libbit4xpki.so")),
    ("AC Serasa / SafeSign", ("/usr/lib/libASEP11.so", "/usr/lib/stPKCS11.so", "/usr/lib/libsiecap11.so")),
    ("GPKCS11", ("/usr/lib/libgpkcs11.so", "/usr/lib/libgpkcs11.so.2")),
    ("ePass / Castle", ("/usr/lib/libepsng_p11.so", "/usr/lib/libepsng_p11.so.1",
                        "/opt/ePass2003-Castle-20141128/i386/redist/libcastle.so.1.0.0")),
    ("NeoID", ("/usr/lib/libneoidp11.so",)),
    ("SCM Microsystems", ("/usr/lib/libscmccid.so",)),
    ("BirdID", ("/opt/Assistente Desktop birdID/resources/extraResources/linux/x64/vault-pkcs11.so",)),
)
NOME_NO_NSS = "Gurim A3 - "   # prefixo dos módulos registrados por aqui (para listar e remover só os nossos)


def casa():
    return os.environ.get("GURIM_CERT_HOME") or os.path.expanduser("~")


def tem(programa):
    return shutil.which(programa) is not None


def rodar(cmd, entrada=None, tempo=60):
    """(código, saída+erro). Nunca levanta: ferramenta ausente vira código 127."""
    try:
        r = subprocess.run(cmd, input=entrada, capture_output=True, text=True, timeout=tempo,
                           stdin=None if entrada is not None else subprocess.DEVNULL)
        return r.returncode, (r.stdout + r.stderr).strip()
    except FileNotFoundError:
        return 127, f"{cmd[0]}: não encontrado"
    except subprocess.TimeoutExpired:
        return 124, f"{cmd[0]}: demorou demais"


# ─────────────────────────────────────────────────────────────── leitura do certificado
class ErroSenha(Exception):
    pass


def _der_texto(valor):
    """Conteúdo de um TLV DER simples (OCTET STRING, UTF8String, PrintableString, IA5String)."""
    if not valor or len(valor) < 2:
        return ""
    # alguns emissores põem a [0] EXPLICIT em volta: desembrulha uma vez
    if valor[0] == 0xA0:
        return _der_texto(_der_conteudo(valor))
    return _der_conteudo(valor).decode("latin-1", "replace")


def _der_conteudo(valor):
    n = valor[1]
    if n < 0x80:
        return valor[2:2 + n]
    k = n & 0x7F
    tam = int.from_bytes(valor[2:2 + k], "big")
    return valor[2 + k:2 + k + tam]


def cpf_valido(cpf):
    if not re.fullmatch(r"\d{11}", cpf or "") or cpf == cpf[0] * 11:
        return False
    for n in (9, 10):
        soma = sum(int(cpf[i]) * (n + 1 - i) for i in range(n))
        if (soma * 10) % 11 % 10 != int(cpf[n]):
            return False
    return True


def cnpj_valido(cnpj):
    if not re.fullmatch(r"\d{14}", cnpj or "") or cnpj == cnpj[0] * 14:
        return False
    for n, pesos in ((12, (5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2)), (13, (6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2))):
        resto = sum(int(cnpj[i]) * pesos[i] for i in range(n)) % 11
        if (0 if resto < 2 else 11 - resto) != int(cnpj[n]):
            return False
    return True


def formatar_cpf(c):
    return f"{c[:3]}.{c[3:6]}.{c[6:9]}-{c[9:]}" if len(c) == 11 else c


def formatar_cnpj(c):
    return f"{c[:2]}.{c[2:5]}.{c[5:8]}/{c[8:12]}-{c[12:]}" if len(c) == 14 else c


def _nome(nome, oid):
    from cryptography.x509.oid import NameOID
    alvo = getattr(NameOID, oid)
    v = nome.get_attributes_for_oid(alvo)
    return v[0].value if v else ""


def descrever(cert):
    """Dicionário com o que interessa de um certificado (cryptography.x509.Certificate)."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes
    info = {
        "titular": _nome(cert.subject, "COMMON_NAME"),
        "organizacao": _nome(cert.subject, "ORGANIZATION_NAME"),
        "emissor": _nome(cert.issuer, "COMMON_NAME"),
        "emissor_org": _nome(cert.issuer, "ORGANIZATION_NAME"),
        "inicio": cert.not_valid_before_utc, "fim": cert.not_valid_after_utc,
        "serie": format(cert.serial_number, "X"),
        "sha256": cert.fingerprint(hashes.SHA256()).hex(":").upper(),
        "cpf": "", "cnpj": "", "responsavel": "", "email": "",
    }
    # O titular ICP-Brasil vem como "NOME:CPF" ou "EMPRESA:CNPJ" no CN; o otherName é a fonte certa.
    try:
        san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    except x509.ExtensionNotFound:
        san = []
    for nome in san:
        if isinstance(nome, x509.RFC822Name):
            info["email"] = nome.value
        if not isinstance(nome, x509.OtherName):
            continue
        texto = _der_texto(nome.value)
        oid = nome.type_id.dotted_string
        if oid in (OID_PF, OID_PJ_RESP) and len(texto) >= 19:
            cpf = texto[8:19]
            if cpf_valido(cpf):
                info["cpf"] = cpf
        elif oid == OID_CNPJ:
            cnpj = re.sub(r"\D", "", texto)[:14]
            if cnpj_valido(cnpj):
                info["cnpj"] = cnpj
        elif oid == OID_PJ_NOME:
            info["responsavel"] = texto.strip()
    if not info["cpf"] and not info["cnpj"]:   # sem otherName: tenta o "NOME:NÚMERO" do CN
        m = re.search(r":(\d{11}|\d{14})$", info["titular"])
        if m:
            n = m.group(1)
            if len(n) == 11 and cpf_valido(n):
                info["cpf"] = n
            elif len(n) == 14 and cnpj_valido(n):
                info["cnpj"] = n
    info["icp"] = "ICP-Brasil" in (info["emissor_org"] + info["organizacao"])
    agora = dt.datetime.now(dt.timezone.utc)
    info["dias"] = (info["fim"] - agora).days
    info["vencido"] = agora > info["fim"]
    info["ainda_nao"] = agora < info["inicio"]
    info["tipo"] = "e-CNPJ" if info["cnpj"] else ("e-CPF" if info["cpf"] else "")
    return info


def ler_pfx(caminho, senha):
    """Abre um A1. Levanta ErroSenha se a senha não abrir; ValueError se não for PKCS#12."""
    from cryptography.hazmat.primitives.serialization import pkcs12
    with open(caminho, "rb") as f:
        dados = f.read()
    try:
        chave, cert, extras = pkcs12.load_key_and_certificates(dados, senha.encode() if senha else None)
    except ValueError as e:
        msg = str(e).lower()
        if "password" in msg or "mac" in msg or "decrypt" in msg:
            raise ErroSenha("Senha incorreta para este certificado.") from e
        raise ValueError("Este arquivo não é um certificado A1 (.pfx ou .p12) válido.") from e
    if cert is None or chave is None:
        raise ValueError("O arquivo não traz o certificado com a chave privada.")
    info = descrever(cert)
    info["cadeia"] = [_nome(c.subject, "COMMON_NAME") for c in (extras or [])]
    return info


def resumo_validade(info):
    if info["vencido"]:
        return "vencido", f"Venceu em {info['fim'].astimezone().strftime('%d/%m/%Y')}"
    if info["ainda_nao"]:
        return "aviso", f"Vale a partir de {info['inicio'].astimezone().strftime('%d/%m/%Y')}"
    fim = info["fim"].astimezone().strftime("%d/%m/%Y")
    if info["dias"] <= 30:
        return "aviso", f"Vence em {info['dias']} dia(s), {fim}"
    return "ok", f"Válido até {fim} ({info['dias']} dias)"


# ─────────────────────────────────────────────────────────────── bancos NSS dos navegadores
def _perfis_firefox(base):
    ini = os.path.join(base, "profiles.ini")
    perfis = []
    if os.path.isfile(ini):
        cp = configparser.RawConfigParser()
        try:
            cp.read(ini, encoding="utf-8")
        except (configparser.Error, UnicodeDecodeError):
            cp = None
        for sec in (cp.sections() if cp else []):
            if not sec.startswith("Profile") or "Path" not in cp[sec]:
                continue
            p = cp[sec]["Path"]
            caminho = os.path.join(base, p) if cp[sec].get("IsRelative", "1") == "1" else p
            if os.path.isdir(caminho):
                perfis.append((cp[sec].get("Name", os.path.basename(caminho)), caminho))
    if not perfis:   # sem profiles.ini legível: qualquer pasta com cert9.db
        for c in sorted(glob.glob(os.path.join(base, "*", "cert9.db"))):
            d = os.path.dirname(c)
            perfis.append((os.path.basename(d), d))
    return perfis


def bancos():
    """Os bancos NSS encontrados: [{id, nome, app, caminho, existe}]. O dos navegadores Chromium é
    listado mesmo sem existir ainda (é criado na primeira instalação)."""
    h = casa()
    achados = []
    for rotulo, base in (("Firefox", ".mozilla/firefox"), ("Firefox (Snap)", "snap/firefox/common/.mozilla/firefox"),
                         ("Firefox (Flatpak)", ".var/app/org.mozilla.firefox/.mozilla/firefox"),
                         ("LibreWolf", ".librewolf"), ("Thunderbird", ".thunderbird")):
        for nome, caminho in _perfis_firefox(os.path.join(h, base)):
            achados.append({"id": caminho, "nome": f"{rotulo} — perfil {nome}", "app": "firefox",
                            "caminho": caminho, "existe": os.path.exists(os.path.join(caminho, "cert9.db"))})
    chromium = os.path.join(h, ".pki/nssdb")
    achados.append({"id": chromium, "nome": "Chrome, Chromium, Brave, Edge e Vivaldi", "app": "chrome",
                    "caminho": chromium, "existe": os.path.exists(os.path.join(chromium, "cert9.db"))})
    for rotulo, rel in (("Chrome (Flatpak)", ".var/app/com.google.Chrome/.pki/nssdb"),
                        ("Chromium (Flatpak)", ".var/app/org.chromium.Chromium/.pki/nssdb"),
                        ("Brave (Flatpak)", ".var/app/com.brave.Browser/.pki/nssdb"),
                        ("Chromium (Snap)", "snap/chromium/current/.pki/nssdb")):
        c = os.path.join(h, rel)
        if os.path.isdir(os.path.dirname(os.path.dirname(c))):
            achados.append({"id": c, "nome": rotulo, "app": "chrome", "caminho": c,
                            "existe": os.path.exists(os.path.join(c, "cert9.db"))})
    return achados


def navegadores_abertos():
    """Nomes dos navegadores abertos (o Firefox só lê módulos novos ao reabrir)."""
    nomes = {"firefox": "Firefox", "firefox-bin": "Firefox", "chrome": "Chrome", "chromium": "Chromium",
             "brave": "Brave", "msedge": "Edge", "vivaldi-bin": "Vivaldi", "librewolf": "LibreWolf"}
    vistos = set()
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        try:
            with open(f"/proc/{pid}/comm") as f:
                comm = f.read().strip()
        except OSError:
            continue
        if comm in nomes:
            vistos.add(nomes[comm])
    return sorted(vistos)


def _db(banco):
    return "sql:" + banco["caminho"]


def garantir_banco(banco):
    """Cria o banco NSS vazio (sem senha) se ainda não existe."""
    if os.path.exists(os.path.join(banco["caminho"], "cert9.db")):
        return 0, ""
    os.makedirs(banco["caminho"], mode=0o700, exist_ok=True)
    return rodar(["certutil", "-N", "-d", _db(banco), "--empty-password"])


class _ArquivoSenha:
    """Arquivo 0600 com a senha, fora do disco quando possível (XDG_RUNTIME_DIR é tmpfs)."""

    def __init__(self, senha):
        self.senha = senha

    def __enter__(self):
        pasta = os.environ.get("XDG_RUNTIME_DIR") or None
        fd, self.caminho = tempfile.mkstemp(prefix="gurim-cert-", dir=pasta)
        with os.fdopen(fd, "w") as f:
            f.write(self.senha)
        return self.caminho

    def __exit__(self, *_):
        try:
            os.remove(self.caminho)
        except OSError:
            pass


def instalar_a1(caminho_pfx, senha, lista_bancos):
    """Importa o A1 em cada banco. [(banco, ok, mensagem)]."""
    res = []
    with _ArquivoSenha(senha) as arq, _ArquivoSenha("") as vazio:
        for b in lista_bancos:
            cod, msg = garantir_banco(b)
            if cod == 0:
                cod, msg = rodar(["pk12util", "-i", caminho_pfx, "-d", _db(b), "-w", arq, "-k", vazio])
            ok = cod == 0
            res.append((b, ok, "Instalado." if ok else _explicar(msg)))
    return res


def _explicar(msg):
    m = msg.lower()
    if "not found" in m or "não encontrado" in m:
        return "Faltam as ferramentas do NSS (pacote libnss3-tools): use “Instalar suporte”."
    if "password" in m or "senha" in m:
        return "Senha recusada."
    if "lock" in m or "busy" in m:
        return "O banco está em uso: feche o navegador e tente de novo."
    return msg.splitlines()[-1] if msg else "Falhou."


def listar_pessoais(banco):
    """Certificados com chave (os do usuário) de um banco: [apelido]."""
    if not os.path.exists(os.path.join(banco["caminho"], "cert9.db")):
        return []
    cod, saida = rodar(["certutil", "-L", "-d", _db(banco)])
    if cod != 0:
        return []
    apelidos = []
    for linha in saida.splitlines():
        m = re.match(r"^(.*\S)\s+([CTcPpuw,]*u[CTcPpuw,]*)$", linha)
        if m and "," in m.group(2):
            apelidos.append(m.group(1))
    return apelidos


def detalhes_no_banco(banco, apelido):
    cod, pem = rodar(["certutil", "-L", "-d", _db(banco), "-n", apelido, "-a"])
    if cod != 0:
        return None
    from cryptography import x509
    try:
        return descrever(x509.load_pem_x509_certificate(pem.encode()))
    except ValueError:
        return None


def remover_pessoal(banco, apelido):
    cod, msg = rodar(["certutil", "-F", "-d", _db(banco), "-n", apelido])
    if cod != 0:   # sem chave junto (só o certificado)
        cod, msg = rodar(["certutil", "-D", "-d", _db(banco), "-n", apelido])
    return cod == 0, msg


# ─────────────────────────────────────────────────────────────── A3: token e cartão
def pacotes_faltando():
    falta = []
    for p in PACOTES:
        cod, saida = rodar(["dpkg-query", "-W", "-f", "${Status}", p])
        if cod != 0 or "install ok installed" not in saida:
            falta.append(p)
    return falta


def pcscd_ativo():
    for unidade in ("pcscd.socket", "pcscd.service"):
        if rodar(["systemctl", "is-active", "--quiet", unidade])[0] == 0:
            return True
    return False


def modulos_disponiveis():
    """[(nome, biblioteca)] dos módulos PKCS#11 instalados."""
    achados = []
    for nome, caminhos in MODULOS:
        for c in caminhos:
            if os.path.exists(c):
                achados.append((nome, c))
                break
    return achados


def leitoras():
    if not tem("opensc-tool"):
        return None
    cod, saida = rodar(["opensc-tool", "--list-readers"], tempo=15)
    if cod != 0:
        return []
    lidas = []
    for linha in saida.splitlines():
        m = re.match(r"^\s*\d+\s+\S+\s+(.*\S)\s*$", linha)
        if m and not linha.strip().startswith(("#", "Nr.")) and "No smart card readers" not in linha:
            lidas.append(m.group(1))
    return lidas


def tokens(biblioteca):
    """Os tokens que o módulo enxerga: [{rotulo, fabricante, serie}] (sem pedir o PIN)."""
    if not tem("pkcs11-tool"):
        return None
    cod, saida = rodar(["pkcs11-tool", "--module", biblioteca, "--list-token-slots"], tempo=20)
    if cod != 0:
        return []
    achados, atual = [], None
    for linha in saida.splitlines():
        m = re.match(r"^\s*token label\s*:\s*(.*)$", linha)
        if m:
            atual = {"rotulo": m.group(1).strip(), "fabricante": "", "serie": ""}
            achados.append(atual)
            continue
        if atual is None:
            continue
        m = re.match(r"^\s*token manufacturer\s*:\s*(.*)$", linha)
        if m:
            atual["fabricante"] = m.group(1).strip()
        m = re.match(r"^\s*serial num\s*:\s*(.*)$", linha)
        if m:
            atual["serie"] = m.group(1).strip()
    return achados


def modulos_do_banco(banco):
    """Nomes dos módulos registrados neste banco."""
    if not os.path.exists(os.path.join(banco["caminho"], "pkcs11.txt")):
        return []
    try:
        with open(os.path.join(banco["caminho"], "pkcs11.txt"), encoding="utf-8", errors="replace") as f:
            texto = f.read()
    except OSError:
        return []
    return re.findall(r'^name="?([^"\n]*)"?\s*$', texto, re.M) or re.findall(r'name="([^"]*)"', texto)


def ativar_modulo(banco, nome, biblioteca):
    cod, msg = garantir_banco(banco)
    if cod != 0:
        return False, _explicar(msg)
    rotulo = NOME_NO_NSS + nome
    if rotulo in modulos_do_banco(banco):
        return True, "Já estava ativo."
    cod, msg = rodar(["modutil", "-dbdir", _db(banco), "-add", rotulo, "-libfile", biblioteca, "-force"])
    return cod == 0, "Ativado." if cod == 0 else _explicar(msg)


def desativar_modulo(banco, rotulo):
    cod, msg = rodar(["modutil", "-dbdir", _db(banco), "-delete", rotulo, "-force"])
    return cod == 0, msg


# ─────────────────────────────────────────────────────────────── cadeia ICP-Brasil
def _e_ac(cert):
    from cryptography import x509
    try:
        return cert.extensions.get_extension_for_class(x509.BasicConstraints).value.ca
    except x509.ExtensionNotFound:
        return False


def _ler_certs(dados):
    """Certificados de um arquivo PEM (um ou vários) ou DER."""
    from cryptography import x509
    if b"-----BEGIN CERTIFICATE-----" in dados:
        try:
            return x509.load_pem_x509_certificates(dados)
        except ValueError:
            return []
    try:
        return [x509.load_der_x509_certificate(dados)]
    except ValueError:
        return []


def certs_do_zip(dados_zip):
    """As ACs do pacote do ITI: [(nome_de_arquivo_seguro, cert)]. Nada é extraído para o disco
    pelo caminho do zip (sem "zip slip"); só certificados de AC entram."""
    from cryptography.hazmat.primitives import serialization
    saida, vistos = [], set()
    with zipfile.ZipFile(io.BytesIO(dados_zip)) as z:
        for item in z.infolist():
            if item.is_dir() or item.file_size > 1024 * 1024:
                continue
            if not item.filename.lower().endswith((".crt", ".cer", ".pem", ".der")):
                continue
            for cert in _ler_certs(z.read(item)):
                if not _e_ac(cert):
                    continue
                der = cert.public_bytes(serialization.Encoding.DER)
                h = hashlib.sha256(der).hexdigest()
                if h in vistos:
                    continue
                vistos.add(h)
                cn = _nome(cert.subject, "COMMON_NAME") or h[:16]
                seguro = re.sub(r"[^A-Za-z0-9._-]+", "_", cn).strip("_")[:80] or h[:16]
                saida.append((f"{seguro}-{h[:8]}.crt", cert))
    return saida


def conferir_sha512(dados_zip, texto_hash):
    """O hashsha512.txt do ITI traz o SHA-512 do ACcompactado.zip (hexadecimal)."""
    esperado = re.findall(r"\b[0-9a-fA-F]{128}\b", texto_hash)
    return bool(esperado) and hashlib.sha512(dados_zip).hexdigest().lower() in {e.lower() for e in esperado}


def _baixar(url, limite):
    req = urllib.request.Request(url, headers={"User-Agent": "Gurim-Certificados/1.0"})
    with urllib.request.urlopen(req, timeout=60) as r:   # nosec: só HTTPS do ITI (constantes acima)
        dados = r.read(limite + 1)
    if len(dados) > limite:
        raise ValueError("Arquivo maior que o esperado.")
    return dados


def baixar_cadeia(destino, progresso=lambda texto: None):
    """Baixa o pacote oficial do ITI, confere o SHA-512 e grava as ACs em `destino` (PEM).
    [caminhos]. Levanta ValueError se a conferência falhar."""
    from cryptography.hazmat.primitives import serialization
    progresso("Baixando o pacote de ACs do ITI…")
    dados = _baixar(ITI_ZIP, LIMITE_ZIP)
    progresso("Conferindo o SHA-512 publicado pelo ITI…")
    texto = _baixar(ITI_SHA512, 64 * 1024).decode("ascii", "replace")
    if not conferir_sha512(dados, texto):
        raise ValueError("O pacote baixado não confere com o SHA-512 do ITI. Nada foi instalado.")
    certs = certs_do_zip(dados)
    if not certs:
        raise ValueError("O pacote do ITI não trouxe certificados de AC.")
    os.makedirs(destino, mode=0o700, exist_ok=True)
    for velho in glob.glob(os.path.join(destino, "*.crt")):
        os.remove(velho)
    caminhos = []
    for nome, cert in certs:
        c = os.path.join(destino, nome)
        with open(c, "wb") as f:
            f.write(cert.public_bytes(serialization.Encoding.PEM))
        caminhos.append(c)
    return caminhos


def pasta_cadeia():
    base = os.environ.get("XDG_DATA_HOME") or os.path.join(casa(), ".local/share")
    return os.path.join(base, "gurim-certificados", "icp-brasil")


def cadeia_baixada():
    return sorted(glob.glob(os.path.join(pasta_cadeia(), "*.crt")))


def instalar_cadeia_nss(banco, caminhos):
    """Raízes (autoassinadas) confiáveis para sites, e-mail e assinatura; intermediárias só presentes
    (completam a cadeia de quem só manda o certificado final). Já instaladas são puladas."""
    from cryptography import x509
    cod, msg = garantir_banco(banco)
    if cod != 0:
        return 0, _explicar(msg)
    cod, saida = rodar(["certutil", "-L", "-d", _db(banco)])
    ja = saida if cod == 0 else ""
    feitos, erro = 0, ""
    for c in caminhos:
        with open(c, "rb") as f:
            cert = x509.load_pem_x509_certificate(f.read())
        apelido = "ICP-Brasil - " + (_nome(cert.subject, "COMMON_NAME") or os.path.basename(c))
        if apelido in ja:
            continue
        raiz = cert.subject == cert.issuer
        cod, msg = rodar(["certutil", "-A", "-d", _db(banco), "-n", apelido, "-t", "C,C,C" if raiz else ",,",
                          "-a", "-i", c])
        if cod == 0:
            feitos += 1
        else:
            erro = _explicar(msg)
    return feitos, erro


def cadeia_no_banco(banco):
    if not os.path.exists(os.path.join(banco["caminho"], "cert9.db")):
        return 0
    cod, saida = rodar(["certutil", "-L", "-d", _db(banco)])
    return saida.count("ICP-Brasil - ") if cod == 0 else 0


def cadeia_no_sistema():
    return len(glob.glob(os.path.join(CADEIA_SISTEMA, "*.crt")))


def ajudante(*args):
    """Roda o ajudante root pelo pkexec. (ok, mensagem)."""
    cod, msg = rodar(["pkexec", AJUDANTE, *args], tempo=900)
    if cod == 126:   # o pkexec devolve 126 quando a janela de senha é fechada
        return False, "Cancelado."
    if cod == 127 and "not authorized" in msg.lower():
        return False, "Sem autorização."
    return cod == 0, msg
