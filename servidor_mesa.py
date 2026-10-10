"""
Servidor da mesa (rede local) — PROTÓTIPO
==========================================
O computador do anfitrião roda o modelo e o jogo. Os outros jogadores entram pelo navegador do celular
ou de outro computador da MESMA rede (o Wi-Fi de casa), sem instalar nada: abrem o endereço que o
anfitrião vê na tela e digitam o código da mesa.

Só biblioteca padrão (http.server). O servidor não fala com a internet, não guarda nada em disco e não
lê nenhum arquivo: a única página é a de pagina_da_mesa.py.

Cuidados (é um serviço aberto na rede local enquanto a mesa estiver aberta):
- entrar exige o código da mesa (sorteado a cada abertura); errar várias vezes bloqueia o endereço por um tempo;
- cada jogador recebe uma senha de sessão sorteada, que vai num cabeçalho (não na URL);
- todo pedido tem tamanho máximo, e todo texto de jogador passa por mesa.limpar_texto (uma linha, sem
  caracteres de controle, com limite de tamanho) antes de chegar ao modelo;
- os pedidos precisam ser JSON e trazer o cabeçalho da sessão: uma página de outro site aberta no mesmo
  navegador não consegue mandar ações em nome do jogador;
- a página só escreve texto (textContent) e vai com uma política de conteúdo que só deixa rodar o
  script dela mesma;
- nada do computador do anfitrião (arquivos, chaves de API, configuração do modelo) aparece nas respostas.

Pela internet (internet_da_mesa.py), quando o anfitrião pede: por um túnel da Cloudflare (https, sem mexer no
roteador) ou por uma porta aberta no roteador via UPnP (http, sem criptografia). Ao abrir para a internet, o código
da mesa passa a ter 8 letras; atrás do túnel, o limite de códigos errados vale por quem está do outro lado (o
endereço que a Cloudflare informa), e não pelo túnel inteiro.

Uso sem a janela do jogo (para testar a página):
    python servidor_mesa.py --estilo cyberpunk           # modelo simulado, abre em http://localhost:8765
"""

from __future__ import annotations

import base64
import hashlib
import ipaddress
import json
import os
import re
import secrets
import socket
import threading
import time
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

import tema as temas
from apresentacao import (
    MENSAGENS_FIM,
    MENSAGENS_FIM_DA_MESA,
    dado_para_mostrar,
    dados_da_ficha,
    linhas_do_sistema,
    mudancas_do_turno,
)
from gm_estilistico.estado import TAMANHO_MAX_HISTORIA
from gm_estilistico.mesa import (
    TAMANHO_MAX_ACAO,
    TAMANHO_MAX_CONVERSA,
    TAMANHO_MAX_DONO,
    TAMANHO_MAX_NOME,
    ErroDaMesa,
    Mesa,
    em_terceira_pessoa,
    limpar_texto,
    primeiro_nome,
)
from gm_estilistico.personagem import CUSTO_FANTASIA, REGRAS
from gm_estilistico.sistemas import FANTASIA, NOMES_SISTEMAS
from internet_da_mesa import ErroDeInternet, PortaNoRoteador, Tunel
from pagina_da_mesa import PAGINA

NOME_DO_JOGO = "Call Me Master"
PORTA_PADRAO = 8765
TENTATIVAS_DE_PORTA = 10
TAMANHO_MAX_DO_PEDIDO = 16 * 1024  # bytes do corpo de um pedido
ESPERA_MAXIMA = 25.0  # segundos que um pedido de novidades fica aberto
PRAZO_DE_PRESENCA = 45.0  # segundos sem pedidos até o jogador contar como fora da rede
MAX_SESSOES = 16
MAX_ESPERAS = 32  # pedidos de novidades abertos ao mesmo tempo (acima disso, respondem na hora)
MAX_CONEXOES = 64  # conexões atendidas ao mesmo tempo (as que passarem disso são fechadas)
ERROS_DE_CODIGO = 8  # códigos errados por endereço...
JANELA_DE_ERROS = 60.0  # ...neste intervalo (segundos), antes de bloquear o endereço
INTERVALO_DA_CONVERSA = 0.8  # segundos entre duas mensagens do mesmo jogador
LETRAS_DO_CODIGO = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # sem 0/O e 1/I, que se confundem
TAMANHO_DO_CODIGO = 5
TAMANHO_DO_CODIGO_NA_INTERNET = 8  # 32^8 combinações: com o limite de erros por endereço, não dá para adivinhar
JEITOS_DE_ABRIR = {"tunel": Tunel, "porta": PortaNoRoteador}  # (os testes trocam por simulados)


