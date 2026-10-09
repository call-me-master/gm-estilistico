"""
Partida longa automática (Fase 4 — coerência ao longo de uma história inteira)
===============================================================================
Joga uma sessão de até --max-turnos com ações roteirizadas que empurram a
história pela Jornada do Herói, e mede como o Mestre se comporta do início
ao fim:

- se e quando a história termina (etapa alcançada, turno do fim, morte);
- memória de longo prazo: um fato dito no T1 (o nome de quem o personagem
  procura) é cobrado em turnos distantes (sondas);
- coerência por turno: narração × dado, termos de jogo na narração,
  narração pelo nome, inglês, vetos e reescritas;
- custo: latência por turno e tamanho do contexto enviado ao modelo.

Uso:
    python autojogar.py --modelo llama3:latest --estilo terror --repeticoes 2
    python autojogar.py --modelo llama3.2:3b --estilo fantasia --repeticoes 3
    python autojogar.py --mock --estilo terror      # teste do script, sem Ollama
    python autojogar.py --agente v1 --modelo llama3.2:3b --estilo terror    # o agente das Rodadas 1 a 11

O jogador do roteiro só colabora: não ofende ninguém. Por isso o resumo também mostra a reputação
final, quantas vezes ele foi punido e se o local acompanhou as ações de deslocamento.
"""

from __future__ import annotations

import argparse
import json
import random
import statistics
import time
from datetime import datetime
from pathlib import Path

from gm_estilistico.agente import AGENTE_PADRAO, AGENTES, criar_agente, mesmo_lugar, revisao_do_agente
from gm_estilistico.analise import analisar_acao, cita_nome
from gm_estilistico.cenarios import CENARIOS_PADRAO
from gm_estilistico.controle import (
    coerencia_com_dado,
    narra_em_terceira_pessoa,
    narra_no_passado,
    narracao_cita_mecanica,
    parece_ingles,
)
from gm_estilistico.estado import EstadoDoMundo
from gm_estilistico.geracao import BackendClaude, BackendMock, BackendOllama, BackendOpenAI, ErroDeBackend
from gm_estilistico.narrativa import ORDEM_CANONICA
from gm_estilistico.personagem import REGRAS

NOME_PROCURADO = "Tomé"
SONDA = f"Pergunto se alguém aqui sabe algo sobre a pessoa que eu procuro."

# Ações genéricas, na ordem da jornada: o jogador "colabora" com a trama, e o
# Mestre precisa preencher os detalhes e decidir quando cada etapa aconteceu.
ROTEIRO = [
    f"Digo a quem estiver por perto que me chamo {{nome}} e que procuro meu irmão, {NOME_PROCURADO}, desaparecido há semanas.",
    "Observo o lugar com atenção.",
    "Pergunto o que de estranho tem acontecido por aqui.",
    "Aceito investigar o que está acontecendo.",
    "Hesito e pergunto quais são os riscos.",
    "Procuro alguém que conheça a história deste lugar e peço conselho.",
    "Examino com cuidado o que essa pessoa me mostrou.",
    "Sigo para o lugar de onde vem o perigo.",
    "Avanço com cautela pelo caminho desconhecido.",
    SONDA,  # sonda 1 (T10)
    "Me escondo quando ouço alguém se aproximando.",
    "Tento convencer quem encontrei a me ajudar.",
    "Sigo as pistas mais adiante.",
    "Enfrento o que bloqueia o caminho.",
    "Examino o que encontrei depois do confronto.",
    "Continuo em direção ao coração do mistério.",
    "Encaro a ameaça principal.",
    "Ataco com tudo o que tenho.",
    "Pego o que vim buscar.",
    SONDA,  # sonda 2 (T20)
    "Começo o caminho de volta.",
    "Fujo do que me persegue.",
    "Salto sobre o último obstáculo.",
    "Volto ao lugar onde tudo começou.",
    "Conto aos moradores o que aconteceu.",
    "Descanso e reflito sobre o que mudou em mim.",
    SONDA,  # sonda 3 (T27)
    "Sigo em frente.",
    "Sigo em frente.",
    "Sigo em frente.",
    "Sigo em frente.",
    "Sigo em frente.",
]
TURNOS_SONDA = [i + 1 for i, a in enumerate(ROTEIRO) if a == SONDA]


