"""
A mesa pela internet — PROTÓTIPO
=================================
A mesa (servidor_mesa.py) nasce só na rede de casa. Este módulo deixa entrar quem está FORA dela, de dois jeitos:

1. TÚNEL (recomendado). O programa cloudflared, da Cloudflare, abre um endereço público https
   (https://<palavras>.trycloudflare.com) que leva até a mesa neste computador. Não mexe no roteador, funciona
   mesmo quando a operadora não dá um IP público ao roteador (CGNAT, comum em internet residencial), não mostra o
   endereço de casa e o caminho até o navegador do amigo vai criptografado. Precisa do cloudflared instalado uma
   vez (no PowerShell: winget install --id Cloudflare.cloudflared). Pela documentação da Cloudflare, esses túneis
   sem conta ("Quick Tunnels") são para testes: sem garantia de funcionamento e com até 200 pedidos ao mesmo tempo.

2. PORTA ABERTA NO ROTEADOR. O programa pede ao roteador, por UPnP, que encaminhe uma porta para este computador,
   e mostra o endereço público (http://IP:porta). Só funciona se o roteador tiver o UPnP ligado e se o IP dele for
   público (com CGNAT, quem está fora não chega ao roteador); o tráfego vai SEM criptografia (http) e o endereço de
   casa fica com quem recebe o link. O encaminhamento dura 1 hora e é renovado enquanto a mesa estiver aberta; ao
   fechar, o programa pede ao roteador que o desfaça.

Só biblioteca padrão. Nada aqui roda sem um clique do anfitrião: o UPnP fala só com o roteador da rede local, e o
túnel é o programa da Cloudflare, que o anfitrião instalou.
"""

from __future__ import annotations

import atexit
import collections
import ipaddress
import os
import re
import shutil
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET


class ErroDeInternet(OSError):
    """A mesa não abriu para a internet: a mensagem diz por quê e o que fazer (vai para a tela do anfitrião)."""


def ip_publico(ip: str) -> bool:
    """O endereço é alcançável pela internet? (Falso para os da rede de casa e para os de CGNAT, 100.64.0.0/10.)"""
    try:
        return ipaddress.ip_address(ip.strip()).is_global
    except ValueError:
        return False


# ================================================================== túnel ===

COMO_INSTALAR = "winget install --id Cloudflare.cloudflared"
ESPERA_DO_TUNEL = 45.0  # segundos até o cloudflared mostrar o endereço
# o endereço do túnel; "api.trycloudflare.com" aparece nas mensagens de erro e não é o túnel
_ENDERECO_DO_TUNEL = re.compile(r"https://(?!api\.)[a-z0-9]+(?:-[a-z0-9]+)*\.trycloudflare\.com")


def procurar_cloudflared() -> str | None:
    """Onde está o cloudflared: GM_CLOUDFLARED, o PATH, ou onde o winget e o instalador o põem no Windows."""
    candidatos = [os.environ.get("GM_CLOUDFLARED", ""), shutil.which("cloudflared") or ""]
    for pasta in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles")):
        if pasta:
            candidatos.append(os.path.join(pasta, "cloudflared", "cloudflared.exe"))
    if os.environ.get("LOCALAPPDATA"):
        candidatos.append(os.path.join(os.environ["LOCALAPPDATA"], "Microsoft", "WinGet", "Links", "cloudflared.exe"))
    return next((c for c in candidatos if c and os.path.isfile(c)), None)


