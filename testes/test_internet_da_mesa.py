"""
A mesa pela internet (internet_da_mesa.py e a parte de servidor_mesa.py que a usa)
===================================================================================
O túnel é conferido com um programa que imita a saída do cloudflared (o de verdade precisa da internet), e o UPnP
com um roteador simulado num servidor HTTP local (o pedido de descoberta, por multicast, só é conferido na leitura
da resposta). O que estes testes NÃO garantem: que um túnel de verdade abra (depende da Cloudflare e da conexão) e
que um roteador de verdade aceite o pedido (muitos vêm com o UPnP desligado).
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

import internet_da_mesa as net
import servidor_mesa
from internet_da_mesa import ErroDeInternet, PortaNoRoteador, Tunel, endereco_da_resposta_ssdp, ip_publico
from servidor_mesa import ERROS_DE_CODIGO, TAMANHO_DO_CODIGO, TAMANHO_DO_CODIGO_NA_INTERNET

from test_servidor_mesa import sala

ENDERECO_FALSO = "https://palavras-de-teste.trycloudflare.com"


def falso_cloudflared(pasta: str, linhas: list[str], fica: bool = True, codigo: int = 1) -> list[str]:
    """Um programa que escreve o que o cloudflared escreveria (e fica rodando, como ele, ou sai com erro)."""
    script = Path(pasta) / "cloudflared_falso.py"
    script.write_text("import sys, time\n" + "".join(f"print({l!r}, flush=True)\n" for l in linhas)
                      + ("time.sleep(120)\n" if fica else f"sys.exit({codigo})\n"), encoding="utf-8")
    return [sys.executable, str(script)]


class TestTunel(unittest.TestCase):
    def setUp(self) -> None:
        self.pasta = tempfile.mkdtemp()

    def test_abre_e_fecha(self) -> None:
        comando = falso_cloudflared(self.pasta, [
            "2026-10-10T00:00:00Z INF Requesting new quick Tunnel on trycloudflare.com...",
            # (o endereço da API aparece nas mensagens de erro: não é o do túnel)
            '2026-10-10T00:00:00Z ERR retrying "https://api.trycloudflare.com/tunnel"',
            "2026-10-10T00:00:01Z INF |  Your quick Tunnel has been created! Visit it at:  |",
            f"2026-10-10T00:00:01Z INF |  {ENDERECO_FALSO}                          |"])
        tunel = Tunel(8765, comando=comando, espera=20)
        self.assertEqual(tunel.abrir(), ENDERECO_FALSO)
        self.assertTrue(tunel.aberto)
        processo = tunel._processo
        tunel.fechar()
        self.assertFalse(tunel.aberto)
        self.assertIsNotNone(processo.poll())  # o cloudflared foi encerrado junto

    def test_quando_o_cloudflared_falha_ou_demora(self) -> None:
        comando = falso_cloudflared(self.pasta, ["ERR failed to request quick Tunnel: dial tcp: no such host"], fica=False)
        with self.assertRaises(ErroDeInternet) as falha:
            Tunel(8765, comando=comando, espera=20).abrir()
        self.assertIn("fechou antes de dar o endereço", str(falha.exception))
        self.assertIn("no such host", str(falha.exception))  # a última mensagem dele vai para a tela
        mudo = falso_cloudflared(self.pasta, [])
        tunel = Tunel(8765, comando=mudo, espera=1.0)
        with self.assertRaises(ErroDeInternet) as falha:
            tunel.abrir()
        self.assertIn("não deu o endereço em 1 s", str(falha.exception))
        self.assertIsNone(tunel._processo)

    def test_sem_o_cloudflared_instalado(self) -> None:
        with mock.patch.object(net, "procurar_cloudflared", return_value=None):
            with self.assertRaises(ErroDeInternet) as falha:
                Tunel(8765).abrir()
        self.assertIn("winget install --id Cloudflare.cloudflared", str(falha.exception))

    def test_onde_procurar(self) -> None:
        falso = Path(self.pasta) / "cloudflared.exe"
        falso.write_bytes(b"")
        with mock.patch.dict(os.environ, {"GM_CLOUDFLARED": str(falso)}):
            self.assertEqual(net.procurar_cloudflared(), str(falso))


# ======================================================== roteador simulado ===

DESCRICAO = """<?xml version="1.0"?>
<root xmlns="urn:schemas-upnp-org:device-1-0"><device>
 <deviceType>urn:schemas-upnp-org:device:InternetGatewayDevice:1</deviceType>
 <deviceList><device><deviceType>urn:schemas-upnp-org:device:WANDevice:1</deviceType>
  <deviceList><device><deviceType>urn:schemas-upnp-org:device:WANConnectionDevice:1</deviceType>
   <serviceList><service>
    <serviceType>urn:schemas-upnp-org:service:WANIPConnection:1</serviceType>
    <serviceId>urn:upnp-org:serviceId:WANIPConn1</serviceId>
    <controlURL>/ctl/IPConn</controlURL>
   </service></serviceList>
  </device></deviceList>
 </device></deviceList>
