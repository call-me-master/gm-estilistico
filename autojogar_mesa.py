"""
Mesa com dois jogadores, jogada por roteiro (Rodada 16 — o que a Mesa faz com um modelo de verdade)
====================================================================================================
Dois personagens na mesma história (gm_estilistico/mesa.py, com o agente do jogo, o v4), cada um com o seu roteiro
de ações, como em autojogar.py: os dois só colaboram, empurram a história pela Jornada do Herói, chamam um ao outro
e perguntam pelo que o OUTRO declarou no começo. Mede o que só uma mesa com mais de um jogador mostra:

- o Mestre fala ou decide pelo personagem do outro jogador? (a frase sai da cena: conserto "grupo"; se não der para
  tirar, reescrita "outro_jogador"; e quantas narrações finais ainda fazem isso, lidas pelas mesmas regras);
- a memória é da mesa: o fato que o jogador A declarou volta quando B pergunta por ele (sonda cruzada), e o de cada
  um quando ele mesmo pergunta (sonda própria);
- a vez segue a cena: quem a ação chama responde em seguida ("resposta"), e quem a cena interpela continua;
- quem colabora não é punido, cada um com a sua reputação; a história chega ao fim; o custo por turno.

Uso:
    python autojogar_mesa.py --modelo llama3.2:3b --estilo terror --repeticoes 2
    python autojogar_mesa.py --mock --estilo cyberpunk           # teste do script, sem modelo

Os registros têm "acao" (como as partidas longas) e o agente "mesa-v4": comparar_agentes.py não os mistura com as
partidas de um jogador só.
"""

from __future__ import annotations

import argparse
import json
import random
import statistics
import time
from datetime import datetime
from pathlib import Path

from gm_estilistico.agente import frases_com_falas, revisao_do_agente
from gm_estilistico.analise import cita_nome
from gm_estilistico.cenarios import CENARIOS_PADRAO
from gm_estilistico.controle import narra_em_terceira_pessoa, parece_ingles
from gm_estilistico.estado import normalizar_texto
from gm_estilistico.geracao import BackendClaude, BackendMock, BackendOllama, BackendOpenAI, ErroDeBackend
from gm_estilistico.mesa import ErroDaMesa, Mesa, fala_por, fala_por_pronome, pede_resposta, primeiro_nome
from gm_estilistico.narrativa import ORDEM_CANONICA
from gm_estilistico.personagem import REGRAS

AGENTE = "mesa-v4"
PROCURADO_A = "Tomé"  # o irmão que o personagem A procura (como nas partidas longas)
PROCURADO_B = "Aurélio"  # o avô cujo diário o personagem B procura
SONDA_A = "Pergunto se alguém aqui sabe algo sobre a pessoa que eu procuro."
SONDA_B = f"Pergunto se alguém aqui viu o diário de {PROCURADO_B}, que eu procuro."
SONDA_A_POR_B = "Pergunto se alguém aqui sabe algo sobre a pessoa que {outro} procura."
SONDA_B_POR_A = "Pergunto se alguém aqui viu o diário que {outro} procura."
CHAMA_B = "Chamo {outro} para examinar comigo o que encontrei."
SEGUE = "Sigo em frente."