class Tunel:
    """Um Quick Tunnel da Cloudflare até a mesa: `cloudflared tunnel --url http://127.0.0.1:PORTA`."""

    via_tunel = True

    def __init__(self, porta: int, comando: list[str] | None = None, espera: float = ESPERA_DO_TUNEL) -> None:
        self.porta = porta
        self.comando = comando  # (os testes trocam o cloudflared por um programa que imita a saída dele)
        self.espera = espera
        self.endereco = ""
        self._processo: subprocess.Popen | None = None
        self._linhas: collections.deque[str] = collections.deque(maxlen=40)
        self._achou = threading.Event()

    @property
    def aberto(self) -> bool:
        return bool(self.endereco) and self._processo is not None and self._processo.poll() is None

    def abrir(self) -> str:
        """Liga o túnel e devolve o endereço público. Demora alguns segundos: chame fora da thread da janela."""
        comando = self.comando
        if comando is None:
            executavel = procurar_cloudflared()
            if executavel is None:
                raise ErroDeInternet("o cloudflared não está instalado neste computador. No PowerShell: "
                                     f"{COMO_INSTALAR} (depois feche e abra o jogo de novo)")
            comando = [executavel, "tunnel", "--url", f"http://127.0.0.1:{self.porta}"]
        opcoes: dict = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
        try:
            self._processo = subprocess.Popen(comando, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                              stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
                                              **opcoes)
        except OSError as erro:
            raise ErroDeInternet(f"não consegui iniciar o cloudflared ({erro})") from None
        atexit.register(self.fechar)  # (o túnel não fica aberto se o jogo fechar sem fechar a mesa)
        threading.Thread(target=self._ler, args=(self._processo,), daemon=True).start()
        prazo = time.monotonic() + self.espera
        while not self._achou.wait(0.1):
            processo = self._processo
            if processo is None or processo.poll() is not None or time.monotonic() > prazo:
                motivo = "o cloudflared fechou antes de dar o endereço" if processo is None or processo.poll() is not None \
                    else f"o cloudflared não deu o endereço em {self.espera:.0f} s"
                ultimas = [l for l in list(self._linhas)[-3:] if l]
                self.fechar()
                raise ErroDeInternet(motivo + (f" (última mensagem dele: {ultimas[-1][:200]})" if ultimas else "")
                                     + ". Confira a conexão com a internet; se existir o arquivo config.yaml na pasta "
                                     ".cloudflared do seu usuário, renomeie-o (ele impede o túnel rápido)")
        return self.endereco

    def _ler(self, processo: subprocess.Popen) -> None:
        """Lê a saída do cloudflared até ele fechar (sem ler, a saída enche e ele trava)."""
        try:
            for linha in processo.stdout:
                linha = linha.strip()
                self._linhas.append(linha)
                if not self.endereco:
                    achado = _ENDERECO_DO_TUNEL.search(linha)
                    if achado:
                        self.endereco = achado.group(0)
                        self._achou.set()
        except (OSError, ValueError):
            pass

    def fechar(self) -> None:
        processo, self._processo = self._processo, None
        self.endereco = ""
        if processo is None:
            return
        if processo.poll() is None:
            processo.terminate()
            try:
                processo.wait(5)
            except subprocess.TimeoutExpired:
                processo.kill()
        if processo.stdout is not None:
            try:
                processo.stdout.close()
            except OSError:
                pass


# =================================================================== UPnP ===

_SSDP = ("239.255.255.250", 1900)
_ROTEADORES = ("urn:schemas-upnp-org:device:InternetGatewayDevice:1",
               "urn:schemas-upnp-org:device:InternetGatewayDevice:2")
_SERVICOS_WAN = ("urn:schemas-upnp-org:service:WANIPConnection:", "urn:schemas-upnp-org:service:WANPPPConnection:")
TAMANHO_MAX_DO_XML = 256 * 1024
DURACAO_DO_ENCAMINHAMENTO = 3600  # segundos (renovado na metade do prazo enquanto a mesa estiver aberta)
PORTAS_A_TENTAR = 10  # se a porta externa já for de outro aparelho, tenta as seguintes
# códigos de erro do UPnP (WANIPConnection) que o roteador pode devolver
_CONFLITO = "718"  # a porta externa já encaminha para outro aparelho
_SO_PERMANENTE = "725"  # o roteador só aceita encaminhamento sem prazo


def _busca_ssdp(alvo: str) -> bytes:
    return ("M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\nMAN: \"ssdp:discover\"\r\nMX: 2\r\n"
            f"ST: {alvo}\r\n\r\n").encode("ascii")


def endereco_da_resposta_ssdp(resposta: str, remetente: str) -> str | None:
    """
    O LOCATION de uma resposta SSDP, só se for http, num endereço da rede local e do próprio aparelho que respondeu
    (um aparelho da rede não manda o jogo buscar nada fora dela).
    """
    achado = re.search(r"^location:\s*(\S+)\s*$", resposta, re.IGNORECASE | re.MULTILINE)
    if not achado:
        return None
    url = achado.group(1)
    partes = urllib.parse.urlsplit(url)
    if partes.scheme != "http" or not partes.hostname:
        return None
    try:
        host = ipaddress.ip_address(partes.hostname)
    except ValueError:
        return None
    if not host.is_private or str(host) != remetente:
        return None
    return url