def sortear_codigo(tamanho: int = TAMANHO_DO_CODIGO) -> str:
    return "".join(secrets.choice(LETRAS_DO_CODIGO) for _ in range(tamanho))


def descobrir_ip() -> str:
    """O endereço deste computador na rede local (sem mandar nada para fora: o 'connect' de UDP só escolhe a rota)."""
    for destino in ("10.255.255.255", "192.168.255.255"):
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect((destino, 1))
            ip = s.getsockname()[0]
            if ip and not ip.startswith("127."):
                return ip
        except OSError:
            pass
        finally:
            s.close()
    try:
        ip = socket.gethostbyname(socket.gethostname())
        return ip if ip else "127.0.0.1"
    except OSError:
        return "127.0.0.1"


def _politica_de_conteudo(pagina: str) -> str:
    """Só o script e o estilo que estão DENTRO da página podem valer (pelo resumo SHA-256 de cada um)."""
    def resumo(marca: str) -> str:
        conteudo = re.search(rf"<{marca}>(.*?)</{marca}>", pagina, re.DOTALL).group(1)
        return base64.b64encode(hashlib.sha256(conteudo.encode("utf-8")).digest()).decode("ascii")

    return ("default-src 'none'; connect-src 'self'; img-src data:; base-uri 'none'; form-action 'none'; "
            f"frame-ancestors 'none'; script-src 'sha256-{resumo('script')}'; style-src 'sha256-{resumo('style')}'")


POLITICA = _politica_de_conteudo(PAGINA)


# ============================================================ apresentação ===

def apresentar(evento: dict, para: str | None = None) -> dict:
    """
    Um evento da mesa só com texto e números (vira JSON): é o que a página recebe. `para`: o personagem de
    quem vai ler. A narração trata por "você" quem agiu; para os outros ela vai em terceira pessoa.
    """
    tipo = evento["tipo"]
    saida = {"n": evento["n"], "tipo": tipo}
    if tipo == "turno":
        turno = evento["turno"]
        narrativa = turno.narrativa_gerada
        if para != evento["quem"]:
            narrativa = em_terceira_pessoa(narrativa, primeiro_nome(evento["nome"]))
        saida.update(
            quem=evento["quem"], nome=evento["nome"], narrativa=narrativa,
            consulta=not evento["registrou"],
            testes=[dado_para_mostrar(t) for t in turno.testes if t.get("tipo") == "sanidade"],
            mudancas=[list(m) for m in mudancas_do_turno(turno.atualizacoes_aplicadas)],
            regras=linhas_do_sistema(turno), recusadas=[str(r.get("motivo", "")) for r in turno.recusadas],
            fim_do_personagem=evento["fim_do_personagem"],
            texto_do_fim=(MENSAGENS_FIM[evento["fim_do_personagem"]].format(nome=evento["nome"])
                          if evento["fim_do_personagem"] else ""))
    elif tipo == "acao":
        saida.update(quem=evento["quem"], nome=evento["nome"], texto=evento["texto"],
                     testes=[dado_para_mostrar(t) for t in evento["testes"]])
    elif tipo == "fim":
        saida.update(motivo=evento["motivo"], texto=MENSAGENS_FIM_DA_MESA.get(evento["motivo"], "Fim."))
    else:
        saida.update({k: v for k, v in evento.items() if isinstance(v, (str, int, float, bool)) or v is None})
    return saida


def tema_para_a_pagina(estilo: str) -> dict:
    t = temas.tema_de(estilo)
    return dict(fundo=t.fundo, painel=t.painel, painel_alto=t.painel_alto, borda=t.borda, texto=t.texto, fraco=t.fraco,
                destaque=t.destaque, sobre_destaque=t.sobre_destaque, acento=t.acento, frio=t.frio, ouro=t.ouro,
                erro=t.erro, vida=t.vida[1], segundo=t.segundo[1], narracao=t.narracao, titulos=t.titulos)