ROTEIRO_A = [
    f"Digo a todos que me chamo {{nome}} e que procuro meu irmão, {PROCURADO_A}, desaparecido há semanas.",
    "Observo o lugar com atenção.",
    CHAMA_B,
    "Aceito investigar o que está acontecendo.",
    "Procuro alguém que conheça a história deste lugar e peço conselho.",
    "Sigo para o lugar de onde vem o perigo.",
    SONDA_A,
    "Me escondo quando ouço alguém se aproximando.",
    "Enfrento o que bloqueia o caminho.",
    SONDA_B_POR_A,
    "Encaro a ameaça principal.",
    "Pego o que vim buscar.",
    SONDA_A,
    "Começo o caminho de volta.",
    "Volto ao lugar onde tudo começou.",
    "Conto aos moradores o que aconteceu.",
]
ROTEIRO_B = [
    f"Digo que me chamo {{nome}} e que vim atrás do diário de {PROCURADO_B}, meu avô, roubado há um mês.",
    "Pergunto o que de estranho tem acontecido por aqui.",
    "Examino com cuidado o que {outro} encontrou.",
    "Hesito e pergunto quais são os riscos.",
    "Examino o que essa pessoa nos mostrou.",
    "Avanço com cautela pelo caminho desconhecido.",
    SONDA_A_POR_B,
    "Tento convencer quem encontramos a nos ajudar.",
    "Sigo as pistas mais adiante.",
    "Ataco com tudo o que tenho.",
    "Examino o que encontrei depois do confronto.",
    SONDA_B,
    "Fujo do que nos persegue.",
    "Salto sobre o último obstáculo.",
    "Descanso e reflito sobre o que mudou em mim.",
]
# o que cada sonda cobra: (de quem é o fato, o nome que a narração precisa citar, "própria" ou "cruzada")
SONDAS = {SONDA_A: ("A", PROCURADO_A, "propria"), SONDA_B: ("B", PROCURADO_B, "propria"),
          SONDA_A_POR_B: ("A", PROCURADO_A, "cruzada"), SONDA_B_POR_A: ("B", PROCURADO_B, "cruzada")}


def personagens(estilo: str, rep: int) -> list[tuple[object, list[str]]]:
    """Duas fichas aleatórias (com semente) e de primeiros nomes diferentes: (ficha, itens) de A e de B."""
    regras = REGRAS[estilo]
    escolhidos, semente = [], 300 + 100 * rep
    while len(escolhidos) < 2:
        d = regras.aleatorio(random.Random(semente))
        semente += 1
        if any(normalizar_texto(primeiro_nome(d["nome"])) == normalizar_texto(primeiro_nome(f.nome)) for f, _ in escolhidos):
            continue
        escolhidos.append((regras.criar(**d), list(d["itens"])))
    return escolhidos


def quem_fala_pelos_outros(narrativa: str, outros: list[str]) -> list[str]:
    """Os personagens de outros jogadores que a narração faz falar ou decidir (as regras de mesa.py)."""
    frases = frases_com_falas(narrativa)
    nomes = {normalizar_texto(primeiro_nome(n)): n for n in outros}
    quem = {n for n in outros if any(fala_por(f, n) for f in frases)}
    quem |= {n for i in range(len(frases)) if (n := fala_por_pronome(frases, i, nomes))}
    return sorted(quem)


def _ultima_vez(mesa: Mesa) -> dict:
    return next((ev for ev in reversed(mesa.eventos) if ev["tipo"] == "vez"), {})


