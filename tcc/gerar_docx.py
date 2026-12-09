"""
Gera o TCC em .docx a partir das partes em tcc/partes/*.tex, usando o modelo da Fatec Ourinhos
(modelo_fatec_v1.6.docx). Só usa a biblioteca padrão do Python; roda no Windows e no Linux.

    python tcc/gerar_docx.py        (a partir da pasta do projeto)

O que faz, nesta ordem:
  1. roda os testes do projeto, grava o resultado de cada um em testes/registro_dos_testes.txt e põe os números
     dessa execução no texto (marcas NUMTOTALTESTES, NUMERODETESTES e NUMPULADOS);
  2. junta as partes num main.tex (só para conferência; o Word não precisa de LaTeX);
  3. onde houver o LibreOffice e o pypdf, pagina o documento para achar os quadros que passam de uma página
     (paginar()) e guarda os cortes em cortes_dos_quadros.json; sem eles, usa os cortes guardados e avisa se o
     texto mudou desde a última medição;
  4. converte o texto, as tabelas, as figuras, as citações (ABNT) e o glossário para o .docx; o quadro que continua
     na página seguinte repete o número, o título e o cabeçalho, com "(continua)", "(continuação)" e "(conclusão)".

As partes usam um subconjunto pequeno de LaTeX: \\section, \\subsection, \\textbf, \\textit, \\texttt,
\\cite{chave}, \\citeonline{chave}, \\ref{rótulo}, tabelas com \\toprule/\\midrule/\\bottomrule e figuras
com \\includegraphics. Para mudar um número ou um parágrafo, edite a parte e rode de novo.
A Figura 1 é desenhada por gerar_figura1.py (precisa do matplotlib; a imagem pronta já vem em figuras/).
"""
import collections
import contextlib
import datetime
import hashlib
import io
import json
import os
import platform
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile
from xml.sax.saxutils import escape

BASE = os.path.dirname(os.path.abspath(__file__))
PROJETO = os.path.dirname(BASE)
TEX = os.path.join(BASE, "main.tex")
MODELO = os.path.join(BASE, "modelo_fatec_v1.6.docx")
SAIDA = os.path.join(BASE, "TCC_GM_Estilistico.docx")
# a mesma versão no roteiro do modelo da Fatec: 3 METODOLOGIA (com o desenvolvimento), 4 RESULTADOS, 5 CONCLUSÃO
SAIDA_TEMPLATE = os.path.join(BASE, "TCC_GM_Estilistico_template.docx")

FONTE = '<w:rFonts w:ascii="Arial" w:hAnsi="Arial" w:cs="Arial"/>'
ESP = '<w:spacing w:before="113" w:after="113" w:line="240" w:lineRule="auto"/>'

# ------------------------------------------------------------ citações ---
AUTORES = {
    "chen2025": ("Chen", "Chen", 2025),
    "gallotta2024": ("Gallotta et al.", "Gallotta et al.", 2024),
    "jin2022": ("Jin et al.", "Jin et al.", 2022),
    "kabashkin2025": ("Kabashkin; Zervina; Misnevs", "Kabashkin, Zervina e Misnevs", 2025),
    "maleki2024": ("Maleki; Zhao", "Maleki e Zhao", 2024),
    "novikova2025": ("Novikova et al.", "Novikova et al.", 2025),
    "yu2025": ("Yu et al.", "Yu et al.", 2025),
    "hu2022": ("Hu et al.", "Hu et al.", 2022),
    "dettmers2023": ("Dettmers et al.", "Dettmers et al.", 2023),
    "lewis2020": ("Lewis et al.", "Lewis et al.", 2020),
    "hevner2004": ("Hevner et al.", "Hevner et al.", 2004),
    "campbell1949": ("Campbell", "Campbell", 1949),
    "vogler2007": ("Vogler", "Vogler", 2007),
    "fisher1922": ("Fisher", "Fisher", 1922),
    "meta2024": ("Meta AI", "Meta AI", "2024a"),
    "meta2024b": ("Meta AI", "Meta AI", "2024b"),
    "ollama2026": ("Ollama", "Ollama", 2026),
    "unsloth2026": ("Unsloth AI", "Unsloth AI", 2026),
    "srd2023": ("Wizards of the Coast", "Wizards of the Coast", 2023),
    "lovecraft1928": ("Lovecraft", "Lovecraft", 1928),
    "lovecraft1926": ("Lovecraft", "Lovecraft", 1926),
    "brasil1998": ("Brasil", "Brasil", 1998),
    "cnpq2026": ("Conselho Nacional de Desenvolvimento Científico e Tecnológico",
                 "Conselho Nacional de Desenvolvimento Científico e Tecnológico", 2026),
    "brasil2026": ("Brasil", "Brasil", 2026),
    "wasserstein2016": ("Wasserstein; Lazar", "Wasserstein e Lazar", 2016),
}
CITADAS = set()