def regras_para_a_pagina(sistema: str) -> dict:
    """O que o formulário de criação precisa saber (as regras continuam valendo só no servidor)."""
    r = REGRAS[sistema]
    return dict(
        estilo=sistema, nome_do_estilo=NOMES_SISTEMAS[sistema], titulo=r.titulo_dos_atributos(),
        atributos=[dict(chave=a, nome=r.nomes[a], dica=r.dicas[a]) for a in r.atributos],
        minimo=r.minimo, maximo=r.maximo, pontos=r.pontos, itens=list(r.itens), n_itens=r.n_itens,
        custos={str(k): v for k, v in CUSTO_FANTASIA.items()} if sistema == FANTASIA else None,
        rotulo_da_classe=r.rotulo_da_classe, iniciais=r.iniciais(),
        classes=[dict(chave=k, nome=nome, descricao=r.descricao_da_classe(k), sugestao=r.iniciais(k))
                 for k, nome in r.classes.items()],
        limites=dict(nome=TAMANHO_MAX_NOME, conceito=60, historia=TAMANHO_MAX_HISTORIA))


def _rascunho(sistema: str, dados: dict) -> dict:
    """Os campos do formulário de criação, limpos e com os tipos certos (o que vier errado vira vazio)."""
    r = REGRAS[sistema]
    bruto = dados.get("atributos") if isinstance(dados.get("atributos"), dict) else {}
    atributos = {}
    for a in r.atributos:
        try:
            atributos[a] = int(bruto.get(a, 0))
        except (TypeError, ValueError):
            atributos[a] = 0
    itens = dados.get("itens") if isinstance(dados.get("itens"), list) else []
    return dict(nome=limpar_texto(dados.get("nome"), TAMANHO_MAX_NOME), conceito=limpar_texto(dados.get("conceito"), 60),
                historia=limpar_texto(dados.get("historia"), TAMANHO_MAX_HISTORIA),
                classe=limpar_texto(dados.get("classe"), 30), atributos=atributos,
                itens=[str(i) for i in itens[:20] if isinstance(i, str)])


# ================================================================ servidor ===

class _Recusa(Exception):
    def __init__(self, status: int, mensagem: str) -> None:
        super().__init__(mensagem)
        self.status, self.mensagem = status, mensagem


@dataclass
class Sessao:
    token: str
    nome: str
    pid: str | None = None  # o personagem que esta pessoa joga
    visto: float = field(default_factory=time.monotonic)
    ultima_conversa: float = 0.0
    presente: bool = True


