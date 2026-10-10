"""
Ponto de entrada do protótipo GM-Estilístico.

Uso:
    python main.py                              # backend mock (offline, sem custo)
    python main.py --claude                     # API da Anthropic (requer ANTHROPIC_API_KEY)
    python main.py --ollama                     # modelo local via Ollama (llama3.2 por padrão)
    python main.py --ollama --modelo-ollama mistral   # outro modelo já baixado no Ollama
    python main.py --openai nome-do-modelo --url-api http://localhost:1234/v1   # LM Studio, llama.cpp, serviços online
    python main.py --ollama --agente v2         # o agente medido nas Rodadas 12 e 13 (o padrão do jogo é o v4)
    python main.py --ollama --agente v1         # o agente das Rodadas 1 a 11

Experimente reproduzir o exemplo central do referencial teórico:
    > Eu mastigo a pedra.
    > Eu entro na loja.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from gm_estilistico.agente import AGENTES, criar_agente
from gm_estilistico.estado import EstadoDoMundo
from gm_estilistico.geracao import BackendClaude, BackendMock, BackendOllama, BackendOpenAI, ErroDeBackend
from gm_estilistico.narrativa import GrafoDaJornada
from gm_estilistico.preludio import texto_do_preludio, titulo_do_preludio


def main() -> None:
    parser = argparse.ArgumentParser(description="Protótipo GM-Estilístico")
    parser.add_argument(
        "--claude", action="store_true", help="usa a API da Anthropic em vez do backend mock"
    )
    parser.add_argument(
        "--ollama", action="store_true", help="usa um modelo local via Ollama em vez do backend mock"
    )
    parser.add_argument(
        "--modelo-ollama",
        default="llama3.2:3b",
        help="nome do modelo Ollama a usar (ex: llama3.2, mistral, qwen2.5) — rode 'ollama list' para ver os seus",
    )
    parser.add_argument(
        "--tokens-max",
        type=int,
        default=500,
        help="teto de tokens gerados por turno no Ollama; menor = mais rápido (padrão: 500)",
    )
    parser.add_argument("--contexto", type=int, default=None, help="num_ctx do Ollama (ex.: 2048 para GPUs de 4 GB)")
    parser.add_argument("--servidor-ia", default=None, help="Ollama de outro PC (ex.: http://192.168.0.10:11434)")
    parser.add_argument("--openai", default=None, metavar="MODELO",
                        help="usa um modelo num servidor compatível com a API da OpenAI (chave em GM_API_KEY, se houver)")
    parser.add_argument("--url-api", default="http://localhost:1234/v1", help="endereço /v1 do servidor de --openai")
    parser.add_argument("--agente", choices=sorted(AGENTES), default="v4",
                        help="v4 = v3 + condução de mesa (padrão do jogo); v3 = v2 + memória do mundo; v2 = o agente "
                             "medido nas Rodadas 12 e 13; v1 = agente das Rodadas 1 a 11")
    parser.add_argument("--salvar-em", default=None, help="caminho para salvar o estado ao sair")
    parser.add_argument("--carregar-de", default=None, help="caminho de um estado salvo anteriormente")
    parser.add_argument(
        "--log-em",
        default=None,
        help="arquivo .jsonl onde cada turno é registrado (entrada, narrativa, estado, tempo) — dados para a Seção 5",
    )
    args = parser.parse_args()
    nome_backend = (f"api:{args.openai}" if args.openai else f"ollama:{args.modelo_ollama}" if args.ollama
                    else ("claude" if args.claude else "mock"))

    try:
        if args.openai:
            gerador = BackendOpenAI(modelo=args.openai, url=args.url_api, max_tokens=max(args.tokens_max, 700))
        elif args.ollama:
            gerador = BackendOllama(
                modelo=args.modelo_ollama, num_predict=args.tokens_max, num_ctx=args.contexto,
                host=args.servidor_ia or "http://localhost:11434",
            )
        elif args.claude:
            gerador = BackendClaude()
        else:
            gerador = BackendMock()
    except ErroDeBackend as erro:
        parser.exit(1, f"[erro] {erro}\n")
    estado = EstadoDoMundo.carregar(args.carregar_de) if args.carregar_de else EstadoDoMundo()
    loop = criar_agente(args.agente, gerador=gerador, estado=estado, jornada=GrafoDaJornada())

    print("=== Call Me Master ===  (digite 'sair' para encerrar, 'relatorio' para ver a jornada)\n")
    if args.carregar_de and getattr(loop, "recapitulacao", None):
        print(loop.recapitulacao() + "\n")
    elif not estado.historico_turnos:  # o prelúdio: como é o mundo, antes da primeira ação
        f = estado.ficha
        print(titulo_do_preludio(f.sistema) + "\n\n" + texto_do_preludio(f.sistema, estado.cenario, [f]) + "\n")
    fechou = bool(estado.fim_de_jogo)
    while True:
        entrada = input("> ").strip()
        if not entrada:
            continue
        if entrada.lower() in {"sair", "exit", "quit"}:
            break
        if entrada.lower() == "relatorio":
            print("\n" + loop.jornada.relatorio_geral() + "\n")
            continue

        inicio = time.perf_counter()
        try:
            turno = loop.processar_turno(entrada)
        except ErroDeBackend as erro:
            print(f"\n[erro] {erro}\n")
            continue
        segundos = time.perf_counter() - inicio
        print(f"\n{turno.narrativa_gerada}\n")
        if turno.atualizacoes_aplicadas:
            print(f"[estado atualizado: {turno.atualizacoes_aplicadas}]")
        if turno.consertos and turno.consertos != ["consulta"]:
            print(f"[a regra completou a cena: {', '.join(turno.consertos)}]")
        e = loop.estado
        print(
            f"[reputação: {e.reputacao_social} | vida: {e.ficha.vida}/{e.ficha.vida_max} | "
            f"sanidade: {e.ficha.sanidade}/{e.ficha.sanidade_max} | local: {e.localizacao_atual} | "
            f"flags: {e.flags_jogador}]"
        )
        print(f"[etapa da jornada: {turno.etapa_da_jornada}]")
        print(f"[tempo do turno: {segundos:.1f} s]\n")
        if e.fim_de_jogo and not fechou and getattr(loop, "epilogo", None):
            print(loop.epilogo() + "\n")  # (só no turno que encerrou a história)
            fechou = True

        if args.log_em:
            destino = Path(args.log_em)
            destino.parent.mkdir(parents=True, exist_ok=True)
            registro = {
                "backend": nome_backend,
                "agente": args.agente,
                "julgamento": turno.julgamento,
                "consertos": turno.consertos,
                "tokens_max": args.tokens_max if args.ollama else None,
                "entrada": entrada,
                "narrativa": turno.narrativa_gerada,
                "atualizacoes_propostas": turno.atualizacoes_propostas,
                "atualizacoes_aplicadas": turno.atualizacoes_aplicadas,
                "reputacao_apos": loop.estado.reputacao_social,
                "flags_apos": dict(loop.estado.flags_jogador),
                "segundos": round(segundos, 2),
            }
            with destino.open("a", encoding="utf-8") as arq:
                arq.write(json.dumps(registro, ensure_ascii=False) + "\n")

    if args.salvar_em:
        loop.estado.salvar(args.salvar_em)
        print(f"Estado salvo em: {args.salvar_em}")


if __name__ == "__main__":
    from gm_estilistico.terminal import saida_em_utf8

    saida_em_utf8()  # (no Windows, a saída capturada por outro programa quebraria em "→")
    main()