# Referências em ABNT (NBR 6023). Negrito marcado com **...**.
REFERENCIAS = {
    "brasil1998": "BRASIL. **Lei n.º 9.610, de 19 de fevereiro de 1998**. Altera, atualiza e consolida a legislação sobre direitos autorais e dá outras providências. Diário Oficial da União, Brasília, DF, 1998. Disponível em: https://www.planalto.gov.br/ccivil_03/leis/l9610.htm. Acesso em: 1 out. 2026.",
    "brasil2026": "BRASIL. Ministério da Ciência, Tecnologia e Inovação. Conselho Nacional de Desenvolvimento Científico e Tecnológico. **Portaria CNPq n.º 2.664, de 6 de março de 2026**. Institui a Política de Integridade na Atividade Científica do CNPq. Diário Oficial da União: seção 1, Brasília, DF, n. 47, p. 4, 11 mar. 2026. Disponível em: https://www.in.gov.br/web/dou/-/portaria-cnpq-n-2.664-de-6-de-marco-de-2026-691779232. Acesso em: 8 nov. 2026.",
    "wasserstein2016": "WASSERSTEIN, Ronald L.; LAZAR, Nicole A. The ASA's Statement on p-Values: Context, Process, and Purpose. **The American Statistician**, v. 70, n. 2, p. 129-133, 2016. DOI: 10.1080/00031305.2016.1154108.",
    "campbell1949": "CAMPBELL, Joseph. **The Hero with a Thousand Faces**. New York: Pantheon Books, 1949.",
    "chen2025": "CHEN, Bowei. Optimization Strategies for Role-Playing Games Based on Large Language Models. In: INTERNATIONAL CONFERENCE ON DATA SCIENCE AND ENGINEERING, 2., 2025. **Proceedings of the 2nd International Conference on Data Science and Engineering (ICDSE 2025)**. [S. l.]: SciTePress, 2025. v. 1, p. 632-637. DOI: 10.5220/0013703100004670. Disponível em: https://www.scitepress.org/PublishedPapers/2025/137031/. Acesso em: 18 out. 2026.",
    "cnpq2026": "CONSELHO NACIONAL DE DESENVOLVIMENTO CIENTÍFICO E TECNOLÓGICO. **Diretrizes de integridade na pesquisa apoiada pelo CNPq**. Brasília, DF: CNPq, 2026. Disponível em: https://www.gov.br/cnpq/pt-br/composicao/comissao-de-integridade/diretrizes. Acesso em: 7 nov. 2026.",
    "dettmers2023": "DETTMERS, Tim et al. QLoRA: Efficient Finetuning of Quantized LLMs. In: ADVANCES IN NEURAL INFORMATION PROCESSING SYSTEMS, 36., 2023. **Proceedings** [...]. NeurIPS 2023, 2023. p. 10088-10115. Disponível em: https://arxiv.org/abs/2305.14314. Acesso em: 1 out. 2026.",
    "fisher1922": "FISHER, Ronald A. On the Interpretation of χ² from Contingency Tables, and the Calculation of P. **Journal of the Royal Statistical Society**, v. 85, n. 1, p. 87-94, 1922.",
    "gallotta2024": "GALLOTTA, Roberto et al. **Large Language Models and Games**: A Survey and Roadmap. arXiv preprint arXiv:2402.18659, 2024. Disponível em: https://arxiv.org/abs/2402.18659. Acesso em: 28 out. 2025.",
    "hevner2004": "HEVNER, Alan R. et al. Design Science in Information Systems Research. **MIS Quarterly**, v. 28, n. 1, p. 75-105, 2004.",
    "hu2022": "HU, Edward J. et al. LoRA: Low-Rank Adaptation of Large Language Models. In: INTERNATIONAL CONFERENCE ON LEARNING REPRESENTATIONS, 2022. **Proceedings** [...]. ICLR 2022, 2022. Disponível em: https://arxiv.org/abs/2106.09685. Acesso em: 1 out. 2026.",
    "jin2022": "JIN, Di et al. Deep Learning for Text Style Transfer: A Survey. **Computational Linguistics**, v. 48, n. 1, p. 155-205, 2022. Disponível em: https://direct.mit.edu/coli/article/48/1/155/108845/Deep-Learning-for-Text-Style-Transfer-A-Survey. Acesso em: 28 out. 2025.",
    "kabashkin2025": "KABASHKIN, Igor; ZERVINA, Olga; MISNEVS, Boriss. AI Narrative Modeling: How Machines' Intelligence Reproduces Archetypal Storytelling. **Information**, v. 16, n. 4, p. 319, 2025. Disponível em: https://doi.org/10.3390/info16040319. Acesso em: 28 out. 2025.",
    "lewis2020": "LEWIS, Patrick et al. Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks. In: ADVANCES IN NEURAL INFORMATION PROCESSING SYSTEMS, 33., 2020. **Proceedings** [...]. NeurIPS 2020, 2020. p. 9459-9474. Disponível em: https://arxiv.org/abs/2005.11401. Acesso em: 1 out. 2026.",
    "lovecraft1926": "LOVECRAFT, H. P. The Outsider. **Weird Tales**, Chicago, v. 7, n. 4, 1926. Domínio público. Texto usado na tradução: The H. P. Lovecraft Archive. Disponível em: https://www.hplovecraft.com/writings/texts/fiction/o.aspx. Acesso em: 9 dez. 2026.",
    "lovecraft1928": "LOVECRAFT, H. P. The Call of Cthulhu. **Weird Tales**, Chicago, v. 11, n. 2, 1928. Domínio público. Edição digital usada na tradução: Project Gutenberg, eBook n. 68283, 2022. Disponível em: https://www.gutenberg.org/ebooks/68283. Acesso em: 9 dez. 2026.",
    "maleki2024": "MALEKI, Mahdi Farrokhi; ZHAO, Richard. **Procedural Content Generation in Games**: A Survey with Insights on Emerging LLM Integration. arXiv preprint arXiv:2410.15644, 2024. Disponível em: https://arxiv.org/abs/2410.15644. Acesso em: 28 out. 2025.",
    "meta2024": "META AI. **Introducing Meta Llama 3**: The most capable openly available LLM to date. 2024a. Disponível em: https://ai.meta.com/blog/meta-llama-3/. Acesso em: 1 out. 2026.",
    "meta2024b": "META AI. **Llama 3.2**: Revolutionizing edge AI and vision with open, customizable models. 25 set. 2024b. Disponível em: https://ai.meta.com/blog/llama-3-2-connect-2024-vision-edge-mobile-devices/. Acesso em: 18 out. 2026.",
    "novikova2025": "NOVIKOVA, Jekaterina et al. Consistency in Language Models: Current Landscape, Challenges, and Future Directions. In: ICML 2025 WORKSHOP ON RELIABLE AND RESPONSIBLE FOUNDATION MODELS, 2., 2025. **Proceedings** [...]. 2025. Disponível em: https://arxiv.org/abs/2505.00268. Acesso em: 28 out. 2025.",
    "ollama2026": "OLLAMA. **Ollama**. 2026. Disponível em: https://ollama.com. Acesso em: 1 out. 2026.",
    "srd2023": "WIZARDS OF THE COAST. **System Reference Document 5.1**. Licenciado sob Creative Commons Attribution 4.0. 2023. Disponível em: https://dnd.wizards.com/resources/systems-reference-document. Acesso em: 1 out. 2026.",
    "unsloth2026": "UNSLOTH AI. **Unsloth**. 2026. Disponível em: https://github.com/unslothai/unsloth. Acesso em: 1 out. 2026.",
    "vogler2007": "VOGLER, Christopher. **The Writer's Journey**: Mythic Structure for Writers. 3. ed. Studio City: Michael Wiese Productions, 2007.",
    "yu2025": "YU, Pengfei et al. **RPGBench**: Evaluating Large Language Models as Role-Playing Game Engines. arXiv preprint arXiv:2502.00595, 2025. Disponível em: https://arxiv.org/abs/2502.00595. Acesso em: 28 out. 2025.",
}


def cite(chaves: str) -> str:
    ks = [k.strip() for k in chaves.split(",")]
    CITADAS.update(ks)
    grupos: dict[str, list[int]] = {}
    for k in ks:
        nome, _, ano = AUTORES[k]
        grupos.setdefault(nome, []).append(ano)
    return "(" + "; ".join(f"{n}, {', '.join(map(str, a))}" for n, a in grupos.items()) + ")"


def citeonline(chave: str) -> str:
    CITADAS.add(chave)
    _, texto, ano = AUTORES[chave]
    return f"{texto} ({ano})"


GLS = {}

# ------------------------------------------------------- texto inline ---
def limpar_math(m: str) -> str:
    m = m.replace("{,}", ",").replace(r"\rightarrow", "→").replace(r"\times", "×").replace(r"\chi^2", "χ²")
    m = re.sub(r"\s*<\s*", " < ", m)
    m = m.replace("-", "−").replace(r"\,", " ")
    return m.strip()