class ServidorDaMesa:
    def __init__(self, mesa: Mesa, porta: int = PORTA_PADRAO, interface: str = "0.0.0.0",
                 codigo: str | None = None) -> None:
        self.mesa = mesa
        self.porta = porta
        self.interface = interface
        self.codigo = codigo or sortear_codigo()
        self.sessoes: dict[str, Sessao] = {}
        self._erros_de_codigo: dict[str, list[float]] = {}
        self._esperas = 0
        self._trava = threading.RLock()
        self._http: ThreadingHTTPServer | None = None
        self._parar = threading.Event()
        self.internet = None  # o túnel ou a porta no roteador, quando a mesa está aberta para a internet

    # --------------------------------------------------------- ligar/desligar ---

    @property
    def ligado(self) -> bool:
        return self._http is not None

    @property
    def endereco(self) -> str:
        """O endereço que os outros jogadores abrem (com o código, para quem lê o QR)."""
        ip = "localhost" if self.interface.startswith("127.") else descobrir_ip()
        return f"http://{ip}:{self.porta}"

    @property
    def endereco_com_codigo(self) -> str:
        return f"{self.endereco}/?c={self.codigo}"

    # --------------------------------------------------------------- internet ---

    @property
    def endereco_publico(self) -> str:
        """O endereço para quem está fora da rede de casa ('' se a mesa não está aberta para a internet)."""
        internet = self.internet
        return internet.endereco if internet is not None and internet.aberto else ""

    @property
    def via_tunel(self) -> bool:
        return self.internet is not None and self.internet.via_tunel

    def abrir_na_internet(self, jeito: str) -> str:
        """
        Abre a mesa para quem está fora da rede de casa ("tunel" ou "porta"; ver internet_da_mesa.py) e devolve o
        endereço público. Demora alguns segundos: chame fora da thread da janela. O código passa a ter 8 letras.
        """
        if self._http is None:
            raise ErroDeInternet("abra a mesa na rede primeiro")
        self.fechar_internet()
        if jeito == "tunel":
            acesso = JEITOS_DE_ABRIR["tunel"](self.porta)
        elif jeito == "porta":
            acesso = JEITOS_DE_ABRIR["porta"](self.porta, descobrir_ip())
        else:
            raise ValueError(f"jeito desconhecido: {jeito!r}")
        endereco = acesso.abrir()
        with self._trava:
            if self._http is None:  # (a mesa fechou enquanto o túnel abria)
                acesso.fechar()
                raise ErroDeInternet("a mesa fechou enquanto abria para a internet")
            self.internet = acesso
            if len(self.codigo) < TAMANHO_DO_CODIGO_NA_INTERNET:
                self.codigo = sortear_codigo(TAMANHO_DO_CODIGO_NA_INTERNET)
        return endereco

    def fechar_internet(self) -> None:
        """Fecha o túnel ou desfaz a porta no roteador. Quem já entrou pela internet perde a ligação."""
        with self._trava:
            acesso, self.internet = self.internet, None
        if acesso is not None:
            acesso.fechar()

    def ip_do_jogador(self, conexao: str, cabecalho: str = "") -> str:
        """
        De quem é o pedido, para o limite de códigos errados. Pelo túnel, toda conexão vem deste computador: vale o
        endereço que a Cloudflare põe no cabeçalho CF-Connecting-IP (só nesse caso; da rede, o cabeçalho não vale).
        """
        if self.via_tunel and conexao in ("127.0.0.1", "::1") and cabecalho:
            try:
                return str(ipaddress.ip_address(cabecalho.strip()[:64]))
            except ValueError:
                pass
        return conexao

    def iniciar(self) -> str:
        if self._http is not None:
            return self.endereco
        erro: OSError | None = None
        for porta in range(self.porta, self.porta + TENTATIVAS_DE_PORTA):
            try:
                self._http = _Http((self.interface, porta), _Manipulador)
            except OSError as e:
                erro = e
                continue
            self.porta = self._http.server_address[1]  # (porta 0 = qualquer uma livre: vale a que o sistema deu)
            break
        if self._http is None:
            raise OSError(f"não consegui abrir a mesa na rede (portas {self.porta} a "
                          f"{self.porta + TENTATIVAS_DE_PORTA - 1} ocupadas ou bloqueadas): {erro}")
        self._http.dono = self
        self._parar.clear()
        threading.Thread(target=self._http.serve_forever, kwargs={"poll_interval": 0.2}, daemon=True).start()
        threading.Thread(target=self._vigiar_presencas, daemon=True).start()
        return self.endereco

    def parar(self) -> None:
        self.fechar_internet()
        http, self._http = self._http, None
        self._parar.set()
        if http is not None:
            http.shutdown()
            http.server_close()
            self.mesa.acordar_quem_espera()  # (os pedidos de novidades abertos respondem e fecham já)
        with self._trava:
            for sessao in self.sessoes.values():
                self._marcar_presenca(sessao, False, avisar=False)
            self.sessoes.clear()

    # --------------------------------------------------------------- sessões ---

    def _vigiar_presencas(self) -> None:
        while not self._parar.wait(5.0):
            self.conferir_presencas()

    def conferir_presencas(self, agora: float | None = None) -> None:
        agora = time.monotonic() if agora is None else agora
        with self._trava:
            for sessao in list(self.sessoes.values()):
                self._marcar_presenca(sessao, agora - sessao.visto < PRAZO_DE_PRESENCA)

    def _marcar_presenca(self, sessao: Sessao, presente: bool, avisar: bool = True) -> None:
        if sessao.presente == presente:
            return
        sessao.presente = presente
        if sessao.pid is None:
            return
        try:
            j = self.mesa.entregar(sessao.pid, dono=sessao.nome, remoto=True, conectado=presente)
        except ErroDaMesa:
            sessao.pid = None  # o personagem foi tirado da mesa
            return
        if avisar:
            self.mesa.avisar(f"{sessao.nome} voltou à mesa." if presente else
                             f"{sessao.nome} saiu da rede ({j.ficha.nome} fica com o anfitrião até alguém assumir).")

    def devolver_ao_anfitriao(self, pid: str) -> None:
        """O anfitrião passa a jogar este personagem no computador dele (quem jogava pela rede fica sem personagem)."""
        with self._trava:
            for sessao in self.sessoes.values():
                if sessao.pid == pid:
                    sessao.pid = None
            self.mesa.entregar(pid, dono="", remoto=False, conectado=True)

    def liberar_para_a_rede(self, pid: str) -> None:
        """O personagem fica à espera de alguém da rede que o assuma (até lá, o anfitrião joga por ele)."""
        with self._trava:
            for sessao in self.sessoes.values():
                if sessao.pid == pid:
                    sessao.pid = None
            self.mesa.entregar(pid, dono="", remoto=True, conectado=False)

    def presentes(self) -> list[dict]:
        """Quem está ligado agora (para a tela do anfitrião)."""
        with self._trava:
            return [dict(nome=s.nome, pid=s.pid, presente=s.presente) for s in self.sessoes.values()]

    def _sessao(self, token: str) -> Sessao:
        with self._trava:
            sessao = self.sessoes.get(token or "")
            if sessao is None:
                raise _Recusa(401, "sua sessão acabou: entre de novo com o código da mesa")
            sessao.visto = time.monotonic()
            self._marcar_presenca(sessao, True)
            if sessao.pid is not None and not any(j.id == sessao.pid for j in self.mesa.jogadores):
                sessao.pid = None  # o anfitrião tirou o personagem da mesa
            return sessao

    def _entrar(self, dados: dict, ip: str) -> dict:
        agora = time.monotonic()
        with self._trava:
            for outro in [i for i, ts in self._erros_de_codigo.items() if not ts or agora - ts[-1] >= JANELA_DE_ERROS]:
                del self._erros_de_codigo[outro]  # (o registro de erros antigos não se acumula)
            erros = [t for t in self._erros_de_codigo.get(ip, []) if agora - t < JANELA_DE_ERROS]
            self._erros_de_codigo[ip] = erros
            if len(erros) >= ERROS_DE_CODIGO:
                raise _Recusa(429, "muitas tentativas com o código errado: espere um minuto")
            codigo = limpar_texto(dados.get("codigo"), 16).upper().replace(" ", "")
            if not secrets.compare_digest(codigo.encode("utf-8"), self.codigo.encode("utf-8")):
                erros.append(agora)
                raise _Recusa(403, "o código da mesa não confere")
            nome = limpar_texto(dados.get("nome"), TAMANHO_MAX_DONO)
            if len(nome) < 2:
                raise _Recusa(400, "diga o seu nome (pelo menos 2 letras)")
            if len(self.sessoes) >= MAX_SESSOES:
                ociosas = sorted((s for s in self.sessoes.values() if s.pid is None), key=lambda s: s.visto)
                if not ociosas:
                    raise _Recusa(429, "a mesa está cheia")
                del self.sessoes[ociosas[0].token]
            usados = {s.nome.casefold() for s in self.sessoes.values()}
            base, n = nome, 2
            while nome.casefold() in usados:
                nome = f"{base[:TAMANHO_MAX_DONO - 4]} ({n})"
                n += 1
            sessao = Sessao(token=secrets.token_urlsafe(24), nome=nome)
            self.sessoes[sessao.token] = sessao
        self.mesa.avisar(f"{nome} entrou na mesa.")
        return {"token": sessao.token, "nome": nome}

    # --------------------------------------------------------------- pedidos ---

    def atender(self, metodo: str, rota: str, dados: dict, token: str = "", ip: str = "") -> tuple[int, dict]:
        """Um pedido da página: (status HTTP, resposta). Testável sem rede."""
        try:
            return 200, self._rotear(metodo, rota, dados, token, ip)
        except _Recusa as recusa:
            return recusa.status, {"erro": recusa.mensagem}
        except ErroDaMesa as erro:
            return 409, {"erro": str(erro)}

    def _rotear(self, metodo: str, rota: str, dados: dict, token: str, ip: str) -> dict:
        mesa = self.mesa
        if (metodo, rota) == ("GET", "/api/sala"):
            return dict(jogo=NOME_DO_JOGO, estilo=mesa.sistema, nome_do_estilo=NOMES_SISTEMAS.get(mesa.sistema, ""),
                        tema=tema_para_a_pagina(mesa.sistema),
                        limites=dict(acao=TAMANHO_MAX_ACAO, conversa=TAMANHO_MAX_CONVERSA, nome=TAMANHO_MAX_DONO))
        if (metodo, rota) == ("POST", "/api/entrar"):
            return self._entrar(dados, ip)
        sessao = self._sessao(token)
        if (metodo, rota) == ("GET", "/api/estado"):
            return self._estado(sessao, dados)
        if (metodo, rota) == ("GET", "/api/regras"):
            return regras_para_a_pagina(mesa.sistema)
        if metodo != "POST":
            raise _Recusa(404, "não existe")
        if rota == "/api/conferir":
            return self._conferir(dados)
        if rota == "/api/aleatorio":
            return REGRAS[mesa.sistema].aleatorio()
        if rota == "/api/personagem":
            return self._criar_personagem(sessao, dados)
        if rota == "/api/assumir":
            return self._assumir(sessao, dados)
        if rota == "/api/sair":
            with self._trava:
                self._marcar_presenca(sessao, False)
                self.sessoes.pop(sessao.token, None)
            return {"ok": True}
        if rota == "/api/conversa":
            agora = time.monotonic()
            if agora - sessao.ultima_conversa < INTERVALO_DA_CONVERSA:
                raise _Recusa(429, "devagar: uma mensagem de cada vez")
            texto = self._texto(dados)
            sessao.ultima_conversa = agora
            mesa.conversar(sessao.nome, texto)
            return {"ok": True}
        if sessao.pid is None:
            raise _Recusa(409, "você ainda não tem um personagem nesta mesa")
        if rota == "/api/acao":
            mesa.enviar(sessao.pid, self._texto(dados))
            return {"ok": True}
        if rota == "/api/passar":
            mesa.passar(sessao.pid)
            return {"ok": True}
        raise _Recusa(404, "não existe")

    @staticmethod
    def _texto(dados: dict) -> str:
        texto = dados.get("texto")
        if not isinstance(texto, str):
            raise _Recusa(400, "pedido inválido")
        return texto

    def _estado(self, sessao: Sessao, dados: dict) -> dict:
        mesa = self.mesa
        try:
            desde = max(0, int(dados.get("desde", 0)))
            espera = min(ESPERA_MAXIMA, max(0.0, float(dados.get("espera", 0))))
        except (TypeError, ValueError):
            raise _Recusa(400, "pedido inválido") from None
        reiniciar = desde > mesa.ultimo_evento  # a página é de outra mesa (o anfitrião abriu uma nova)
        if reiniciar:
            desde, espera = 0, 0.0
        with self._trava:
            if self._esperas >= MAX_ESPERAS:
                espera = 0.0
            self._esperas += 1
        try:
            eventos = mesa.eventos_desde(desde, espera)
        finally:
            with self._trava:
                self._esperas -= 1
                sessao.visto = time.monotonic()
        quadro = mesa.quadro()
        pid = sessao.pid if any(j["id"] == sessao.pid for j in quadro["jogadores"]) else None
        eu = dict(nome=sessao.nome, pid=pid, ficha=None, minha_vez=bool(pid) and quadro["vez"] == pid and not quadro["ocupada"])
        if pid:
            eu["ficha"] = dados_da_ficha(mesa.estado_de(pid), grupo=mesa.grupo_de(pid), titulo_do_grupo="MESA")
        livres = [dict(id=j["id"], nome=j["nome"], classe=j["classe"] or j["conceito"])
                  for j in quadro["jogadores"] if j["remoto"] and not j["conectado"] and not j["fim"]]
        return dict(n=eventos[-1]["n"] if eventos else max(desde, 0), reiniciar=reiniciar,
                    eventos=[apresentar(e, pid) for e in eventos], quadro=quadro, eu=eu, livres=livres)

    def _conferir(self, dados: dict) -> dict:
        r = REGRAS[self.mesa.sistema]
        d = _rascunho(self.mesa.sistema, dados)
        return dict(problemas=r.problemas(d["nome"], d["atributos"], d["itens"], d["classe"]),
                    restantes=r.pontos - r.custo(d["atributos"]), derivados=r.derivados(d["atributos"], d["classe"]),
                    exibidos={a: r.valor_exibido(v) for a, v in d["atributos"].items()})

    def _criar_personagem(self, sessao: Sessao, dados: dict) -> dict:
        if sessao.pid is not None:
            raise _Recusa(409, "você já tem um personagem nesta mesa")
        r = REGRAS[self.mesa.sistema]
        d = _rascunho(self.mesa.sistema, dados)
        try:
            ficha = r.criar(d["nome"], d["conceito"], d["atributos"], d["itens"], d["historia"], d["classe"])
        except ValueError as erro:
            raise _Recusa(400, f"falta: {erro}") from None
        with self._trava:
            if sessao.pid is not None:
                raise _Recusa(409, "você já tem um personagem nesta mesa")
            j = self.mesa.adicionar(ficha, d["itens"], dono=sessao.nome, remoto=True)
            sessao.pid = j.id
        return {"ok": True, "id": j.id}

    def _assumir(self, sessao: Sessao, dados: dict) -> dict:
        if sessao.pid is not None:
            raise _Recusa(409, "você já tem um personagem nesta mesa")
        with self._trava:
            j = self.mesa.jogador(limpar_texto(dados.get("id"), 12))
            if not j.remoto or j.conectado or j.fim:
                raise _Recusa(409, "esse personagem já tem quem o jogue")
            if any(s.pid == j.id and s.presente for s in self.sessoes.values()):
                raise _Recusa(409, "esse personagem já tem quem o jogue")
            for outra in self.sessoes.values():
                if outra.pid == j.id:
                    outra.pid = None
            self.mesa.entregar(j.id, dono=sessao.nome, remoto=True, conectado=True)
            sessao.pid = j.id
        self.mesa.avisar(f"{sessao.nome} assume {j.ficha.nome}.")
        return {"ok": True, "id": j.id}