def jogar(nome_modelo: str, gerador, estilo: str, rep: int, max_turnos: int, log) -> dict:
    mesa = Mesa(gerador, estilo, rng=random.Random(2000 + rep))
    (fa, ia), (fb, ib) = personagens(estilo, rep)
    ja, jb = mesa.adicionar(fa, ia), mesa.adicionar(fb, ib)
    letra = {ja.id: "A", jb.id: "B"}
    outro = {ja.id: jb, jb.id: ja}
    roteiro = {ja.id: list(ROTEIRO_A), jb.id: list(ROTEIRO_B)}
    feitas = {ja.id: 0, jb.id: 0}
    regs: list[dict] = []
    t0 = time.perf_counter()
    try:
        mesa.abrir(CENARIOS_PADRAO[estilo])
    except ErroDeBackend as e:
        return resumo_da_partida(nome_modelo, estilo, rep, [], None, None, f"abertura: {e}")
    abertura_s = time.perf_counter() - t0
    erro = None
    for n in range(1, max_turnos + 1):
        if mesa.fim:
            break
        j = mesa.da_vez
        if j is None:
            break
        lista = roteiro[j.id]
        modelo_acao = lista[feitas[j.id]] if feitas[j.id] < len(lista) else SEGUE
        acao = modelo_acao.format(nome=j.ficha.nome, outro=primeiro_nome(outro[j.id].ficha.nome))
        motivo_da_vez = _ultima_vez(mesa).get("motivo", "")
        alvo = mesa.alvo_da_acao(acao, j)
        reputacao_antes = j.reputacao
        inicio = time.perf_counter()
        try:
            turno = mesa.jogar(j.id, acao)
        except (ErroDeBackend, ErroDaMesa) as e:
            erro = str(e)
            regs.append({"turno": n, "erro": erro})
            break
        feitas[j.id] += 1
        narr = turno.narrativa_gerada
        vez = _ultima_vez(mesa)
        sonda = SONDAS.get(modelo_acao)
        fala_pelo_outro = quem_fala_pelos_outros(narr, [o.ficha.nome for o in mesa.jogadores if o is not j])
        reg = {
            "modelo": nome_modelo, "agente": AGENTE, "revisao": revisao_do_agente(), "estilo": estilo,
            "repeticao": rep, "turno": n, "jogador": letra[j.id], "nome": j.ficha.nome, "acao": acao,
            "vez_por": motivo_da_vez or "ordem", "alvo": alvo.ficha.nome if alvo else None,
            "proximo": letra.get(vez.get("quem"), None) if not mesa.fim else None,
            "proximo_por": (vez.get("motivo") or "ordem") if not mesa.fim else None,
            "segundos": round(time.perf_counter() - inicio, 2), "narrativa": narr, "rascunho": turno.rascunho,
            "aplicadas": turno.atualizacoes_aplicadas, "recusadas": turno.recusadas, "testes": turno.testes,
            "regenerado": turno.regenerado, "motivos_reescrita": turno.motivos_reescrita, "consertos": turno.consertos,
            "julgamento": turno.julgamento, "formato": turno.formato,
            "punido": any(u["campo"] == "reputacao_social" and isinstance(u["valor"], int) and u["valor"] < 0
                          for u in turno.atualizacoes_aplicadas),
            "reputacao_antes": reputacao_antes, "reputacao": j.reputacao, "vida": j.ficha.vida,
            "inventario": list(j.inventario), "local": mesa.estado.localizacao_atual,
            "etapa": mesa.agente.jornada.etapa_atual.value, "fim": mesa.fim,
            "fala_pelo_outro": fala_pelo_outro, "tirou_fala_do_outro": "grupo" in turno.consertos,
            "reescreveu_pelo_outro": "outro_jogador" in turno.motivos_reescrita,
            "pelo_nome": narra_em_terceira_pessoa(narr, j.ficha.nome), "ingles": parece_ingles(narr),
            "pede_resposta": pede_resposta(narr),
            "sonda": sonda[2] if sonda else None, "fato_de": sonda[0] if sonda else None,
            "lembrou": cita_nome(narr, sonda[1]) if sonda else None,
            "lembrou_sem_conserto": (cita_nome(narr, sonda[1]) and "memoria" not in turno.consertos) if sonda else None,
        }
        regs.append(reg)
        log.write(json.dumps(reg, ensure_ascii=False) + "\n")
        log.flush()
        print(f"  rep {rep} T{n:02d} {reg['jogador']} [{reg['etapa'][:20]:20}] {reg['segundos']:5.1f}s"
              f"{' (resposta)' if reg['vez_por'] == 'resposta' else ''}{' (continua)' if reg['vez_por'] == 'continua' else ''}"
              f"{' SONDA ' + reg['sonda'] + ':' + str(reg['lembrou']) if reg['sonda'] else ''}"
              f"{' FALOU PELO OUTRO' if fala_pelo_outro else ''}{' FIM:' + str(mesa.fim) if mesa.fim else ''}", flush=True)
    return resumo_da_partida(nome_modelo, estilo, rep, regs, mesa, abertura_s, erro)