def inline(t: str, refs: dict) -> list[tuple[str, set]]:
    """Converte LaTeX inline em runs [(texto, {'b','i','tt','red'})]."""
    t = re.sub(r"\\citeonline\{([^}]*)\}", lambda m: citeonline(m.group(1)), t)
    t = re.sub(r"\\cite\{([^}]*)\}", lambda m: cite(m.group(1)), t)
    t = re.sub(r"\\gls\{([^}]*)\}", lambda m: GLS[m.group(1)], t)
    def _ref(m):
        if m.group(1) not in refs:  # (uma referência a rótulo inexistente saía como "Tabela ?" no documento)
            raise SystemExit(f"referência a um rótulo que não existe: \\ref{{{m.group(1)}}}")
        return str(refs[m.group(1)])
    t = re.sub(r"\\ref\{([^}]*)\}", _ref, t)
    t = re.sub(r"\$([^$]*)\$", lambda m: limpar_math(m.group(1)), t)
    t = t.replace("``", "“").replace("''", "”").replace("---", "—").replace("--", "–")
    t = t.replace(r"\%", "%").replace(r"\_", "_").replace(r"\&", "&").replace("~", "\u00a0")
    t = t.replace(r"\{", "{").replace(r"\}", "}").replace(r"\ ", " ")
    t = re.sub(r"\\(noindent|centering|footnotesize|small)\b\s*", "", t)
    runs: list[tuple[str, set]] = []

    def walk(s: str, fmt: set) -> None:
        i = 0
        buf = ""
        while i < len(s):
            m = re.match(r"\\(textit|textbf|texttt|emph|pendente)\{", s[i:])
            if m:
                if buf:
                    runs.append((buf, fmt)); buf = ""
                j = i + m.end(); prof = 1; k = j
                while prof:
                    if s[k] == "{": prof += 1
                    elif s[k] == "}": prof -= 1
                    k += 1
                dentro = s[j:k - 1]
                novo = {"textit": "i", "emph": "i", "textbf": "b", "texttt": "tt", "pendente": "red"}[m.group(1)]
                if novo == "red":
                    dentro = "[PENDENTE: " + dentro + "]"
                walk(dentro, fmt | {novo} | ({"b"} if novo == "red" else set()))
                i = k
            else:
                buf += s[i]; i += 1
        if buf:
            runs.append((buf, fmt))

    walk(t, set())
    return [(re.sub(r"\s+", " ", x), f) for x, f in runs if x]


def run(texto: str, fmt=frozenset(), tam=24) -> str:
    rp = FONTE if "tt" not in fmt else '<w:rFonts w:ascii="Courier New" w:hAnsi="Courier New" w:cs="Courier New"/>'
    if "b" in fmt: rp += "<w:b/><w:bCs/>"
    if "i" in fmt: rp += "<w:i/><w:iCs/>"
    if "red" in fmt: rp += '<w:color w:val="C00000"/>'
    rp += f'<w:sz w:val="{tam}"/><w:szCs w:val="{tam}"/>'
    return f'<w:r><w:rPr>{rp}</w:rPr><w:t xml:space="preserve">{escape(texto)}</w:t></w:r>'


def par(runs_xml: str, jc="both", primeira=709, esq=0, keep=False, extra="") -> str:
    ind = f'<w:ind w:left="{esq}" w:firstLine="{primeira}"/>' if (primeira or esq) else ""
    kn = "<w:keepNext/>" if keep else ""
    return f'<w:p><w:pPr>{kn}{ESP}{ind}<w:jc w:val="{jc}"/>{extra}</w:pPr>{runs_xml}</w:p>'


def texto_par(t: str, refs, **kw) -> str:
    tam = kw.pop("tam", 24)
    return par("".join(run(x, f, tam) for x, f in inline(t, refs)), **kw)


def vazio() -> str:
    return f'<w:p><w:pPr>{ESP}</w:pPr></w:p>'


def titulo(t: str, centro=False) -> str:
    return par(run(t, {"b"}), jc="center" if centro else "left", primeira=0, keep=True)


def legenda(tipo: str, n: int, t: str, refs, nova_pagina: bool = False) -> str:
    corpo = run(f"{tipo} {n} – ") + "".join(run(x, f) for x, f in inline(t, refs))
    if not nova_pagina:
        return par(corpo, jc="center", primeira=0, keep=True)
    # continuação de um quadro ou tabela: o título se repete no alto da página seguinte
    return f'<w:p><w:pPr><w:keepNext/><w:pageBreakBefore/>{ESP}<w:jc w:val="center"/></w:pPr>{corpo}</w:p>'


def indicacao(t: str) -> str:
    """'(continua)', '(continuação)' ou '(conclusão)', à direita, logo acima do cabeçalho repetido."""
    return (f'<w:p><w:pPr><w:keepNext/><w:spacing w:before="0" w:after="60" w:line="240" w:lineRule="auto"/>'
            f'<w:jc w:val="right"/></w:pPr>{run(t, frozenset(), 20)}</w:p>')


# ------------------------------------------------- continuação de quadros ---
# Quadro ou tabela que ocupa mais de uma página (anotação 12 da revisão de 09/11/2026): cada página repete o
# número, o título e o cabeçalho, com "(continua)", "(continuação)" ou "(conclusão)", e a fonte vem no fim.
# Os cortes (índice, no corpo da tabela, da primeira linha de cada parte nova) dependem da paginação: paginar()
# gera o .docx com marcadores, pagina com o LibreOffice, lê em que página caiu cada linha e repete até os
# cortes pararem de mudar. O resultado fica em cortes_dos_quadros.json, usado onde o LibreOffice não existe.
CORTES_ARQ = os.path.join(BASE, "cortes_dos_quadros.json")
CORTES: dict = {}       # rótulo -> cortes, do arquivo que está sendo gerado
SONDAS = False          # só em paginar(): marca cada linha e o fim de cada parte que continua
FOLGA_PT = 24           # sobra mínima até a margem inferior no fim de uma parte (o Word pagina um pouco diferente)
_id_marca = [0]


def apelido(rotulo: str) -> str:
    # só letras e dígitos: o LibreOffice codifica os outros sinais no nome do destino ("_" vira "5F")
    return re.sub(r"[^A-Za-z0-9]", "", rotulo)


def marcador(nome: str) -> str:
    _id_marca[0] += 1
    return f'<w:bookmarkStart w:id="{_id_marca[0]}" w:name="{nome}"/><w:bookmarkEnd w:id="{_id_marca[0]}"/>'


def sonda_do_fim(rotulo: str, parte: int) -> str:
    return (f'<w:p><w:pPr><w:spacing w:before="0" w:after="0" w:line="20" w:lineRule="exact"/></w:pPr>'
            f'{marcador(f"Fim{apelido(rotulo)}P{parte}")}</w:p>')


def fonte(t: str, refs) -> str:
    return par("".join(run(x, f, 20) for x, f in inline(t, refs)), jc="center", primeira=0)