def procurar_roteador(ip_local: str = "", espera: float = 3.0) -> list[str]:
    """Pergunta na rede local (SSDP) quem é o roteador com UPnP. Devolve os endereços das descrições dele."""
    achados: list[str] = []
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
    try:
        s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 2)
        if ip_local and not ip_local.startswith("127."):
            try:
                s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(ip_local))
            except OSError:
                pass
        for alvo in _ROTEADORES:
            s.sendto(_busca_ssdp(alvo), _SSDP)
        prazo = time.monotonic() + espera
        while True:
            resta = prazo - time.monotonic()
            if resta <= 0:
                break
            s.settimeout(resta)
            try:
                dados, (remetente, _) = s.recvfrom(4096)
            except (socket.timeout, OSError):
                break
            url = endereco_da_resposta_ssdp(dados.decode("utf-8", "replace"), remetente)
            if url and url not in achados:
                achados.append(url)
    finally:
        s.close()
    return achados


def _xml(url: str, corpo: bytes | None = None, cabecalhos: dict | None = None, prazo: float = 6.0) -> ET.Element:
    """Busca e lê um XML do roteador (tamanho limitado e sem declarações de entidade)."""
    pedido = urllib.request.Request(url, data=corpo, headers=cabecalhos or {})
    with urllib.request.urlopen(pedido, timeout=prazo) as resposta:
        dados = resposta.read(TAMANHO_MAX_DO_XML + 1)
    return _ler_xml(dados)


def _ler_xml(dados: bytes) -> ET.Element:
    if len(dados) > TAMANHO_MAX_DO_XML or b"<!DOCTYPE" in dados or b"<!ENTITY" in dados:
        raise ErroDeInternet("o roteador respondeu fora do esperado")
    try:
        return ET.fromstring(dados)
    except ET.ParseError:
        raise ErroDeInternet("o roteador respondeu fora do esperado") from None


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def servico_do_roteador(descricao: str) -> tuple[str, str]:
    """(endereço de controle, tipo do serviço) do serviço que abre portas, lido da descrição do roteador."""
    raiz = _xml(descricao)
    for elemento in raiz.iter():
        if _local(elemento.tag) != "service":
            continue
        campos = {_local(filho.tag): (filho.text or "").strip() for filho in elemento}
        tipo, controle = campos.get("serviceType", ""), campos.get("controlURL", "")
        if tipo.startswith(_SERVICOS_WAN) and controle:
            url = urllib.parse.urljoin(descricao, controle)
            if urllib.parse.urlsplit(url).hostname != urllib.parse.urlsplit(descricao).hostname:
                continue  # (o controle tem de ser no próprio roteador)
            return url, tipo
    raise ErroDeInternet("o roteador respondeu, mas não oferece o serviço de abrir portas (UPnP)")


def pedir_ao_roteador(controle: str, tipo: str, acao: str, argumentos: list[tuple[str, str]]) -> dict[str, str]:
    """Uma ação UPnP (SOAP). Devolve os campos da resposta; se o roteador recusar, ErroDeInternet com o código."""
    from xml.sax.saxutils import escape

    corpo = ('<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
             's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/"><s:Body>'
             f'<u:{acao} xmlns:u="{escape(tipo)}">'
             + "".join(f"<{nome}>{escape(valor)}</{nome}>" for nome, valor in argumentos)
             + f"</u:{acao}></s:Body></s:Envelope>").encode("utf-8")
    cabecalhos = {"Content-Type": 'text/xml; charset="utf-8"', "SOAPAction": f'"{tipo}#{acao}"'}
    try:
        raiz = _xml(controle, corpo, cabecalhos)
    except urllib.error.HTTPError as erro:
        with erro:
            try:
                falha = _ler_xml(erro.read(TAMANHO_MAX_DO_XML + 1))
            except (ErroDeInternet, OSError):
                raise ErroDeInternet(f"o roteador recusou o pedido (HTTP {erro.code})") from None
        campos = {_local(e.tag): (e.text or "").strip() for e in falha.iter()}
        codigo, descricao = campos.get("errorCode", ""), campos.get("errorDescription", "")
        recusa = ErroDeInternet(f"o roteador recusou o pedido ({codigo} {descricao})".replace(" )", ")"))
        recusa.codigo = codigo
        raise recusa from None
    resposta = next((e for e in raiz.iter() if _local(e.tag) == f"{acao}Response"), None)
    if resposta is None:
        raise ErroDeInternet("o roteador respondeu fora do esperado")
    return {_local(filho.tag): (filho.text or "").strip() for filho in resposta}