</device></root>"""


class _Roteador(BaseHTTPRequestHandler):
    def log_message(self, *args) -> None:
        pass

    def do_GET(self) -> None:
        corpo = DESCRICAO.encode("utf-8")
        self.send_response(200 if self.path == "/desc.xml" else 404)
        self.send_header("Content-Type", "text/xml")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def do_POST(self) -> None:
        r = self.server.roteador
        corpo = self.rfile.read(int(self.headers["Content-Length"])).decode("utf-8")
        acao = self.headers["SOAPAction"].strip('"').split("#")[1]
        campos = dict(__import__("re").findall(r"<(New\w+)>([^<]*)</New\w+>", corpo))
        r.pedidos.append((acao, campos))
        erro, resposta = "", ""
        if acao == "GetExternalIPAddress":
            resposta = f"<NewExternalIPAddress>{r.ip_externo}</NewExternalIPAddress>"
        elif acao == "AddPortMapping":
            if campos["NewExternalPort"] in r.ocupadas:
                erro = "718"
            elif r.so_permanente and campos["NewLeaseDuration"] != "0":
                erro = "725"
            else:
                r.encaminhadas[campos["NewExternalPort"]] = campos
        elif acao == "DeletePortMapping":
            r.encaminhadas.pop(campos["NewExternalPort"], None)
        if erro:
            xml = ('<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"><s:Body>'
                   '<s:Fault><detail><UPnPError xmlns="urn:schemas-upnp-org:control-1-0">'
                   f'<errorCode>{erro}</errorCode><errorDescription>Recusado</errorDescription></UPnPError></detail>'
                   '</s:Fault></s:Body></s:Envelope>')
            status = 500
        else:
            xml = ('<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"><s:Body>'
                   f'<u:{acao}Response xmlns:u="urn:schemas-upnp-org:service:WANIPConnection:1">{resposta}'
                   f'</u:{acao}Response></s:Body></s:Envelope>')
            status = 200
        dados = xml.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/xml")
        self.send_header("Content-Length", str(len(dados)))
        self.end_headers()
        self.wfile.write(dados)


class RoteadorSimulado:
    def __init__(self, ip_externo: str = "177.10.20.30", ocupadas: tuple = (), so_permanente: bool = False) -> None:
        self.ip_externo, self.ocupadas, self.so_permanente = ip_externo, set(ocupadas), so_permanente
        self.pedidos: list[tuple[str, dict]] = []
        self.encaminhadas: dict[str, dict] = {}
        self.http = ThreadingHTTPServer(("127.0.0.1", 0), _Roteador)
        self.http.roteador = self
        threading.Thread(target=self.http.serve_forever, daemon=True).start()
        self.descricao = f"http://127.0.0.1:{self.http.server_address[1]}/desc.xml"

    def parar(self) -> None:
        self.http.shutdown()
        self.http.server_close()


class TestPortaNoRoteador(unittest.TestCase):
    def roteador(self, **opcoes) -> RoteadorSimulado:
        r = RoteadorSimulado(**opcoes)
        self.addCleanup(r.parar)
        return r

    def test_abre_a_porta_e_desfaz_ao_fechar(self) -> None:
        r = self.roteador(ocupadas=("8765",))  # a 8765 já é de outro aparelho: vai a seguinte
        porta = PortaNoRoteador(8765, "192.168.0.7", descricao=r.descricao)
        self.assertEqual(porta.abrir(), "http://177.10.20.30:8766")
        campos = r.encaminhadas["8766"]
        self.assertEqual((campos["NewInternalClient"], campos["NewInternalPort"], campos["NewProtocol"],
                          campos["NewLeaseDuration"]), ("192.168.0.7", "8765", "TCP", "3600"))
        porta.fechar()
        self.assertEqual(r.encaminhadas, {})
        self.assertEqual(r.pedidos[-1][0], "DeletePortMapping")
        self.assertFalse(porta.aberto)

    def test_roteador_que_so_aceita_sem_prazo(self) -> None:
        r = self.roteador(so_permanente=True)
        porta = PortaNoRoteador(8765, "192.168.0.7", descricao=r.descricao)
        porta.abrir()
        self.assertEqual(r.encaminhadas["8765"]["NewLeaseDuration"], "0")
        porta.fechar()
        self.assertEqual(r.encaminhadas, {})

    def test_sem_ip_publico_nao_adianta_abrir_a_porta(self) -> None:
        r = self.roteador(ip_externo="100.64.12.34")  # CGNAT: a operadora divide o IP entre vários clientes
        with self.assertRaises(ErroDeInternet) as falha:
            PortaNoRoteador(8765, "192.168.0.7", descricao=r.descricao).abrir()
        self.assertIn("CGNAT", str(falha.exception))
        self.assertIn("túnel", str(falha.exception))
        self.assertNotIn("AddPortMapping", [p[0] for p in r.pedidos])

    def test_sem_roteador_na_rede(self) -> None:
        with mock.patch.object(net, "procurar_roteador", return_value=[]):
            with self.assertRaises(ErroDeInternet) as falha:
                PortaNoRoteador(8765, "192.168.0.7").abrir()
        self.assertIn("nenhum roteador respondeu", str(falha.exception))

    def test_resposta_da_descoberta(self) -> None:
        resposta = ("HTTP/1.1 200 OK\r\nCACHE-CONTROL: max-age=120\r\nST: urn:schemas-upnp-org:device:"
                    "InternetGatewayDevice:1\r\nLOCATION: http://192.168.0.1:1900/igd.xml\r\n\r\n")
        self.assertEqual(endereco_da_resposta_ssdp(resposta, "192.168.0.1"), "http://192.168.0.1:1900/igd.xml")
        self.assertIsNone(endereco_da_resposta_ssdp(resposta, "192.168.0.50"))  # outro aparelho falando pelo roteador
        self.assertIsNone(endereco_da_resposta_ssdp(resposta.replace("192.168.0.1:1900", "8.8.8.8"), "8.8.8.8"))
        self.assertIsNone(endereco_da_resposta_ssdp(resposta.replace("http://", "file://"), "192.168.0.1"))
        self.assertIsNone(endereco_da_resposta_ssdp("HTTP/1.1 200 OK\r\n\r\n", "192.168.0.1"))

    def test_xml_estranho_e_recusado(self) -> None:
        with self.assertRaises(ErroDeInternet):
            net._ler_xml(b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa">]><x>&a;</x>')
        with self.assertRaises(ErroDeInternet):
            net._ler_xml(b"<x>" + b"a" * (net.TAMANHO_MAX_DO_XML + 1) + b"</x>")

    def test_ip_publico(self) -> None:
        self.assertTrue(ip_publico("177.10.20.30"))
        for ip in ("100.64.12.34", "192.168.0.1", "10.0.0.1", "127.0.0.1", "", "roteador"):
            self.assertFalse(ip_publico(ip), ip)


# ====================================================== servidor da mesa ===

class AcessoFalso:
    """Um túnel que abre na hora (os testes do servidor não dependem do cloudflared)."""

    via_tunel = True
    criados: list["AcessoFalso"] = []

    def __init__(self, porta: int, *args) -> None:
        self.porta, self.fechado, self.endereco = porta, False, ""
        AcessoFalso.criados.append(self)

    @property
    def aberto(self) -> bool:
        return bool(self.endereco) and not self.fechado

    def abrir(self) -> str:
        self.endereco = "https://mesa-de-teste.trycloudflare.com"
        return self.endereco

    def fechar(self) -> None:
        self.fechado = True


class TestServidorPelaInternet(unittest.TestCase):
    def setUp(self) -> None:
        patcher = mock.patch.dict(servidor_mesa.JEITOS_DE_ABRIR, {"tunel": AcessoFalso})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.mesa, self.servidor = sala()
        self.servidor.codigo = servidor_mesa.sortear_codigo()
        self.servidor.porta = 0
        self.servidor.iniciar()
        self.addCleanup(self.servidor.parar)
        self.base = f"http://127.0.0.1:{self.servidor.porta}"

    def entrar(self, codigo: str, quem: str = ""):
        cab = {"Content-Type": "application/json"}
        if quem:
            cab["CF-Connecting-IP"] = quem
        pedido = urllib.request.Request(self.base + "/api/entrar", headers=cab,
                                        data=json.dumps({"codigo": codigo, "nome": "Vini"}).encode())
        try:
            with urllib.request.urlopen(pedido, timeout=10) as r:
                return r.status
        except urllib.error.HTTPError as e:
            with e:
                return e.code

    def test_abrir_e_fechar(self) -> None:
        self.assertEqual(len(self.servidor.codigo), TAMANHO_DO_CODIGO)
        self.assertEqual(self.servidor.endereco_publico, "")
        endereco = self.servidor.abrir_na_internet("tunel")
        self.assertEqual((endereco, self.servidor.endereco_publico), ("https://mesa-de-teste.trycloudflare.com",) * 2)
        self.assertEqual(len(self.servidor.codigo), TAMANHO_DO_CODIGO_NA_INTERNET)  # pela internet, código mais longo
        self.assertTrue(self.servidor.via_tunel)
        acesso = self.servidor.internet
        self.servidor.fechar_internet()
        self.assertTrue(acesso.fechado)
        self.assertEqual(self.servidor.endereco_publico, "")
        self.servidor.abrir_na_internet("tunel")
        acesso = self.servidor.internet
        self.servidor.parar()  # fechar a mesa fecha a internet junto
        self.assertTrue(acesso.fechado)

    def test_so_abre_com_a_mesa_na_rede(self) -> None:
        mesa, fechado = sala()
        with self.assertRaises(ErroDeInternet):
            fechado.abrir_na_internet("tunel")
        with self.assertRaises(ValueError):
            self.servidor.abrir_na_internet("pombo-correio")

    def test_codigos_errados_contam_por_quem_esta_do_outro_lado_do_tunel(self) -> None:
        # sem túnel, o cabeçalho não vale (qualquer um poderia inventá-lo)
        self.assertEqual(self.servidor.ip_do_jogador("127.0.0.1", "177.1.2.3"), "127.0.0.1")
        self.servidor.abrir_na_internet("tunel")
        self.assertEqual(self.servidor.ip_do_jogador("127.0.0.1", "177.1.2.3"), "177.1.2.3")
        self.assertEqual(self.servidor.ip_do_jogador("127.0.0.1", "não é ip"), "127.0.0.1")
        self.assertEqual(self.servidor.ip_do_jogador("192.168.0.9", "177.1.2.3"), "192.168.0.9")  # da rede de casa
        for _ in range(ERROS_DE_CODIGO):
            self.assertEqual(self.entrar("ERRADO00", quem="177.1.2.3"), 403)
        self.assertEqual(self.entrar("ERRADO00", quem="177.1.2.3"), 429)  # quem errou demais espera
        self.assertEqual(self.entrar(self.servidor.codigo, quem="177.9.9.9"), 200)  # os outros continuam entrando


if __name__ == "__main__":
    unittest.main()