# --------------------------------------------------------------- tabelas ---
def tabela(corpo: str, refs, quadro: bool = False, faixa: tuple = (0, None), rotulo: str = "") -> str:
    """faixa: as linhas do corpo desta parte (o cabeçalho vem em todas as partes)."""
    spec = re.search(r"\\begin\{tabular\}\{(.*?)\}\s*\n", corpo).group(1)
    # C{2cm} = coluna de largura fixa com o texto centralizado (\newcolumntype no preâmbulo)
    larguras_cm = [float(x) for x in re.findall(r"[pC]\{([\d.]+)cm\}", spec)]
    ncol = len(re.findall(r"[lcr]|[pC]\{", spec))
    miolo = corpo[corpo.index("\n", corpo.index(r"\begin{tabular}")):corpo.index(r"\end{tabular}")]
    linhas = []
    bloco = 0  # 0 = cabeçalho (até \midrule), 1 = corpo
    for bruto in miolo.split("\\\\"):
        b = bruto.strip()
        if r"\midrule" in b:
            bloco = 1
        b = re.sub(r"\\(toprule|midrule|bottomrule)", "", b).strip()
        if not b:
            continue
        cels = []
        for c in [c.strip() for c in re.split(r"(?<!\\)&", b)]:
            m = re.match(r"\\multicolumn\{(\d+)\}\{[^}]*\}\{(.*)\}$", c)
            cels.append((int(m.group(1)), m.group(2)) if m else (1, c))
        linhas.append((bloco, cels))
    total = 9070
    if larguras_cm:
        soma = sum(larguras_cm)
        w = [int(total * x / soma) for x in larguras_cm]
    else:
        w = [total // ncol] * ncol
    w[-1] = total - sum(w[:-1])
    alinh = ["left" if (x == "l" or x.startswith("p")) else "center" for x in re.findall(r"[pC]\{[^}]*\}|[lcr]", spec)]
    cab = [i for i, (b, _) in enumerate(linhas) if b == 0]
    # quadro ou tabela longa: pode continuar na página seguinte, com o cabeçalho repetido,
    # em vez de saltar inteira e deixar a página anterior em branco
    longa = len(" ".join(miolo.split())) > (1000 if quadro else 3000)  # quadro (texto) parte mais cedo
    out = [f'<w:tbl><w:tblPr><w:tblW w:w="{total}" w:type="dxa"/><w:jc w:val="center"/><w:tblLayout w:type="fixed"/>'
           '<w:tblCellMar><w:left w:w="70" w:type="dxa"/><w:right w:w="70" w:type="dxa"/></w:tblCellMar></w:tblPr><w:tblGrid>'
           + "".join(f'<w:gridCol w:w="{x}"/>' for x in w) + "</w:tblGrid>"]
    do_corpo = [i for i, (b, _) in enumerate(linhas) if b == 1]
    escolhidas = cab + do_corpo[faixa[0]:faixa[1]]
    for pos, i in enumerate(escolhidas):
        b, cels = linhas[i]
        tr = ['<w:tr><w:trPr><w:cantSplit/>' + ('<w:tblHeader/>' if b == 0 else "") + '</w:trPr>']
        col = 0
        for span, c in cels:
            larg = sum(w[col:col + span])
            bordas = ""
            if quadro:
                bordas = "".join(f'<w:{lado} w:val="single" w:sz="4" w:space="0" w:color="000000"/>'
                                 for lado in ("top", "left", "bottom", "right"))
            elif i == 0:
                bordas += '<w:top w:val="single" w:sz="8" w:space="0" w:color="000000"/>'
            if not quadro and i == cab[-1]:
                bordas += '<w:bottom w:val="single" w:sz="4" w:space="0" w:color="000000"/>'
            elif not quadro and i == len(linhas) - 1:
                bordas += '<w:bottom w:val="single" w:sz="8" w:space="0" w:color="000000"/>'
            jc = "center" if b == 0 or span > 1 else alinh[col]
            fmt_runs = "".join(run(x, f | ({"b"} if b == 0 else set()), 20) for x, f in inline(c, refs))
            if SONDAS and b == 1 and col == 0:
                fmt_runs = marcador(f"Sonda{apelido(rotulo)}L{do_corpo.index(i)}") + fmt_runs
            # todas as linhas menos a última "seguram" a seguinte: a tabela não se parte entre duas páginas
            # (na tabela longa, só o cabeçalho segura a primeira linha; o resto pode seguir na página seguinte)
            segura = "<w:keepNext/>" if pos < len(escolhidas) - 1 and (not longa or i <= cab[-1]) else ""
            p = f'<w:p><w:pPr>{segura}<w:spacing w:before="40" w:after="40" w:line="240" w:lineRule="auto"/><w:jc w:val="{jc}"/></w:pPr>{fmt_runs}</w:p>'
            tr.append(f'<w:tc><w:tcPr><w:tcW w:w="{larg}" w:type="dxa"/>' + (f'<w:gridSpan w:val="{span}"/>' if span > 1 else "")
                      + f'<w:tcBorders>{bordas}</w:tcBorders><w:vAlign w:val="center"/></w:tcPr>{p}</w:tc>')
            col += span
        tr.append("</w:tr>")
        out.append("".join(tr))
    out.append("</w:tbl>")
    return "".join(out)


# --------------------------------------------------------------- imagens ---
IMAGENS = []  # (rid, arquivo)


def png_tamanho(caminho):
    with open(caminho, "rb") as f:
        f.read(16)
        return struct.unpack(">II", f.read(8))


def imagem(caminho: str, largura_cm=16.0) -> str:
    n = len(IMAGENS) + 1
    rid = f"rIdImg{n}"
    nome = f"fig{n}.png"
    IMAGENS.append((rid, caminho, nome))
    w, h = png_tamanho(caminho)
    cx = int(largura_cm * 360000)
    cy = int(cx * h / w)
    return (f'<w:p><w:pPr><w:keepNext/><w:spacing w:before="0" w:after="0"/><w:jc w:val="center"/></w:pPr><w:r><w:drawing>'
            f'<wp:inline distT="0" distB="0" distL="0" distR="0"><wp:extent cx="{cx}" cy="{cy}"/><wp:docPr id="{100 + n}" name="Figura {n}"/>'
            '<wp:cNvGraphicFramePr><a:graphicFrameLocks xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" noChangeAspect="1"/></wp:cNvGraphicFramePr>'
            '<a:graphic xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
            f'<pic:pic xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture"><pic:nvPicPr><pic:cNvPr id="{n}" name="{nome}"/><pic:cNvPicPr/></pic:nvPicPr>'
            f'<pic:blipFill><a:blip r:embed="{rid}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
            f'<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr>'
            '</pic:pic></a:graphicData></a:graphic></wp:inline></w:drawing></w:r></w:p>')


# ---------------------------------------------------------------- corpo ---
def converter_corpo(tex: str) -> str:
    # numeração de tabelas e figuras para \ref
    # (rótulos "quad:": quadros, com texto, numerados à parte das tabelas, como pede a ABNT)
    refs = {}
    ntab = nfig = nquad = 0
    for m in re.finditer(r"\\begin\{(table|figure)\}.*?\\label\{([^}]*)\}", tex, re.S):
        if m.group(1) == "table" and m.group(2).startswith("quad:"):
            nquad += 1; refs[m.group(2)] = nquad
        elif m.group(1) == "table":
            ntab += 1; refs[m.group(2)] = ntab
        else:
            nfig += 1; refs[m.group(2)] = nfig
    corpo = tex[tex.index(r"\textual") + len(r"\textual"):tex.index(r"\postextual")]
    corpo = re.sub(r"(?m)^\s*%.*$", "", corpo)
    xml = []
    nsec = nsub = nsubsub = 0
    ntab = nfig = nquad = 0
    # separa ambientes (table/figure) do texto corrido
    partes = re.split(r"(\\begin\{(?:table|figure)\}\[H\].*?\\end\{(?:table|figure)\})", corpo, flags=re.S)
    for parte in partes:
        if parte.startswith(r"\begin{table}"):
            quadro = re.search(r"\\label\{quad:", parte) is not None
            if quadro:
                nquad += 1
            else:
                ntab += 1
            cap = re.search(r"\\caption\{(.*?)\}\s*\n", parte).group(1)
            fon = re.search(r"\\caption\*\{(.*)\}\s*$", parte, re.M).group(1)
            rotulo = re.search(r"\\label\{([^}]*)\}", parte).group(1)
            tipo, num = ("Quadro", nquad) if quadro else ("Tabela", ntab)
            # corte 0: o quadro começa na página seguinte; os outros cortes abrem as continuações
            cortes = [c for c in CORTES.get(rotulo, []) if c > 0]
            limites = [0] + cortes + [None]
            for k in range(len(limites) - 1):
                ini, fim = limites[k], limites[k + 1]
                xml.append(legenda(tipo, num, cap, refs, nova_pagina=k > 0 or 0 in CORTES.get(rotulo, [])))
                if cortes:
                    xml.append(indicacao("(continua)" if k == 0 else "(conclusão)" if fim is None else "(continuação)"))
                xml.append(tabela(parte, refs, quadro, faixa=(ini, fim), rotulo=rotulo))
                if SONDAS and fim is not None:
                    xml.append(sonda_do_fim(rotulo, k))
            xml.append(fonte(fon, refs))
            continue
        if parte.startswith(r"\begin{figure}"):
            nfig += 1
            cap = re.search(r"\\caption\{(.*?)\}\s*\n", parte).group(1)
            fon = re.search(r"\\caption\*\{(.*)\}\s*$", parte, re.M).group(1)
            g = re.search(r"\\includegraphics\[([^]]*)\]\{([^}]*)\}", parte)
            arq = os.path.join(BASE, *g.group(2).split("/"))
            frac = re.search(r"width=([\d.]+)\\textwidth", g.group(1))
            xml += [legenda("Figura", nfig, cap, refs), imagem(arq, 16.0 * float(frac.group(1)) if frac else 16.0),
                    fonte(fon, refs)]
            continue
        for bloco in re.split(r"\n\s*\n", parte):
            b = bloco.strip()
            if not b:
                continue
            m = re.match(r"\\section\{(?:\\textbf\{)?(.*?)\}?\}$", b)
            if m:
                nsec += 1; nsub = nsubsub = 0
                if xml:
                    xml.append(vazio())
                xml.append(titulo(f"{nsec} {m.group(1)}"))
                continue
            m = re.match(r"\\subsection\{(.*)\}$", b)
            if m:
                nsub += 1; nsubsub = 0
                xml.append(titulo(f"{nsec}.{nsub} {m.group(1)}"))
                continue
            m = re.match(r"\\subsubsection\{(.*)\}$", b)
            if m:
                nsubsub += 1
                xml.append(titulo(f"{nsec}.{nsub}.{nsubsub} {m.group(1)}"))
                continue
            xml.append(texto_par(b.replace("\n", " "), refs))
    return "".join(xml), refs


def pos_textual(tex: str, refs) -> str:
    # declaração de uso de IA: depois do apêndice, em página nova (pedido dos autores, 09/12/2026). O texto dela é
    # convertido antes da lista de referências, para que as obras que só ela cita entrem nessa lista.
    decl_xml = []
    if r"DECLARAÇÃO DE USO DE INTELIGÊNCIA ARTIFICIAL" in tex:
        dc = tex[tex.index(r"DECLARAÇÃO DE USO DE INTELIGÊNCIA ARTIFICIAL"):]
        dtit = re.search(r"(DECLARAÇÃO DE USO DE INTELIGÊNCIA ARTIFICIAL[^}]*)\}", dc).group(1)
        dtexto = dc[dc.index("\n", dc.index("% ---")):dc.index(r"\end{document}")]
        dtexto = re.sub(r"(?m)^\s*%.*$", "", dtexto).strip()
        decl_xml = [f'<w:p><w:pPr><w:keepNext/><w:pageBreakBefore/>{ESP}<w:jc w:val="center"/></w:pPr>{run(dtit, {"b"})}</w:p>']
        decl_xml += [texto_par(p_.strip(), refs) for p_ in re.split(r"\n\s*\n", dtexto) if p_.strip()]
    xml = [vazio(), titulo("REFERÊNCIAS")]
    for k in sorted(CITADAS, key=lambda k: REFERENCIAS[k].upper()):
        partes = re.split(r"\*\*(.*?)\*\*", REFERENCIAS[k])
        rs = "".join(run(p, {"b"} if i % 2 else set()) for i, p in enumerate(partes) if p)
        # keepLines: a referência não se divide entre duas páginas (o endereço e o acesso ficam com o resto)
        xml.append(f'<w:p><w:pPr><w:keepLines/><w:spacing w:before="0" w:after="240" w:line="240" w:lineRule="auto"/><w:jc w:val="left"/></w:pPr>{rs}</w:p>')
    xml += [vazio(), titulo("GLOSSÁRIO", centro=True)]
    for nome, desc in sorted(GLOSSARIO, key=lambda x: x[0]):
        rs = run(nome, {"b"}) + run(": ") + "".join(run(x, f) for x, f in inline(desc, refs))
        xml.append(par(rs, primeira=0))
    ap = tex[tex.index(r"APÊNDICE A"):]
    tit = re.search(r"(APÊNDICE A[^}]*)\}", ap).group(1)
    intro = ap[ap.index("\n", ap.index("% ---")) :ap.index(r"\begin{verbatim}")]
    intro = re.sub(r"(?m)^\s*%.*$", "", intro).strip()
    verb = ap[ap.index(r"\begin{verbatim}") + 16:ap.index(r"\end{verbatim}")].strip("\n")
    # o apêndice começa em página nova, e o título, a introdução e os dois exemplos ficam juntos (keepNext em
    # todas as linhas, menos a última): nenhum exemplo se divide entre duas páginas
    xml += [f'<w:p><w:pPr><w:keepNext/><w:pageBreakBefore/>{ESP}<w:jc w:val="center"/></w:pPr>{run(tit, {"b"})}</w:p>',
            texto_par(intro, refs, keep=True)]
    linhas = verb.split("\n")
    for i, linha in enumerate(linhas):
        # (cada exemplo fica inteiro numa página; a quebra, se precisar, cai na linha em branco entre dois exemplos)
        segura = "<w:keepNext/>" if i < len(linhas) - 1 and linha.strip() else ""
        xml.append(f'<w:p><w:pPr>{segura}<w:keepLines/><w:spacing w:before="0" w:after="0" w:line="240" w:lineRule="auto"/><w:ind w:left="709"/></w:pPr>{run(linha.replace(" ", chr(160)), {"tt"}, 20)}</w:p>')
    return "".join(xml + decl_xml)


def resumo(tex: str, refs):
    blocos = re.findall(r"\\begin\{resumoumacoluna\}(.*?)\\end\{resumoumacoluna\}", tex, re.S)
    pt, en = blocos
    pt_txt = pt[:pt.index(r"\vspace")].strip()
    pt_kw = re.search(r"\\textbf\{Palavras-chave\}:\s*(.*)", pt).group(1).strip()
    en_txt = re.search(r"\\textit\{(The rise.*?)\}\s*\n", en, re.S).group(1).strip()
    en_kw = re.search(r"\\textbf\{Keywords\}:\s*\\textit\{(.*?)\}", en).group(1).strip()
    return pt_txt, pt_kw, en_txt, en_kw


# ------------------------------------------------------------------ main ---
def montar_tex() -> str:
    """Junta as partes e troca NUMERODETESTES pelo número de testes que passam agora."""
    # (PYTHONIOENCODING: no Windows, um print de teste com "→" quebraria na saída capturada; ver gm_estilistico/terminal.py)
    inicio = datetime.datetime.now(datetime.timezone.utc)
    saida = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "testes", "-v"], cwd=PROJETO,
                           capture_output=True, text=True, encoding="utf-8", errors="replace",
                           env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    achado = re.search(r"Ran (\d+) tests", saida.stderr)
    # (a última linha do unittest é "OK..." ou "FAILED..."; avisos do Python podem vir depois dela)
    final = next((l for l in reversed(saida.stderr.splitlines()) if l.startswith(("OK", "FAILED"))), "")
    if not achado or not final.startswith("OK"):
        raise SystemExit("os testes do projeto não passaram: o TCC não é gerado com um número falso\n" + saida.stderr[-600:])
    # conta só os testes que RODARAM: os da janela (opcionais) e os que pedem programas ausentes são pulados
    pulados = re.search(r"skipped=(\d+)", final)
    executados = int(achado.group(1)) - (int(pulados.group(1)) if pulados else 0)
    # registro da execução que deu os números do texto (revisão de 10/11/2026: o total precisa corresponder aos
    # testes efetivamente registrados): um teste por linha, com o resultado e o motivo de cada um que foi pulado
    linhas = [l for l in saida.stderr.splitlines() if re.search(r" \.\.\. (ok|skipped .*)$", l)]
    motivos = collections.Counter(re.search(r" \.\.\. skipped '?(.*?)'?$", l).group(1) for l in linhas if " ... skipped" in l)
    if len(linhas) != int(achado.group(1)):
        raise SystemExit(f"o registro tem {len(linhas)} linhas de teste, e o unittest diz {achado.group(1)}")
    with open(os.path.join(PROJETO, "testes", "registro_dos_testes.txt"), "w", encoding="utf-8") as f:
        f.write(f"Registro da execução dos testes que dá os números do TCC\n"
                f"executada em {inicio:%Y-%m-%d %H:%M} UTC, Python {platform.python_version()} ({platform.system()}), "
                f"com: python -m unittest discover -s testes -v\n\n"
                f"testes: {achado.group(1)}\npassaram: {executados}\npulados: {int(achado.group(1)) - executados}\n")
        for motivo, n in motivos.most_common():
            f.write(f"  {n} pulado(s): {motivo}\n")
        f.write(f"resultado: {final}\n\n" + "\n".join(linhas) + "\n")
    pasta = os.path.join(BASE, "partes")
    tex = "".join(open(os.path.join(pasta, nome), encoding="utf-8").read() for nome in sorted(os.listdir(pasta))
                  if nome.endswith(".tex"))
    for marca, valor in (("NUMERODETESTES", executados), ("NUMTOTALTESTES", int(achado.group(1))),
                         ("NUMPULADOS", int(achado.group(1)) - executados)):
        if tex.count(marca) != 1:
            raise SystemExit(f"a marca {marca} deve aparecer uma vez nas partes")
        tex = tex.replace(marca, str(valor))
    open(TEX, "w", encoding="utf-8").write(tex)
    print(f"main.tex montado ({executados} testes passando; {achado.group(1)} no total, os outros pulados)")
    return tex