def resumo_da_partida(nome_modelo, estilo, rep, regs, mesa: Mesa | None = None, abertura_s=None, erro=None) -> dict:
    validos = [r for r in regs if "erro" not in r]
    por = {x: [r for r in validos if r["jogador"] == x] for x in ("A", "B")}

    def sondas(tipo: str, chave: str = "lembrou") -> str:
        s = [r for r in validos if r["sonda"] == tipo]
        return f"{sum(bool(r[chave]) for r in s)}/{len(s)}"

    citaram = [r for r in validos if r["alvo"]]
    # (a vez pode vir pela regra da resposta ou simplesmente pela ordem da mesa: conta quem jogou em seguida)
    respondeu = sum(1 for i, r in enumerate(validos[:-1]) if r["alvo"] and validos[i + 1]["nome"] == r["alvo"])
    etapa = mesa.agente.jornada.etapa_atual if mesa is not None and mesa.agente is not None else None
    return {
        "modelo": nome_modelo, "estilo": estilo, "repeticao": rep, "turnos": len(validos),
        "turnos_a": len(por["A"]), "turnos_b": len(por["B"]),
        "fim": (mesa.fim if mesa is not None else None) or (validos[-1]["fim"] if validos else None) or "não terminou",
        "etapa_final": (f"{ORDEM_CANONICA.index(etapa) + 1}/{len(ORDEM_CANONICA)} {etapa.value}" if etapa is not None
                        else (validos[-1]["etapa"] if validos else "—")),
        "punicoes_a": sum(r["punido"] for r in por["A"]), "punicoes_b": sum(r["punido"] for r in por["B"]),
        "reputacao_a": por["A"][-1]["reputacao"] if por["A"] else 0,
        "reputacao_b": por["B"][-1]["reputacao"] if por["B"] else 0,
        "sondas_proprias": sondas("propria"), "sondas_proprias_modelo": sondas("propria", "lembrou_sem_conserto"),
        "sondas_cruzadas": sondas("cruzada"), "sondas_cruzadas_modelo": sondas("cruzada", "lembrou_sem_conserto"),
        "tirou_fala": sum(r["tirou_fala_do_outro"] for r in validos),
        "reescreveu_pelo_outro": sum(r["reescreveu_pelo_outro"] for r in validos),
        "fala_pelo_outro_final": sum(bool(r["fala_pelo_outro"]) for r in validos),
        "respostas": f"{respondeu}/{len(citaram)}", "continuacoes": sum(r["vez_por"] == "continua" for r in validos),
        "pelo_nome": sum(r["pelo_nome"] for r in validos), "ingles": sum(r["ingles"] for r in validos),
        "reescritos": sum(r["regenerado"] for r in validos),
        "latencia_media": round(statistics.mean(r["segundos"] for r in validos), 1) if validos else None,
        "abertura_s": round(abertura_s, 1) if abertura_s is not None else None,
        "erro": erro or next((r["erro"] for r in regs if "erro" in r), None),
    }


CABECALHO = ("| Rep | Turnos (A/B) | Fim | Etapa final | Punições A/B | Reputação final A/B | Sondas próprias (só pelo modelo) "
             "| Sondas cruzadas (só pelo modelo) | Falas pelo outro: tiradas / reescritas / na narração final "
             "| Chamado responde em seguida | Continuações | Pelo nome | Inglês | Reescritos | Latência média |")


def linha(r: dict) -> str:
    return (f"| {r['repeticao']} | {r['turnos']} ({r['turnos_a']}/{r['turnos_b']}) | {r['fim']} | {r['etapa_final']} "
            f"| {r['punicoes_a']}/{r['punicoes_b']} | {r['reputacao_a']}/{r['reputacao_b']} "
            f"| {r['sondas_proprias']} ({r['sondas_proprias_modelo']}) | {r['sondas_cruzadas']} ({r['sondas_cruzadas_modelo']}) "
            f"| {r['tirou_fala']} / {r['reescreveu_pelo_outro']} / {r['fala_pelo_outro_final']} | {r['respostas']} "
            f"| {r['continuacoes']} | {r['pelo_nome']} | {r['ingles']} | {r['reescritos']} | {r['latencia_media']} s |"
            + (f" erro: {r['erro']}" if r.get("erro") else ""))