# ==================================================================== HTTP ===

class _Http(ThreadingHTTPServer):
    daemon_threads = True
    # no Windows, "reusar o endereço" deixaria outro programa abrir a mesma porta ao mesmo tempo
    allow_reuse_address = os.name != "nt"
    dono: ServidorDaMesa

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self._ativas, self._conta = 0, threading.Lock()

    def process_request(self, request, client_address) -> None:
        with self._conta:
            if self._ativas >= MAX_CONEXOES:
                self.shutdown_request(request)
                return
            self._ativas += 1
        super().process_request(request, client_address)

    def process_request_thread(self, request, client_address) -> None:
        try:
            super().process_request_thread(request, client_address)
        finally:
            with self._conta:
                self._ativas -= 1


class _Manipulador(BaseHTTPRequestHandler):
    server_version = "CallMeMaster"
    sys_version = ""
    timeout = 20  # segundos para o cliente mandar o pedido (não vale para a espera por novidades)

    def log_message(self, *args) -> None:  # nada no console (e nenhuma senha de sessão em registro)
        pass

    def _responder(self, status: int, corpo: bytes, tipo: str, extras: dict | None = None) -> None:
        try:
            self.send_response(status)
            self.send_header("Content-Type", tipo)
            self.send_header("Content-Length", str(len(corpo)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            for nome, valor in (extras or {}).items():
                self.send_header(nome, valor)
            self.end_headers()
            self.wfile.write(corpo)
        except OSError:
            pass  # o navegador fechou a conexão antes da resposta

    def _json(self, status: int, dados: dict) -> None:
        self._responder(status, json.dumps(dados, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def _atender(self, metodo: str) -> None:
        servidor: ServidorDaMesa = self.server.dono
        partes = urlsplit(self.path)
        rota = partes.path
        if metodo == "GET" and rota in ("/", "/index.html"):
            self._responder(200, PAGINA.encode("utf-8"), "text/html; charset=utf-8",
                            {"Content-Security-Policy": POLITICA, "X-Frame-Options": "DENY"})
            return
        if not rota.startswith("/api/"):
            self._json(404, {"erro": "não existe"})
            return
        if metodo == "POST":
            if "application/json" not in (self.headers.get("Content-Type") or "").lower():
                self._json(415, {"erro": "o pedido precisa ser JSON"})
                return
            try:
                tamanho = int(self.headers.get("Content-Length") or "")
            except ValueError:
                self._json(411, {"erro": "pedido sem tamanho"})
                return
            if not 0 <= tamanho <= TAMANHO_MAX_DO_PEDIDO:
                self._json(413, {"erro": "pedido grande demais"})
                return
            try:
                dados = json.loads(self.rfile.read(tamanho).decode("utf-8")) if tamanho else {}
            except (OSError, ValueError):
                self._json(400, {"erro": "pedido inválido"})
                return
            if not isinstance(dados, dict):
                self._json(400, {"erro": "pedido inválido"})
                return
        else:
            try:
                dados = {k: v[0] for k, v in parse_qs(partes.query, max_num_fields=8).items()}
            except ValueError:
                self._json(400, {"erro": "pedido inválido"})
                return
        try:
            ip = servidor.ip_do_jogador(self.client_address[0], self.headers.get("CF-Connecting-IP") or "")
            status, resposta = servidor.atender(metodo, rota, dados, self.headers.get("X-Mesa") or "", ip)
        except Exception:
            status, resposta = 500, {"erro": "erro interno do jogo"}  # (sem detalhes do computador do anfitrião)
        self._json(status, resposta)

    def do_GET(self) -> None:
        self._atender("GET")

    def do_POST(self) -> None:
        self._atender("POST")


# ============================================== execução direta (para testar) ===

def main() -> None:
    import argparse
    import random

    from gm_estilistico.cenarios import CENARIOS_PADRAO
    from gm_estilistico.geracao import BackendMock

    parser = argparse.ArgumentParser(description="Abre uma mesa de teste com o modelo simulado (sem a janela do jogo)")
    parser.add_argument("--estilo", choices=sorted(NOMES_SISTEMAS), default="terror")
    parser.add_argument("--porta", type=int, default=PORTA_PADRAO)
    parser.add_argument("--rede", action="store_true", help="aceita outros aparelhos da rede (padrão: só este computador)")
    parser.add_argument("--internet", choices=sorted(JEITOS_DE_ABRIR), default=None,
                        help="abre também para quem está fora da rede: tunel (cloudflared) ou porta (UPnP no roteador; "
                             "use com --rede)")
    args = parser.parse_args()
    mesa = Mesa(BackendMock(), args.estilo)
    d = REGRAS[args.estilo].aleatorio(random.Random(1))
    mesa.adicionar(REGRAS[args.estilo].criar(**d), d["itens"])
    servidor = ServidorDaMesa(mesa, args.porta, "0.0.0.0" if args.rede else "127.0.0.1")
    print(f"Mesa de teste (modelo simulado) em {servidor.iniciar()}  —  código: {servidor.codigo}")
    if args.internet:
        try:
            print(f"Pela internet: {servidor.abrir_na_internet(args.internet)}  —  código: {servidor.codigo}")
        except ErroDeInternet as erro:
            print(f"[a mesa não abriu para a internet] {erro}")
    print("A história começa quando você apertar Enter aqui (Ctrl+C encerra).")
    try:
        input()
        mesa.abrir(CENARIOS_PADRAO[args.estilo])
        print("História aberta. O personagem do anfitrião passa a vez sozinho; jogue pelo navegador.")
        while True:
            time.sleep(1.0)
            vez = mesa.da_vez
            if vez is not None and not vez.remoto and not mesa.ocupada and not mesa.fim and len(mesa.vivos) > 1:
                mesa.passar()
    except (KeyboardInterrupt, EOFError):
        pass
    finally:
        servidor.parar()


if __name__ == "__main__":
    from gm_estilistico.terminal import saida_em_utf8

    saida_em_utf8()  # (no Windows, a saída capturada por outro programa quebraria em "→")
    main()