def para_o_template(tex: str) -> str:
    """
    O roteiro do modelo da Fatec tem 4 RESULTADOS e 5 CONCLUSÃO: a seção do desenvolvimento passa a ser a subseção
    3.1 da metodologia (as subseções dela viram 3.1.1, 3.1.2...) e as chamadas "Seção N" são renumeradas.
    """
    ini = tex.index(r"\section{\textbf{DESENVOLVIMENTO DO PROTÓTIPO}}")
    fim = tex.index(r"\section{", ini + 10)
    dev = tex[ini:fim].replace(r"\section{\textbf{DESENVOLVIMENTO DO PROTÓTIPO}}", r"\subsection{Desenvolvimento do protótipo}", 1)
    dev = dev.replace(r"\subsection{", r"\subsubsection{").replace(r"\subsubsection{Desenvolvimento do protótipo}",
                                                                 r"\subsection{Desenvolvimento do protótipo}", 1)
    tex = tex[:ini] + dev + tex[fim:]

    def nova(n: str) -> str:
        sec, _, sub = n.partition(".")
        if sec == "4":
            return "3.1" + ("." + sub if sub else "")
        if sec in ("5", "6"):
            return str(int(sec) - 1) + ("." + sub if sub else "")
        return n

    tex = re.sub(r"(Seç(?:ão|ões) )(\d+(?:\.\d+)?)(?: a (\d+(?:\.\d+)?))?",
                 lambda m: m.group(1) + nova(m.group(2)) + (f" a {nova(m.group(3))}" if m.group(3) else ""), tex)
    return tex