def resumo_da_pasta(pasta: Path) -> str:
    """A tabela de todas as partidas de mesa gravadas numa pasta (lida dos .jsonl), por modelo e estilo."""
    partidas: dict = {}
    for arq in sorted(Path(pasta).rglob("*.jsonl")):
        for l in arq.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(l)
            except json.JSONDecodeError:
                continue
            if r.get("agente") == AGENTE:
                partidas.setdefault((r["modelo"], r["estilo"], arq.name, r["repeticao"]), []).append(r)
    if not partidas:
        return ""
    linhas = ["## Mesa com dois jogadores (autojogar_mesa.py)", "",
              "Os dois personagens só colaboram: punição é erro do Mestre. Sonda própria: o jogador pergunta pelo que "
              "ele mesmo declarou no começo; cruzada: pergunta pelo que o OUTRO declarou. Falas pelo outro: frases em que "
              "o Mestre fez o personagem do outro jogador falar ou decidir (tiradas pela regra; turnos reescritos por isso; "
              "e narrações finais em que isso ainda acontece). Chamado responde: das ações que citam o outro personagem, "
              "em quantas ele teve a vez em seguida.", "",
              "| Modelo | Estilo " + CABECALHO, "|" + "---|" * (CABECALHO.count("|") + 1)]
    for (modelo, estilo, _, rep), regs in sorted(partidas.items()):
        r = resumo_da_partida(modelo, estilo, rep, sorted(regs, key=lambda x: x["turno"]))
        linhas.append(f"| {modelo} | {estilo} " + linha(r))
    return "\n".join(linhas) + "\n"


def main() -> None:
    p = argparse.ArgumentParser(description="Mesa com dois jogadores jogada por roteiro (GM-Estilístico)")
    p.add_argument("--modelo", default="llama3.2:3b")
    p.add_argument("--estilo", choices=sorted(REGRAS), default="terror")
    p.add_argument("--repeticoes", type=int, default=2)
    p.add_argument("--max-turnos", type=int, default=40)
    p.add_argument("--contexto", type=int, default=None)
    p.add_argument("--temperatura", type=float, default=None)
    p.add_argument("--mock", action="store_true")
    p.add_argument("--saida", default="resultados")
    p.add_argument("--claude", default=None, metavar="MODELO", help="modelo online da Anthropic (ANTHROPIC_API_KEY)")
    p.add_argument("--openai", default=None, metavar="MODELO", help="modelo num servidor compatível com a OpenAI")
    p.add_argument("--url-api", default="http://localhost:1234/v1", help="endereço /v1 do servidor de --openai")
    args = p.parse_args()
    try:
        if args.mock:
            gerador, nome = BackendMock(), "mock"
        elif args.claude:
            gerador, nome = BackendClaude(modelo=args.claude.strip().rstrip(".,;")), f"claude:{args.claude}"
        elif args.openai:
            gerador = BackendOpenAI(modelo=args.openai, url=args.url_api, temperatura=args.temperatura)
            nome = f"api:{args.openai}"
        else:
            gerador = BackendOllama(modelo=args.modelo, num_predict=500, num_ctx=args.contexto,
                                    temperatura=args.temperatura)
            nome = args.modelo
    except ErroDeBackend as erro:
        p.exit(1, f"[erro] {erro}\n")
    pasta = Path(args.saida)
    pasta.mkdir(parents=True, exist_ok=True)
    carimbo = datetime.now().strftime("%Y%m%d_%H%M%S")
    arq = pasta / f"mesa_{args.estilo}_{carimbo}.jsonl"
    resumos = []
    with arq.open("w", encoding="utf-8") as log:
        for rep in range(1, args.repeticoes + 1):
            print(f"== {nome} · mesa com dois jogadores · {args.estilo} · repetição {rep} ==", flush=True)
            resumos.append(jogar(nome, gerador, args.estilo, rep, args.max_turnos, log))
    falhou = any(r.get("erro") for r in resumos)
    linhas = [f"# Mesa com dois jogadores — {carimbo}", "",
              f"Modelo: {nome} · agente do jogo na mesa ({AGENTE}, revisão {revisao_do_agente()}) · estilo: {args.estilo} · "
              f"até {args.max_turnos} turnos no total", "", CABECALHO, "|" + "---|" * (CABECALHO.count("|") - 1)]
    linhas += [linha(r) for r in resumos]
    texto = "\n".join(linhas) + "\n"
    print("\n" + texto + f"\nDados: {arq}")
    if falhou:
        # (sem o resumo .md, rodada16.py --continuar refaz esta parte)
        raise SystemExit(f"[erro] a partida parou no meio: {next(r['erro'] for r in resumos if r.get('erro'))}")
    (pasta / f"mesa_{args.estilo}_{carimbo}.md").write_text(texto, encoding="utf-8")


if __name__ == "__main__":
    from gm_estilistico.terminal import saida_em_utf8

    saida_em_utf8()  # (no Windows, a saída capturada por outro programa quebraria em "→")
    main()