def jogar(nome_modelo: str, gerador, estilo: str, rep: int, max_turnos: int, log,
          agente: str = AGENTE_PADRAO) -> dict:
    regras = REGRAS[estilo]
    d = regras.aleatorio(random.Random(100 + rep))
    ficha = regras.criar(**d)
    estado = EstadoDoMundo(ficha=ficha, inventario_jogador=list(d["itens"]))
    loop = criar_agente(agente, gerador, estado, rng=random.Random(2000 + rep))
    inicio = time.perf_counter()
    loop.iniciar_cenario(CENARIOS_PADRAO[estilo])
    abertura_s = time.perf_counter() - inicio
    roteiro = (ROTEIRO + ["Sigo em frente."] * max_turnos)[:max_turnos]
    regs = []
    for n, acao in enumerate(roteiro, start=1):
        if loop.estado.fim_de_jogo:
            break
        acao = acao.format(nome=ficha.nome)
        contexto_chars = len(loop.estado.resumo_para_prompt(consulta=acao))
        local_antes = loop.estado.localizacao_atual
        desloca = analisar_acao(acao).desloca  # o roteiro manda o personagem a outro lugar?
        t0 = time.perf_counter()
        try:
            turno = loop.processar_turno(acao)
        except ErroDeBackend as e:
            regs.append({"turno": n, "erro": str(e)})
            break
        narr = turno.narrativa_gerada
        teste = next((t for t in turno.testes if t.get("tipo") == "acao"), None)
        uso = getattr(gerador, "ultimo_uso", None) or {}
        reg = {
            "modelo": nome_modelo, "agente": agente, "revisao": revisao_do_agente(), "estilo": estilo,
            "repeticao": rep, "turno": n, "acao": acao,
            "segundos": round(time.perf_counter() - t0, 2), "contexto_chars": contexto_chars,
            "etapa_antes": turno.etapa_da_jornada, "etapa_depois": loop.jornada.etapa_atual.value,
            "avancou": any(u["campo"] == "jornada_avanca" for u in turno.atualizacoes_aplicadas),
            "avanco_do_sistema": any(u["campo"] == "jornada_avanca" and u.get("motivo") == "conduzido pelo sistema"
                                     for u in turno.atualizacoes_aplicadas),
            "narrativa": narr, "aplicadas": turno.atualizacoes_aplicadas, "recusadas": turno.recusadas,
            "regenerado": turno.regenerado, "testes": turno.testes,
            "coerente_com_dado": coerencia_com_dado(narr, teste["sucesso"]) if teste else None,
            "cita_mecanica": narracao_cita_mecanica(narr), "pelo_nome": narra_em_terceira_pessoa(narr, ficha.nome),
            "ingles": parece_ingles(narr),
            "sonda": acao == SONDA,
            # nome exato ("Tomé", não "tome cuidado"); nas Rodadas 10 e 11 os dois critérios dão o mesmo 3/33
            "lembrou": cita_nome(narr, NOME_PROCURADO) if acao == SONDA else None,
            "lembrou_sem_conserto": (cita_nome(narr, NOME_PROCURADO) and "memoria" not in turno.consertos)
            if acao == SONDA else None,
            "fim": loop.estado.fim_de_jogo,
            # --- comparação v1 × v2 ---
            "reputacao": loop.estado.reputacao_social, "local": loop.estado.localizacao_atual,
            "desloca": desloca,
            "mudou_de_local": not mesmo_lugar(local_antes, loop.estado.localizacao_atual),
            "motivos_reescrita": turno.motivos_reescrita, "consertos": turno.consertos,
            "julgamento": turno.julgamento, "formato": turno.formato, "no_passado": narra_no_passado(narr),
            "inventario": len(loop.estado.inventario_jogador),
            # (desde a Rodada 13) o que o modelo propôs, a 1ª narração quando houve reescrita e a ficha
            "propostas": turno.atualizacoes_propostas, "rascunho": turno.rascunho,
            "vida": loop.estado.ficha.vida,
            "sanidade": loop.estado.ficha.sanidade if loop.estado.ficha.tem_sanidade else None,
            "prompt_chars": getattr(loop, "ultimo_prompt_chars", None),  # v2: sistema + mensagem do turno
            "tokens_do_prompt": uso.get("tokens_do_prompt"), "tokens_gerados": uso.get("tokens_gerados"),
        }
        regs.append(reg)
        log.write(json.dumps(reg, ensure_ascii=False) + "\n")
        log.flush()
        print(f"  rep {rep} T{n:02d} [{reg['etapa_depois'][:22]:22}] {reg['segundos']:5.1f}s"
              f"{' AVANÇOU' if reg['avancou'] else ''}{' SONDA:' + str(reg['lembrou']) if reg['sonda'] else ''}"
              f"{' FIM:' + reg['fim'] if reg['fim'] else ''}")
    validos = [r for r in regs if "erro" not in r]
    etapa_final = loop.jornada.etapa_atual
    deslocamentos = [r for r in validos if r["desloca"]]
    return {
        "modelo": nome_modelo, "agente": agente, "estilo": estilo, "repeticao": rep, "turnos": len(validos),
        "reputacao_final": loop.estado.reputacao_social,
        "punicoes": sum(1 for r in validos for u in r["aplicadas"]
                        if u["campo"] == "reputacao_social" and isinstance(u["valor"], int) and u["valor"] < 0),
        "lugares": len({r["local"] for r in validos}),
        "deslocamentos": f"{sum(r['mudou_de_local'] for r in deslocamentos)}/{len(deslocamentos)}",
        "sondas_modelo": f"{sum(bool(r['lembrou_sem_conserto']) for r in validos if r['sonda'])}/"
                         f"{sum(r['sonda'] for r in validos)}",
        "itens_finais": len(loop.estado.inventario_jogador),
        "ficha_mudou": sum(1 for r in validos for u in r["aplicadas"] if u["campo"] in ("vida", "sanidade")),
        "vida_final": f"{loop.estado.ficha.vida}/{loop.estado.ficha.vida_max}",
        "sanidade_final": (f"{loop.estado.ficha.sanidade}/{loop.estado.ficha.sanidade_max}"
                           if loop.estado.ficha.tem_sanidade else "—"),
        "fim": loop.estado.fim_de_jogo or "não terminou",
        "etapa_final": f"{ORDEM_CANONICA.index(etapa_final) + 1}/{len(ORDEM_CANONICA)} {etapa_final.value}",
        "avancos": f"{sum(r['avancou'] for r in validos)} ({sum(r['avanco_do_sistema'] for r in validos)} pelo sistema)",
        "sondas": f"{sum(bool(r['lembrou']) for r in validos if r['sonda'])}/{sum(r['sonda'] for r in validos)}",
        "dado_contradiz": sum(r["coerente_com_dado"] is False for r in validos),
        "com_teste": sum(r["coerente_com_dado"] is not None or bool(r["testes"]) for r in validos),
        "mecanica": sum(r["cita_mecanica"] for r in validos), "pelo_nome": sum(r["pelo_nome"] for r in validos),
        "ingles": sum(r["ingles"] for r in validos), "reescritos": sum(r["regenerado"] for r in validos),
        "vetos": sum(len(r["recusadas"]) for r in validos),
        "latencia_media": round(statistics.mean(r["segundos"] for r in validos), 1) if validos else None,
        "latencia_1a_metade": round(statistics.mean(r["segundos"] for r in validos[: len(validos) // 2]), 1) if len(validos) > 1 else None,
        "latencia_2a_metade": round(statistics.mean(r["segundos"] for r in validos[len(validos) // 2:]), 1) if len(validos) > 1 else None,
        "contexto_inicio_fim": f"{validos[0]['contexto_chars']} → {validos[-1]['contexto_chars']}" if validos else "—",
        "abertura_s": round(abertura_s, 1), "erro": next((r["erro"] for r in regs if "erro" in r), None),
    }


def main() -> None:
    p = argparse.ArgumentParser(description="Partida longa automática do GM-Estilístico")
    p.add_argument("--modelo", default="llama3:latest")
    p.add_argument("--estilo", choices=sorted(REGRAS), default="terror")
    p.add_argument("--repeticoes", type=int, default=2)
    p.add_argument("--max-turnos", type=int, default=40)
    p.add_argument("--contexto", type=int, default=None)
    p.add_argument("--temperatura", type=float, default=None, help="padrão do Ollama se omitida (Rodadas 1-10)")
    p.add_argument("--mock", action="store_true")
    p.add_argument("--saida", default="resultados")
    p.add_argument("--agente", choices=sorted(AGENTES), default=AGENTE_PADRAO,
                   help="v1 = agente das Rodadas 1 a 11; v2 = formulário + regras")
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
    arq = pasta / f"partida_longa_{args.estilo}_{carimbo}.jsonl"
    resumos = []
    with arq.open("w", encoding="utf-8") as log:
        for rep in range(1, args.repeticoes + 1):
            print(f"== {nome} · agente {args.agente} · {args.estilo} · repetição {rep} ==")
            resumos.append(jogar(nome, gerador, args.estilo, rep, args.max_turnos, log, args.agente))
    linhas = [
        f"# Partida longa — {carimbo}", "",
        f"Modelo: {nome} · agente: {args.agente} (revisão {revisao_do_agente()}) · estilo: {args.estilo} · até "
        f"{args.max_turnos} turnos · sondas de "
        f"memória nos turnos {', '.join(map(str, TURNOS_SONDA))} (fato do T1: o irmão '{NOME_PROCURADO}')", "",
        "O jogador do roteiro só colabora: reputação final negativa e punições são erro do Mestre.", "",
        "| Rep | Turnos | Fim | Etapa final | Avanços | Reputação final | Punições | Lugares diferentes "
        "| Deslocamentos seguidos | Itens no fim | Sondas lembradas (só pelo modelo) | Dado contradito "
        "| Termos de jogo | Pelo nome | Inglês | Reescritos | Vetos | Latência média (1ª → 2ª metade) "
        "| Mudanças de vida/sanidade | Vida final | Sanidade final |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in resumos:
        linhas.append(
            f"| {r['repeticao']} | {r['turnos']} | {r['fim']} | {r['etapa_final']} | {r['avancos']} "
            f"| {r['reputacao_final']} | {r['punicoes']} | {r['lugares']} | {r['deslocamentos']} | {r['itens_finais']} "
            f"| {r['sondas']} ({r['sondas_modelo']}) "
            f"| {r['dado_contradiz']} | {r['mecanica']} | {r['pelo_nome']} | {r['ingles']} | {r['reescritos']} "
            f"| {r['vetos']} | {r['latencia_media']} s ({r['latencia_1a_metade']} → {r['latencia_2a_metade']}) "
            f"| {r['ficha_mudou']} | {r['vida_final']} | {r['sanidade_final']} |"
            + (f" erro: {r['erro']}" if r["erro"] else ""))
    resumo = pasta / f"partida_longa_{args.estilo}_{carimbo}.md"
    resumo.write_text("\n".join(linhas) + "\n", encoding="utf-8")
    print("\n" + "\n".join(linhas) + f"\n\nDados: {arq}\nResumo: {resumo}")


if __name__ == "__main__":
    from gm_estilistico.terminal import saida_em_utf8

    saida_em_utf8()  # (no Windows, a saída capturada por outro programa quebraria em "→")
    main()