def _destinos(pdf: str) -> dict:
    """Marcadores exportados como destinos do PDF: nome -> (página, altura do ponto na página, em pt)."""
    from pypdf import PdfReader

    leitor = PdfReader(pdf)
    return {str(nome).lstrip("/"): (leitor.get_destination_page_number(d), float(d.top) if d.top is not None else None)
            for nome, d in leitor.named_destinations.items()}


def _recortar(cortes: dict, destinos: dict, rotulos: list, base_pt: float) -> dict:
    """
    Uma mudança por volta, no primeiro quadro (na ordem do texto) que ainda precisa dela: a parte que passou de uma
    página termina antes da primeira linha que caiu na página seguinte, e a parte que continua sem folga até a
    margem inferior cede a última linha. Os quadros seguintes só são medidos depois que os anteriores param de mudar.
    """
    linhas: dict = {}
    for nome, (pagina, y) in destinos.items():
        m = re.match(r"Sonda(.+)L(\d+)$", nome)
        if m:
            linhas.setdefault(m.group(1), {})[int(m.group(2))] = (pagina, y or 0.0)
    por_apelido = {apelido(r): r for r in rotulos}
    novos = {r: list(c) for r, c in cortes.items()}
    for ap, pos in sorted(linhas.items(), key=lambda kv: (kv[1][0][0], -kv[1][0][1])):
        rotulo, n = por_apelido[ap], max(pos) + 1
        atuais = sorted(cortes.get(rotulo, []))
        limites = [0] + [c for c in atuais if c > 0] + [n]
        for k in range(len(limites) - 1):
            ini, fim = limites[k], limites[k + 1]
            vaza = next((j for j in range(ini + 1, fim) if pos[j][0] != pos[ini][0]), None)
            pagina, y = destinos.get(f"Fim{ap}P{k}", (None, None))
            if vaza is not None and k == 0 and vaza < 3 and 0 not in atuais:
                # só uma ou duas linhas caberiam no pé da página: o quadro começa na página seguinte (corte 0)
                novos[rotulo] = [0]
                return novos
            if vaza is not None:
                troca = vaza
            elif fim < n and (pagina != pos[ini][0] or y is None or y - base_pt < FOLGA_PT) and fim - 1 > ini:
                troca = fim - 1
            else:
                continue
            novos[rotulo] = sorted((set(atuais) - {fim}) | {troca})
            return novos
    return novos