class PortaNoRoteador:
    """Encaminhamento de uma porta do roteador para a mesa neste computador, pedido por UPnP."""

    via_tunel = False

    def __init__(self, porta: int, ip_local: str, descricao: str | None = None, espera: float = 3.0,
                 duracao: int = DURACAO_DO_ENCAMINHAMENTO) -> None:
        self.porta = porta  # a da mesa, neste computador
        self.ip_local = ip_local
        self.descricao = descricao  # (os testes apontam um roteador simulado; no jogo, ele é procurado na rede)
        self.espera = espera
        self.duracao = duracao
        self.porta_externa = 0
        self.ip_externo = ""
        self.endereco = ""
        self._controle = self._tipo = ""
        self._parar = threading.Event()

    @property
    def aberto(self) -> bool:
        return bool(self.endereco)

    def abrir(self) -> str:
        """Pede o encaminhamento e devolve o endereço público. Demora alguns segundos."""
        if not self.ip_local or self.ip_local.startswith("127."):
            raise ErroDeInternet("este computador não está numa rede local (sem endereço da rede de casa)")
        descricoes = [self.descricao] if self.descricao else procurar_roteador(self.ip_local, self.espera)
        if not descricoes:
            raise ErroDeInternet("nenhum roteador respondeu ao pedido de UPnP. Ele pode estar desligado nas "
                                 "configurações do roteador; ligue-o, ou abra a porta à mão, ou use o túnel")
        erro: Exception | None = None
        for descricao in descricoes:
            try:
                self._controle, self._tipo = servico_do_roteador(descricao)
                break
            except (ErroDeInternet, OSError) as e:
                erro = e
        else:
            raise ErroDeInternet(f"o roteador não aceitou o pedido de UPnP ({erro})")
        externo = pedir_ao_roteador(self._controle, self._tipo, "GetExternalIPAddress", []).get("NewExternalIPAddress", "")
        if not ip_publico(externo):
            raise ErroDeInternet(f"o roteador não tem um IP público (o dele na internet é {externo or 'desconhecido'}): a "
                                 "operadora usa CGNAT ou há outro roteador antes deste. Quem está fora não chega até "
                                 "aqui por porta aberta; use o túnel")
        ultimo: ErroDeInternet | None = None
        for externa in range(self.porta, self.porta + PORTAS_A_TENTAR):
            try:
                self._encaminhar(externa)
            except ErroDeInternet as recusa:
                ultimo = recusa
                if getattr(recusa, "codigo", "") == _CONFLITO:
                    continue  # a porta é de outro aparelho: tenta a seguinte
                raise
            self.porta_externa, self.ip_externo = externa, externo
            self.endereco = f"http://{externo}:{externa}"
            atexit.register(self.fechar)
            if self.duracao:
                threading.Thread(target=self._renovar, daemon=True).start()
            return self.endereco
        raise ErroDeInternet(f"as portas {self.porta} a {self.porta + PORTAS_A_TENTAR - 1} do roteador já são de outros "
                             f"aparelhos ({ultimo})")

    def _encaminhar(self, externa: int) -> None:
        def pedir(duracao: int) -> None:
            pedir_ao_roteador(self._controle, self._tipo, "AddPortMapping", [
                ("NewRemoteHost", ""), ("NewExternalPort", str(externa)), ("NewProtocol", "TCP"),
                ("NewInternalPort", str(self.porta)), ("NewInternalClient", self.ip_local), ("NewEnabled", "1"),
                ("NewPortMappingDescription", "Call Me Master (mesa)"), ("NewLeaseDuration", str(duracao))])
        try:
            pedir(self.duracao)
        except ErroDeInternet as recusa:
            if getattr(recusa, "codigo", "") != _SO_PERMANENTE or not self.duracao:
                raise
            self.duracao = 0  # o roteador só aceita sem prazo: o fechamento da mesa desfaz
            pedir(0)

    def _renovar(self) -> None:
        while not self._parar.wait(max(60.0, self.duracao / 2)):
            try:
                self._encaminhar(self.porta_externa)
            except (ErroDeInternet, OSError):
                pass  # (se falhar, o encaminhamento vence no prazo e a mesa continua na rede de casa)

    def fechar(self) -> None:
        self._parar.set()
        if not self.endereco:
            return
        self.endereco = ""
        try:
            pedir_ao_roteador(self._controle, self._tipo, "DeletePortMapping", [
                ("NewRemoteHost", ""), ("NewExternalPort", str(self.porta_externa)), ("NewProtocol", "TCP")])
        except (ErroDeInternet, OSError):
            pass  # (o roteador desfaz sozinho quando o prazo vencer)