def paginar(tex: str, nome: str) -> dict:
    """Os cortes de cada quadro ou tabela que passa de uma página, na paginação do LibreOffice."""
    global CORTES, SONDAS
    exe = shutil.which("soffice") or shutil.which("libreoffice")
    pasta = tempfile.mkdtemp(prefix="tcc_paginas_")
    docx = os.path.join(pasta, nome)
    rotulos = re.findall(r"\\label\{([^}]*)\}", tex)
    cortes: dict = {}
    try:
        for _ in range(80):
            CORTES, SONDAS = cortes, True
            with contextlib.redirect_stdout(io.StringIO()):
                gerar(tex, docx)
            with zipfile.ZipFile(docx) as z:
                base_pt = int(re.search(r'<w:pgMar [^>]*w:bottom="(\d+)"', z.read("word/document.xml").decode()).group(1)) / 20
            subprocess.run([exe, "--headless", "--convert-to", 'pdf:writer_pdf_Export:{"ExportBookmarksToPDFDestination":'
                            '{"type":"boolean","value":"true"}}', "--outdir", pasta, docx], check=True, capture_output=True)
            novos = _recortar(cortes, _destinos(os.path.splitext(docx)[0] + ".pdf"), rotulos, base_pt)
            if novos == cortes:
                return cortes
            cortes = novos
        raise SystemExit("a paginação dos quadros não se estabilizou")
    finally:
        CORTES, SONDAS = {}, False
        shutil.rmtree(pasta, ignore_errors=True)


def main():
    global CORTES
    tex = montar_tex()
    salvos = json.load(open(CORTES_ARQ, encoding="utf-8")) if os.path.exists(CORTES_ARQ) else {}
    try:
        import pypdf  # noqa: F401
        mede = bool(shutil.which("soffice") or shutil.which("libreoffice"))
    except ImportError:
        mede = False
    gerador = open(os.path.abspath(__file__), encoding="utf-8").read()
    for t, saida in ((tex, SAIDA), (para_o_template(tex), SAIDA_TEMPLATE)):
        nome = os.path.basename(saida)
        impressao = hashlib.sha256((t + gerador).encode("utf-8")).hexdigest()[:16]
        if mede:
            salvos[nome] = {"texto": impressao, "cortes": paginar(t, nome)}
        elif salvos.get(nome, {}).get("texto") != impressao:
            print(f"[aviso] {nome}: sem o LibreOffice e o pypdf, os cortes dos quadros que continuam na página seguinte "
                  "vêm de cortes_dos_quadros.json, medidos para outro texto; confira essas páginas")
        CORTES = salvos.get(nome, {}).get("cortes", {})
        gerar(t, saida)
        print("   continuações:", CORTES or "nenhuma")
    CORTES = {}
    if mede:
        with open(CORTES_ARQ, "w", encoding="utf-8") as f:
            json.dump(salvos, f, ensure_ascii=False, indent=2)


def gerar(tex: str, saida: str):
    global GLOSSARIO
    IMAGENS.clear(); CITADAS.clear()
    trabalho = tempfile.mkdtemp(prefix="tcc_")
    T, OUT = os.path.join(trabalho, "modelo"), os.path.join(trabalho, "out")
    with zipfile.ZipFile(MODELO) as z:
        z.extractall(T)
    GLOSSARIO = []
    for m in re.finditer(r"\\newglossaryentry\{(\w+)\}\{name=\{([^}]*)\}, description=\{(.*)\}\}\s*$", tex, re.M):
        GLS[m.group(1)] = m.group(2)
        GLOSSARIO.append((m.group(2), m.group(3)))
    corpo, refs = converter_corpo(tex)
    pos = pos_textual(tex, refs)
    pt_txt, pt_kw, en_txt, en_kw = resumo(tex, refs)

    shutil.copytree(T, OUT)
    d = open(os.path.join(OUT, "word/document.xml"), encoding="utf-8").read()
    ini = d.index("<w:body>") + len("<w:body>")
    sect = d[d.rindex("<w:sectPr"):d.index("</w:body>")]
    paras = re.findall(r"<w:p[ >].*?</w:p>|<w:tbl>.*?</w:tbl>", d[ini:d.rindex("<w:sectPr")], flags=re.S)
    frente = paras[:21]
    # título
    frente[0] = par(run("MODELAGEM DE NARRATIVAS DE RPG COM IA GENERATIVA BASEADA EM ESTILO LITERÁRIO", {"b"}), jc="center", primeira=0)
    # autores: mantém as notas de rodapé 1 (discentes) e 2 (orientador)
    nota1 = re.search(r"<w:r[^>]*>(?:(?!<w:r[ >]).)*?<w:fldChar w:fldCharType=\"begin\"/>.*", frente[3], re.S)
    ref1 = '<w:r><w:rPr><w:rStyle w:val="Refdenotaderodap"/>' + FONTE + '<w:sz w:val="24"/><w:szCs w:val="24"/></w:rPr><w:footnoteReference w:id="1"/></w:r>'
    sup1 = '<w:r><w:rPr>' + FONTE + '<w:vertAlign w:val="superscript"/><w:sz w:val="24"/><w:szCs w:val="24"/></w:rPr><w:t>1</w:t></w:r>'
    ref2 = '<w:r><w:rPr><w:rStyle w:val="Refdenotaderodap"/>' + FONTE + '<w:sz w:val="24"/><w:szCs w:val="24"/></w:rPr><w:footnoteReference w:id="2"/></w:r>'
    aut = lambda nome, r: f'<w:p><w:pPr><w:spacing w:after="0" w:line="240" w:lineRule="auto"/><w:jc w:val="right"/></w:pPr>{run(nome)}{r}</w:p>'
    frente[3] = aut("Erick dos Santos Cantagallo", ref1)
    frente[4] = aut("Vinicius Henrique Vieira", sup1)
    frente[5] = ""
    frente[6] = aut("Prof. Esp. David Cristiano da Silva", ref2)
    ind = '<w:ind w:left="567" w:right="567"/>'
    frente[11] = f'<w:p><w:pPr>{ESP}{ind}<w:jc w:val="both"/></w:pPr>' + "".join(run(x, f) for x, f in inline(pt_txt.replace("\n", " "), refs)) + "</w:p>"
    frente[13] = f'<w:p><w:pPr>{ESP}{ind}<w:jc w:val="both"/></w:pPr>{run("Palavras-chave:", {"b"})}{run(" " + pt_kw)}</w:p>'
    frente[17] = f'<w:p><w:pPr>{ESP}{ind}<w:jc w:val="both"/></w:pPr>' + "".join(run(x, f | {"i"}) for x, f in inline(en_txt.replace("\n", " "), refs)) + "</w:p>"
    frente[19] = f'<w:p><w:pPr>{ESP}{ind}<w:jc w:val="both"/></w:pPr>{run("Keywords:", {"b"})}{run(" " + en_kw, {"i"})}</w:p>'
    novo = d[:ini] + "".join(frente) + corpo + pos + sect + "</w:body></w:document>"
    # sem os comentários do modelo
    novo = re.sub(r"<w:commentRange(Start|End) w:id=\"\d+\"/>", "", novo)
    novo = re.sub(r"<w:r(?: [^>]*)?><w:rPr><w:rStyle w:val=\"Refdecomentrio\"/>[^<]*(?:<[^/][^>]*/>)*</w:rPr><w:commentReference w:id=\"\d+\"/></w:r>", "", novo)
    novo = re.sub(r"<w:r(?: [^>]*)?>(?:<w:rPr>(?:(?!</w:rPr>).)*</w:rPr>)?<w:commentReference w:id=\"\d+\"/></w:r>", "", novo, flags=re.S)
    open(os.path.join(OUT, "word/document.xml"), "w", encoding="utf-8").write(novo)

    # notas de rodapé dos autores
    fn = open(os.path.join(OUT, "word/footnotes.xml"), encoding="utf-8").read()
    def nota(i, texto):
        return (f'<w:footnote w:id="{i}"><w:p><w:pPr><w:pStyle w:val="Textodenotaderodap"/><w:jc w:val="both"/></w:pPr>'
                f'<w:r><w:rPr><w:rStyle w:val="Refdenotaderodap"/>{FONTE}<w:sz w:val="20"/></w:rPr><w:footnoteRef/></w:r>'
                f'{run(" " + texto, set(), 20)}</w:p></w:footnote>')
    fn = re.sub(r'<w:footnote w:id="1">.*?</w:footnote>', nota(1, "Discentes – Curso Superior de Tecnologia em Ciência de Dados – Faculdade de Tecnologia de Ourinhos – Fatec Ourinhos – {erick.cantagallo, vinicius.vieira13}@fatec.sp.gov.br"), fn, flags=re.S)
    fn = re.sub(r'<w:footnote w:id="2">.*?</w:footnote>', nota(2, "Professor Orientador – Curso Superior de Tecnologia em Ciência de Dados – Faculdade de Tecnologia de Ourinhos – Fatec Ourinhos – david.silva151@fatec.sp.gov.br"), fn, flags=re.S)
    fn = re.sub(r'<w:footnote w:id="[34]">.*?</w:footnote>', "", fn, flags=re.S)
    open(os.path.join(OUT, "word/footnotes.xml"), "w", encoding="utf-8").write(fn)

    # relações: tira comentários, hyperlinks e a imagem de exemplo; põe as figuras
    rel_p = os.path.join(OUT, "word/_rels/document.xml.rels")
    rel = open(rel_p, encoding="utf-8").read()
    rel = re.sub(r'<Relationship [^>]*(comments|commentsExtended|commentsIds|commentsExtensible|people|hyperlink|image1\.jpeg)[^>]*/>', "", rel)
    os.makedirs(os.path.join(OUT, "word/media"), exist_ok=True)
    for rid, arq, nome in IMAGENS:
        shutil.copy(arq, os.path.join(OUT, "word/media", nome))
        rel = rel.replace("</Relationships>", f'<Relationship Id="{rid}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="media/{nome}"/></Relationships>')
    open(rel_p, "w", encoding="utf-8").write(rel)
    for f in ("comments.xml", "commentsExtended.xml", "commentsIds.xml", "commentsExtensible.xml", "people.xml", "media/image1.jpeg"):
        p = os.path.join(OUT, "word", f)
        if os.path.exists(p):
            os.remove(p)
    ct_p = os.path.join(OUT, "[Content_Types].xml")
    ct = open(ct_p, encoding="utf-8").read()
    ct = re.sub(r'<Override PartName="/word/(comments|commentsExtended|commentsIds|commentsExtensible|people)\.xml"[^>]*/>', "", ct)
    open(ct_p, "w", encoding="utf-8").write(ct)
    core_p = os.path.join(OUT, "docProps/core.xml")
    core = open(core_p, encoding="utf-8").read()
    core = re.sub(r"<dc:title>.*?</dc:title>|<dc:title/>", "", core)
    core = core.replace("</cp:coreProperties>", "<dc:title>Modelagem de Narrativas de RPG com IA Generativa Baseada em Estilo Literário</dc:title></cp:coreProperties>")
    # o modelo da faculdade vem com o nome de quem o criou nos metadados: o documento é dos autores
    autores = "Erick dos Santos Cantagallo; Vinicius Henrique Vieira"
    core = re.sub(r"<dc:creator>.*?</dc:creator>", f"<dc:creator>{autores}</dc:creator>", core)
    core = re.sub(r"<cp:lastModifiedBy>.*?</cp:lastModifiedBy>", f"<cp:lastModifiedBy>{autores}</cp:lastModifiedBy>", core)
    open(core_p, "w", encoding="utf-8").write(core)

    if os.path.exists(saida):
        os.remove(saida)
    with zipfile.ZipFile(saida, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(os.path.join(OUT, "[Content_Types].xml"), "[Content_Types].xml")  # precisa ser o primeiro
        for raiz in ("_rels", "docProps", "word", "customXml"):
            for pasta, _, arquivos in os.walk(os.path.join(OUT, raiz)):
                for nome in sorted(arquivos):
                    caminho = os.path.join(pasta, nome)
                    z.write(caminho, os.path.relpath(caminho, OUT).replace(os.sep, "/"))
    shutil.rmtree(trabalho, ignore_errors=True)
    faltando = set(AUTORES) - CITADAS
    print("ok", saida, "| tabelas/figuras:", refs, "| não citadas:", faltando)


if __name__ == "__main__":
    for _fluxo in (sys.stdout, sys.stderr):  # saída em UTF-8 mesmo capturada (ver gm_estilistico/terminal.py)
        try:
            _fluxo.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError, OSError):
            pass
    main()
