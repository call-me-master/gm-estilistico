"""
A página que os jogadores abrem no navegador para entrar na mesa (ver servidor_mesa.py)
=======================================================================================
Um arquivo só, sem nada de fora (funciona numa rede sem internet): HTML, estilo e script juntos, guardados
aqui como texto para irem junto no .exe.

- Tudo o que vem dos jogadores e do modelo é escrito com textContent (nunca como HTML).
- Nenhum atributo style no HTML: a política de conteúdo do servidor só aceita o <style> e o <script> desta
  página (pelo resumo SHA-256), e as cores do estilo chegam por /api/sala e entram como variáveis de CSS.
- Pensada primeiro para a tela do celular; em telas largas a ficha fica ao lado da história.
"""

PAGINA = r"""<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="theme-color" content="#16131c">
<title>Call Me Master — mesa</title>
<link rel="icon" href="data:,">
<style>
:root {
  --fundo: #16131c; --painel: #201b29; --painel-alto: #2c2538; --borda: #3b3348; --texto: #e9dcc3;
  --fraco: #9a8fa3; --destaque: #6a4fb0; --sobre-destaque: #f3ecff; --acento: #a892ec; --frio: #6f9a82;
  --ouro: #d9a93a; --erro: #c96b5a; --vida: #b0463c; --segundo: #6f9a82;
  --serif: Georgia, Cambria, "Palatino Linotype", "DejaVu Serif", "Times New Roman", serif;
  --sans: "Segoe UI", Roboto, Verdana, "DejaVu Sans", Helvetica, Arial, sans-serif;
  --mono: Consolas, "Cascadia Mono", "DejaVu Sans Mono", Menlo, "Courier New", monospace;
  --narracao: var(--serif); --titulos: var(--serif);
}
* { box-sizing: border-box; }
[hidden] { display: none !important; }
html, body { height: 100%; }
body { margin: 0; background: var(--fundo); color: var(--texto); font-family: var(--mono); font-size: 15px;
  line-height: 1.45; -webkit-text-size-adjust: 100%; overflow: hidden; }
#app { display: flex; flex-direction: column; height: 100vh; height: 100dvh; }
h1, h2, h3 { font-family: var(--titulos); margin: 0; font-weight: 700; }
h1 { font-size: 22px; } h2 { font-size: 19px; } h3 { font-size: 12px; letter-spacing: .08em; color: var(--ouro); }
p { margin: 0; }
.fraco { color: var(--fraco); }
.erro { color: var(--erro); }

/* ---- topo ---- */
#topo { display: flex; align-items: center; gap: 12px; padding: 8px 14px; background: var(--painel);
  border-bottom: 1px solid var(--borda); padding-top: calc(8px + env(safe-area-inset-top)); }
.marca { font-family: var(--titulos); font-weight: 700; font-size: 16px; white-space: nowrap; }
.marca small { display: block; font-family: var(--mono); font-weight: 400; font-size: 11px; color: var(--ouro); }
#cena { flex: 1; min-width: 0; text-align: right; }
#local { font-family: var(--titulos); font-weight: 700; font-size: 15px; white-space: nowrap; overflow: hidden;
  text-overflow: ellipsis; }
#etapa { font-size: 11px; color: var(--ouro); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
#trilha { display: flex; gap: 4px; padding: 6px 14px; background: var(--painel); border-bottom: 1px solid var(--borda); }
#trilha i { flex: 1; height: 4px; border-radius: 2px; background: var(--borda); }
#trilha i.feita { background: var(--ouro); }
#trilha i.atual { background: var(--acento); }
#faixa-vez { padding: 7px 14px; font-size: 13px; background: var(--painel-alto); border-bottom: 1px solid var(--borda);
  color: var(--fraco); }
#faixa-vez.minha { background: var(--destaque); color: var(--sobre-destaque); font-weight: 700; }
#faixa-vez.escrevendo::after { content: "..."; display: inline-block; overflow: hidden; vertical-align: bottom;
  width: 0; animation: pontos 1.2s steps(4, end) infinite; }
@keyframes pontos { to { width: 1.4em; } }
#aviso { padding: 7px 14px; font-size: 13px; background: var(--erro); color: #1a0d0a; }

/* ---- corpo ---- */
#corpo { flex: 1; min-height: 0; display: flex; position: relative; }
#miolo { flex: 1; min-width: 0; overflow-y: auto; padding: 14px; -webkit-overflow-scrolling: touch; }
.coluna { max-width: 760px; margin: 0 auto; }
.cartao { background: var(--painel); border: 1px solid var(--borda); padding: 14px; margin-bottom: 12px; }
.cartao > * + * { margin-top: 10px; }
label { display: block; font-size: 12px; color: var(--fraco); }
input, textarea { display: block; width: 100%; margin-top: 4px; padding: 9px 10px; background: var(--fundo);
  color: var(--texto); border: 1px solid var(--borda); border-radius: 0; font: 16px var(--serif); }
input:focus, textarea:focus, button:focus-visible { outline: 2px solid var(--ouro); outline-offset: 1px; }
textarea { resize: none; }
.botao { font: 14px var(--mono); padding: 9px 14px; background: var(--painel); color: var(--texto);
  border: 1px solid var(--borda); border-radius: 0; cursor: pointer; white-space: nowrap; touch-action: manipulation; }
.botao:hover:not(:disabled) { background: var(--painel-alto); }
.botao.principal { background: var(--destaque); color: var(--sobre-destaque); border-color: var(--destaque); font-weight: 700; }
.botao.ligado { border-color: var(--ouro); color: var(--ouro); background: var(--painel-alto); }
.botao:disabled { opacity: .45; cursor: default; }
.fila { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
.fila.direita { justify-content: flex-end; }

/* ---- criação de personagem ---- */
.atributo { display: grid; grid-template-columns: 1fr 40px 62px 40px; gap: 6px; align-items: center; margin-top: 6px; }
.atributo .nome small { display: block; color: var(--fraco); font-size: 11px; }
.atributo .valor { text-align: center; font-weight: 700; }
.atributo .botao { padding: 7px 0; }
.itens { display: grid; grid-template-columns: 1fr 1fr; gap: 6px; }
.itens .botao { text-align: left; white-space: normal; font-size: 13px; }
.pontos { font-weight: 700; }
.pontos.sobra { color: var(--ouro); }

/* ---- registro da história ---- */
#registro > * { margin: 0 0 12px; animation: surgir .25s ease-out; }
@keyframes surgir { from { opacity: 0; transform: translateY(4px); } to { opacity: 1; transform: none; } }
@media (prefers-reduced-motion: reduce) { #registro > * { animation: none; } #faixa-vez.escrevendo::after { animation: none; width: auto; } }
.narr { font-family: var(--narracao); font-size: 17px; line-height: 1.6; }
.titulo { color: var(--acento); margin-top: 6px; }
.prel-titulo { color: var(--ouro); font-family: var(--narracao); font-size: 18px; margin-top: 6px; }
.prel { font-family: var(--narracao); font-size: 16px; line-height: 1.6; font-style: italic; color: var(--fraco); }
.acao { font-family: var(--narracao); font-size: 16px; font-weight: 700; color: var(--acento); }
.acao.minha { color: var(--texto); border-left: 3px solid var(--acento); padding-left: 8px; }
.dado { color: var(--ouro); font-size: 13px; }
.sis, .regra { color: var(--fraco); font-size: 12px; }
.vez { color: var(--fraco); font-size: 11px; text-align: center; letter-spacing: .08em; text-transform: uppercase;
  border-top: 1px solid var(--borda); padding-top: 8px; }
.mud { font-size: 13px; color: var(--frio); }
.mud .bom { color: var(--frio); font-weight: 700; } .mud .ruim { color: var(--erro); font-weight: 700; }
.mud .marco { color: var(--ouro); font-weight: 700; } .mud .neutro { color: var(--texto); }
.mud .motivo { color: var(--fraco); font-size: 12px; }
.conversa { font-family: var(--sans); font-size: 14px; background: var(--painel); border-left: 3px solid var(--frio);
  padding: 6px 10px; }
.conversa b { color: var(--frio); }
.fim { color: var(--acento); font-family: var(--titulos); font-size: 17px; font-weight: 700; }
.lista-da-mesa p { padding: 6px 0; border-top: 1px solid var(--borda); }
.lista-da-mesa p:first-child { border-top: 0; }

/* ---- ficha ---- */
#ficha { width: 300px; overflow-y: auto; padding: 14px; background: var(--painel); border-left: 1px solid var(--borda); }
#ficha > * + * { margin-top: 10px; }
#ficha .nome { font-family: var(--titulos); font-size: 20px; font-weight: 700; color: var(--acento); }
.barra { height: 10px; background: var(--fundo); border: 1px solid var(--borda); margin-top: 3px; }
.barra i { display: block; height: 100%; background: var(--vida); }
.barra.san i { background: var(--segundo); }
.barra.rep { position: relative; height: 6px; }
.barra.rep i { position: absolute; top: -4px; width: 4px; height: 12px; background: var(--ouro); margin-left: -2px; }
.medida { display: flex; justify-content: space-between; font-size: 12px; }
.attrs { display: grid; grid-template-columns: repeat(3, 1fr); gap: 6px; }
.attrs div { border: 1px solid var(--borda); padding: 5px 4px; text-align: center; font-size: 12px; }
.attrs b { display: block; font-size: 16px; }
.attrs.linhas { grid-template-columns: 1fr; }
.attrs.linhas div { display: flex; justify-content: space-between; align-items: center; text-align: left; padding: 4px 8px; }
.attrs.linhas b { display: inline; }
#ficha ul { list-style: none; margin: 4px 0 0; padding: 0; font-size: 13px; }
#ficha li { padding: 2px 0 2px 12px; position: relative; }
#ficha li::before { content: "•"; position: absolute; left: 0; color: var(--ouro); }
.colega { border-top: 1px solid var(--borda); padding-top: 6px; font-size: 13px; }
.colega.da-vez b { color: var(--acento); }
.colega.fora { opacity: .55; }

/* ---- rodapé ---- */
#rodape { padding: 8px 14px; background: var(--painel); border-top: 1px solid var(--borda);
  padding-bottom: calc(8px + env(safe-area-inset-bottom)); }
#rodape .linha { display: flex; gap: 8px; align-items: flex-end; max-width: 1080px; margin: 0 auto; }
#rodape .linha + .linha { margin-top: 6px; }
#rodape textarea, #rodape input { margin-top: 0; flex: 1; min-width: 0; }
#rodape .fina input { font-size: 14px; font-family: var(--sans); padding: 7px 10px; }
#rodape .fina .botao { padding: 7px 10px; font-size: 13px; }
#rodape .legenda { max-width: 1080px; margin: 0 auto 3px; font-size: 11px; color: var(--fraco); }
#rodape .legenda.da-conversa { margin-top: 8px; color: var(--frio); }
#rodape #conversa { border-color: var(--frio); }
#acao { max-height: 120px; }

@media (max-width: 899px) {
  #ficha { position: absolute; top: 0; right: 0; bottom: 0; width: min(88vw, 320px); z-index: 5;
    box-shadow: -12px 0 24px rgba(0, 0, 0, .5); }
  body:not(.ficha-aberta) #ficha { display: none; }
}
@media (min-width: 900px) { #b-ficha { display: none; } }
@media (max-width: 380px) { body { font-size: 14px; } .itens { grid-template-columns: 1fr; } .marca small { display: none; } }
</style>
</head>
<body>
<div id="app">
  <header id="topo">
    <div class="marca"><span id="jogo">Call Me Master</span><small id="estilo">mesa</small></div>
    <div id="cena" hidden><div id="local"></div><div id="etapa"></div></div>
    <button id="b-ficha" class="botao" type="button" hidden aria-expanded="false" aria-controls="ficha">Ficha</button>
  </header>
  <div id="trilha" hidden aria-hidden="true"></div>
  <div id="faixa-vez" hidden role="status" aria-live="polite"></div>
  <div id="aviso" hidden role="alert"></div>

  <div id="corpo">
    <main id="miolo">
      <div class="coluna">
        <section id="tela-entrar" class="cartao" hidden>
          <h1>Entrar na mesa</h1>
          <p class="fraco">O anfitrião vê o código da mesa na tela do jogo. Peça a ele.</p>
          <label for="codigo">Código da mesa
            <input id="codigo" autocomplete="off" autocapitalize="characters" spellcheck="false" maxlength="8">
          </label>
          <label for="nome">Seu nome (como a mesa vai ver você)
            <input id="nome" autocomplete="nickname" maxlength="24">
          </label>
          <p id="erro-entrar" class="erro" role="alert"></p>
          <div class="fila direita"><button id="b-entrar" class="botao principal" type="button">Entrar</button></div>
        </section>

        <section id="tela-personagem" hidden>
          <div id="livres" class="cartao" hidden></div>
          <div id="formulario" class="cartao" hidden></div>
          <div id="sem-vaga" class="cartao" hidden>
            <h2>Mesa cheia</h2>
            <p class="fraco">Não há vaga para outro personagem agora. Você pode acompanhar a história e conversar com a mesa.</p>
          </div>
          <div class="fila direita">
            <button id="b-assistir" class="botao" type="button">Só assistir</button>
            <button id="b-sair" class="botao" type="button">Sair da mesa</button>
          </div>
        </section>

        <section id="tela-jogo" hidden>
          <div id="espera" class="cartao" hidden></div>
          <div id="registro" aria-live="polite" aria-relevant="additions"></div>
        </section>
      </div>
    </main>
    <aside id="ficha" hidden aria-label="Ficha do personagem"></aside>
  </div>

  <footer id="rodape" hidden>
    <div id="bloco-acao">
      <p class="legenda">Ação do seu personagem — vai para o Mestre, que narra o resultado</p>
      <div class="linha" id="linha-acao">
        <textarea id="acao" rows="1" maxlength="400" placeholder="O que o seu personagem faz?" aria-label="Ação do personagem"></textarea>
        <button id="b-passar" class="botao" type="button">Passar</button>
        <button id="b-agir" class="botao principal" type="button">Agir</button>
      </div>
    </div>
    <p class="legenda da-conversa">Conversa da mesa — fora do personagem: todos leem, o Mestre não</p>
    <div class="linha fina">
      <input id="conversa" maxlength="300" placeholder="Fale com os outros jogadores" aria-label="Conversa da mesa">
      <button id="b-falar" class="botao" type="button">Falar</button>
    </div>
  </footer>
</div>
<script>
(function () {
"use strict";

const $ = (id) => document.getElementById(id);
function el(tag, classe, texto) {
  const no = document.createElement(tag);
  if (classe) no.className = classe;
  if (texto !== undefined && texto !== null) no.textContent = String(texto);
  return no;
}
function limpar(no) { while (no.firstChild) no.removeChild(no.firstChild); }
function botao(texto, classe, aoClicar) {
  const b = el("button", "botao" + (classe ? " " + classe : ""), texto);
  b.type = "button";
  b.addEventListener("click", aoClicar);
  return b;
}

let sessao = { token: null, som: true };
let cursor = 0, quadro = null, eu = null, livres = [], regras = null, rascunho = null, conferido = null;
let assistindo = false, falhas = 0, escutando = false, eraMinhaVez = false, audio = null, relogio = null;
let limites = { acao: 400, conversa: 300, nome: 24 };
const largo = window.matchMedia("(min-width: 900px)");
const TITULO = document.title;

/* ------------------------------------------------------------ sessão --- */
function guardar() { try { localStorage.setItem("mesa", JSON.stringify(sessao)); } catch (e) { /* sem armazenamento */ } }
function recuperar() {
  try {
    const s = JSON.parse(localStorage.getItem("mesa") || "null");
    if (s && typeof s === "object") sessao = { token: typeof s.token === "string" ? s.token : null, som: s.som !== false };
  } catch (e) { /* sem armazenamento */ }
}
function esquecer() { sessao.token = null; guardar(); cursor = 0; quadro = eu = null; livres = []; assistindo = false; }

async function api(rota, corpo) {
  const opcoes = { method: corpo === undefined ? "GET" : "POST", headers: {}, cache: "no-store" };
  if (sessao.token) opcoes.headers["X-Mesa"] = sessao.token;
  if (corpo !== undefined) { opcoes.headers["Content-Type"] = "application/json"; opcoes.body = JSON.stringify(corpo); }
  const resposta = await fetch(rota, opcoes);
  let dados = {};
  try { dados = await resposta.json(); } catch (e) { /* resposta sem JSON */ }
  if (!resposta.ok) {
    const erro = new Error(dados.erro || "o jogo do anfitrião não respondeu");
    erro.status = resposta.status;
    throw erro;
  }
  return dados;
}
const dormir = (ms) => new Promise((ok) => setTimeout(ok, ms));

function avisar(texto, ms) {
  const a = $("aviso");
  clearTimeout(relogio);
  a.textContent = texto || "";
  a.hidden = !texto;
  if (texto && ms) relogio = setTimeout(() => { a.hidden = true; }, ms);
}

/* ------------------------------------------------------- tema e sala --- */
function aplicarSala(sala) {
  if (sala.limites) limites = sala.limites;
  $("jogo").textContent = sala.jogo || "Call Me Master";
  $("estilo").textContent = sala.nome_do_estilo ? "mesa · " + sala.nome_do_estilo : "mesa";
  $("acao").maxLength = limites.acao;
  $("conversa").maxLength = limites.conversa;
  $("nome").maxLength = limites.nome;
  const t = sala.tema || {};
  const raiz = document.documentElement.style;
  const cores = { fundo: "--fundo", painel: "--painel", painel_alto: "--painel-alto", borda: "--borda", texto: "--texto",
    fraco: "--fraco", destaque: "--destaque", sobre_destaque: "--sobre-destaque", acento: "--acento", frio: "--frio",
    ouro: "--ouro", erro: "--erro", vida: "--vida", segundo: "--segundo" };
  for (const chave in cores) {
    if (typeof t[chave] === "string" && /^#[0-9a-fA-F]{6}$/.test(t[chave])) raiz.setProperty(cores[chave], t[chave]);
  }
  raiz.setProperty("--narracao", t.narracao === "sans" ? "var(--sans)" : "var(--serif)");
  raiz.setProperty("--titulos", t.titulos === "mono" ? "var(--mono)" : "var(--serif)");
  const meta = document.querySelector('meta[name="theme-color"]');
  if (meta && typeof t.painel === "string" && /^#[0-9a-fA-F]{6}$/.test(t.painel)) meta.setAttribute("content", t.painel);
}

/* -------------------------------------------------------------- som --- */
function prepararSom() {
  if (audio) return;
  const Contexto = window.AudioContext || window.webkitAudioContext;
  if (Contexto) { try { audio = new Contexto(); } catch (e) { audio = null; } }
}
function tocar(frequencia, duracao) {
  if (!audio || !sessao.som) return;
  try {
    const agora = audio.currentTime, osc = audio.createOscillator(), ganho = audio.createGain();
    osc.type = "sine";
    osc.frequency.value = frequencia;
    ganho.gain.setValueAtTime(0.0001, agora);
    ganho.gain.exponentialRampToValueAtTime(0.12, agora + 0.02);
    ganho.gain.exponentialRampToValueAtTime(0.0001, agora + duracao);
    osc.connect(ganho);
    ganho.connect(audio.destination);
    osc.start(agora);
    osc.stop(agora + duracao + 0.05);
  } catch (e) { /* sem som */ }
}
function avisarMinhaVez() {
  tocar(660, 0.25);
  setTimeout(() => tocar(880, 0.35), 180);
  if (navigator.vibrate) { try { navigator.vibrate([120, 80, 120]); } catch (e) { /* sem vibração */ } }
}

/* ---------------------------------------------------------- entrada --- */
async function entrar() {
  prepararSom();
  const codigo = $("codigo").value.trim().toUpperCase(), nome = $("nome").value.trim();
  $("erro-entrar").textContent = "";
  if (!codigo) { $("erro-entrar").textContent = "Digite o código da mesa."; return; }
  if (nome.length < 2) { $("erro-entrar").textContent = "Diga o seu nome (pelo menos 2 letras)."; return; }
  $("b-entrar").disabled = true;
  try {
    const r = await api("/api/entrar", { codigo: codigo, nome: nome });
    sessao.token = r.token;
    guardar();
    limpar($("registro"));
    cursor = 0;
    escutar();
  } catch (e) {
    $("erro-entrar").textContent = e.message.charAt(0).toUpperCase() + e.message.slice(1) + ".";
  } finally {
    $("b-entrar").disabled = false;
  }
}

async function sair() {
  try { await api("/api/sair", {}); } catch (e) { /* já estava fora */ }
  esquecer();
  limpar($("registro"));
  atualizar();
}

/* ------------------------------------------------- pedido de novidades --- */
async function escutar() {
  if (escutando) return;
  escutando = true;
  while (sessao.token) {
    try {
      const r = await api("/api/estado?desde=" + cursor + "&espera=25");
      if (falhas) avisar("");
      falhas = 0;
      receber(r);
    } catch (e) {
      if (e.status === 401) {
        esquecer();
        limpar($("registro"));
        $("erro-entrar").textContent = "Sua sessão acabou. Entre de novo com o código da mesa.";
        break;
      }
      falhas += 1;
      avisar("Sem contato com o jogo do anfitrião. Tentando de novo…");
      await dormir(Math.min(8000, 800 * falhas));
    }
  }
  escutando = false;
  atualizar();
}

function receber(r) {
  if (r.reiniciar) { limpar($("registro")); }
  quadro = r.quadro;
  eu = r.eu;
  livres = r.livres || [];
  const registro = $("registro"), miolo = $("miolo");
  const noFim = miolo.scrollHeight - miolo.scrollTop - miolo.clientHeight < 120;
  for (const evento of r.eventos || []) desenharEvento(evento, registro);
  while (registro.childElementCount > 500) registro.removeChild(registro.firstElementChild);
  cursor = r.n;
  atualizar();
  if (noFim && (r.eventos || []).length) miolo.scrollTop = miolo.scrollHeight;
}

/* --------------------------------------------------------- registro --- */
function desenharEvento(ev, registro) {
  const por = (no) => { registro.appendChild(no); return no; };
  if (ev.tipo === "sistema") {
    por(el("p", "sis", ev.texto));
  } else if (ev.tipo === "preludio") {
    por(el("h3", "prel-titulo", ev.titulo));
    for (const paragrafo of (ev.texto || "").split("\n\n")) if (paragrafo.trim()) por(el("p", "prel", paragrafo));
  } else if (ev.tipo === "abertura") {
    por(el("h2", "titulo", ev.titulo));
    por(el("p", "narr", ev.narrativa));
  } else if (ev.tipo === "acao") {
    const p = por(el("p", "acao" + (eu && eu.pid === ev.quem ? " minha" : "")));
    p.appendChild(el("span", "", ev.nome + " › "));
    p.appendChild(document.createTextNode(ev.texto));
    for (const t of ev.testes || []) por(el("p", "dado", "[dados] " + t.descricao));
  } else if (ev.tipo === "turno") {
    for (const t of ev.testes || []) por(el("p", "dado", "[dados] " + t.descricao));
    por(el("p", ev.consulta ? "sis" : "narr", ev.narrativa));
    for (const linha of ev.regras || []) por(el("p", "regra", "[regras: " + linha + "]"));
    for (const motivo of ev.recusadas || []) por(el("p", "sis erro", "[o sistema recusou: " + motivo + "]"));
    if ((ev.mudancas || []).length) {
      const p = por(el("p", "mud"));
      ev.mudancas.forEach((m, i) => {
        p.appendChild(el("span", "motivo", i ? "  •  " : "•  "));
        p.appendChild(el("span", m[1], m[0]));
        if (m[2]) p.appendChild(el("span", "motivo", " (" + m[2] + ")"));
      });
    }
    if (ev.fim_do_personagem) por(el("p", "fim", ev.texto_do_fim));
  } else if (ev.tipo === "vez") {
    por(el("p", "vez", ev.texto || ("vez de " + ev.nome)));
  } else if (ev.tipo === "conversa") {
    const p = por(el("p", "conversa"));
    p.appendChild(el("b", "", ev.autor + ": "));
    p.appendChild(document.createTextNode(ev.texto));
  } else if (ev.tipo === "erro") {
    por(el("p", "sis erro", "[erro] " + ev.texto));
  } else if (ev.tipo === "fim") {
    por(el("h2", "titulo", ev.texto));
  }
}

/* ------------------------------------------------------------ telas --- */
function atualizar() {
  const dentro = !!sessao.token && !!quadro;
  const comPersonagem = dentro && !!eu && !!eu.pid;
  const noJogo = dentro && (comPersonagem || assistindo);
  $("tela-entrar").hidden = !!sessao.token;
  $("tela-personagem").hidden = !dentro || noJogo;
  $("tela-jogo").hidden = !noJogo;
  $("rodape").hidden = !noJogo;
  $("cena").hidden = !(dentro && quadro.local);
  $("trilha").hidden = !(dentro && quadro.jornada);
  $("faixa-vez").hidden = !dentro;
  $("ficha").hidden = !comPersonagem;
  $("b-ficha").hidden = !comPersonagem;
  if (!comPersonagem) document.body.classList.remove("ficha-aberta");
  if (!dentro) { document.title = TITULO; return; }

  $("local").textContent = quadro.local || "";
  if (quadro.jornada) {
    const j = quadro.jornada;
    $("etapa").textContent = j.concluida ? "história concluída" : "etapa " + (j.indice + 1) + " de " + j.total + " · " + j.etapa;
    const trilha = $("trilha");
    if (trilha.childElementCount !== j.total) { limpar(trilha); for (let i = 0; i < j.total; i++) trilha.appendChild(el("i")); }
    Array.prototype.forEach.call(trilha.children, (ponto, i) => {
      ponto.className = (j.concluida || i < j.indice) ? "feita" : (i === j.indice ? "atual" : "");
    });
  }
  atualizarVez();
  if (!noJogo) { atualizarEscolha(); return; }
  atualizarEspera();
  atualizarRodape();
  if (comPersonagem) desenharFicha(eu.ficha);
}

function atualizarVez() {
  const faixa = $("faixa-vez");
  let texto = "", classe = "";
  const minha = !!(eu && eu.minha_vez);
  if (quadro.fase === "preparacao") {
    texto = quadro.ocupada ? "O Mestre prepara a cena de abertura" : "Esperando o anfitrião começar a história";
    classe = quadro.ocupada ? "escrevendo" : "";
  } else if (quadro.fase === "fim" || quadro.fim) {
    texto = "A história desta mesa terminou.";
  } else if (quadro.ocupada) {
    texto = "O Mestre escreve";
    classe = "escrevendo";
  } else if (minha) {
    texto = "Sua vez, " + quadro.nome_da_vez + "!";
    classe = "minha";
  } else if (quadro.vez) {
    const daVez = (quadro.jogadores || []).filter((j) => j.id === quadro.vez)[0];
    const quem = daVez && daVez.dono ? " (" + daVez.dono + (daVez.remoto && !daVez.conectado ? ", fora da rede" : "") + ")" : "";
    texto = "Vez de " + quadro.nome_da_vez + quem;
  }
  faixa.textContent = texto;
  faixa.className = classe;
  document.title = minha ? "● Sua vez — " + TITULO : TITULO;
  if (minha && !eraMinhaVez) avisarMinhaVez();
  eraMinhaVez = minha;
}

function linhaDeJogador(j) {
  const p = el("p");
  p.appendChild(el("b", "", j.nome));
  const detalhes = [];
  if (j.classe || j.conceito) detalhes.push(j.classe || j.conceito);
  detalhes.push(j.remoto ? (j.dono || "pela rede") + (j.conectado ? "" : " (fora da rede)") : (j.dono || "no computador do anfitrião"));
  if (j.fim) detalhes.push("fora da história");
  p.appendChild(el("span", "fraco", " — " + detalhes.join(" · ")));
  return p;
}

function atualizarEspera() {
  const caixa = $("espera");
  caixa.hidden = quadro.fase !== "preparacao";
  if (caixa.hidden) return;
  limpar(caixa);
  caixa.appendChild(el("h2", "", "Quem está na mesa"));
  const lista = el("div", "lista-da-mesa");
  (quadro.jogadores || []).forEach((j) => lista.appendChild(linhaDeJogador(j)));
  if (!(quadro.jogadores || []).length) lista.appendChild(el("p", "fraco", "Ninguém ainda."));
  caixa.appendChild(lista);
  caixa.appendChild(el("p", "fraco", "A história começa quando o anfitrião escolher o cenário."));
}

function atualizarRodape() {
  const comPersonagem = !!(eu && eu.pid);
  const minha = !!(eu && eu.minha_vez);
  const emJogo = quadro.fase === "jogo" && !quadro.fim;
  $("bloco-acao").hidden = !comPersonagem;
  $("acao").disabled = !minha;
  $("b-agir").disabled = !minha;
  $("b-passar").disabled = !minha || (quadro.jogadores || []).filter((j) => !j.fim).length < 2;
  const quem = eu && eu.ficha ? eu.ficha.nome.split(" ")[0] : "o seu personagem";
  $("acao").placeholder = minha ? "O que " + quem + " faz? (o Mestre narra; para falar com a mesa, use a conversa)" :
    (!emJogo ? "A história não está em andamento" : (quadro.ocupada ? "O Mestre escreve…" : "Vez de " + quadro.nome_da_vez + "…"));
}

/* ------------------------------------------- escolher ou criar personagem --- */
async function atualizarEscolha() {
  const caixaLivres = $("livres"), caixaForm = $("formulario");
  caixaLivres.hidden = !livres.length;
  if (livres.length) {
    limpar(caixaLivres);
    caixaLivres.appendChild(el("h2", "", "Personagens sem jogador"));
    caixaLivres.appendChild(el("p", "fraco", "Quem jogava saiu da rede. Você pode continuar a história com um deles."));
    livres.forEach((j) => {
      const fila = el("div", "fila");
      const nome = el("p");
      nome.appendChild(el("b", "", j.nome));
      if (j.classe) nome.appendChild(el("span", "fraco", " — " + j.classe));
      fila.appendChild(nome);
      fila.appendChild(botao("Assumir", "principal", () => assumir(j.id)));
      caixaLivres.appendChild(fila);
    });
  }
  const haVaga = quadro.vagas > 0 && quadro.fase !== "fim";
  $("sem-vaga").hidden = haVaga || livres.length > 0;
  caixaForm.hidden = !haVaga;
  if (!haVaga) return;
  if (!regras) {
    try { regras = await api("/api/regras"); } catch (e) { avisar("Não consegui ler as regras: " + e.message, 5000); return; }
  }
  if (!caixaForm.firstChild) montarFormulario();
}

async function assumir(id) {
  try { await api("/api/assumir", { id: id }); } catch (e) { avisar(e.message, 5000); }
}

function custo(atributos) {
  let total = 0;
  regras.atributos.forEach((a) => {
    const v = atributos[a.chave];
    if (regras.custos) total += Object.prototype.hasOwnProperty.call(regras.custos, String(v)) ? regras.custos[String(v)] : 99;
    else total += v;
  });
  return total;
}

function novoRascunho() {
  return { nome: "", conceito: "", historia: "", classe: "", atributos: Object.assign({}, regras.iniciais), itens: [] };
}

function montarFormulario() {
  const caixa = $("formulario");
  limpar(caixa);
  if (!rascunho) rascunho = novoRascunho();
  conferido = null;
  caixa.appendChild(el("h1", "", "Seu personagem"));
  caixa.appendChild(el("p", "fraco", regras.nome_do_estilo));

  const campo = (rotulo, chave, limite, grande) => {
    const l = el("label", "", rotulo);
    const c = el(grande ? "textarea" : "input");
    c.maxLength = limite;
    c.value = rascunho[chave];
    if (grande) c.rows = 3;
    c.addEventListener("input", () => { rascunho[chave] = c.value; conferir(); });
    l.appendChild(c);
    caixa.appendChild(l);
    return c;
  };
  campo("Nome do personagem", "nome", regras.limites.nome);
  campo("Conceito (opcional) — quem ele é, em poucas palavras", "conceito", regras.limites.conceito);
  campo("História (opcional) — o Mestre usa para dar ganchos à aventura", "historia", regras.limites.historia, true);

  if (regras.classes.length) {
    caixa.appendChild(el("h3", "", regras.rotulo_da_classe.toUpperCase()));
    const fila = el("div", "fila");
    regras.classes.forEach((c) => {
      const b = botao(c.nome, rascunho.classe === c.chave ? "ligado" : "", () => {
        rascunho.classe = c.chave;
        rascunho.atributos = Object.assign({}, c.sugestao);
        montarFormulario();
      });
      b.setAttribute("aria-pressed", rascunho.classe === c.chave ? "true" : "false");
      fila.appendChild(b);
    });
    caixa.appendChild(fila);
    const escolhida = regras.classes.filter((c) => c.chave === rascunho.classe)[0];
    caixa.appendChild(el("p", "fraco", escolhida ? escolhida.descricao :
      "Escolha: os atributos sugeridos aparecem abaixo (você pode ajustar)."));
  }

  caixa.appendChild(el("h3", "", regras.titulo));
  regras.atributos.forEach((a) => {
    const linha = el("div", "atributo");
    const nome = el("div", "nome", a.nome);
    nome.appendChild(el("small", "", a.dica));
    linha.appendChild(nome);
    const menos = botao("−", "", () => mudar(a.chave, -1));
    menos.setAttribute("aria-label", "Diminuir " + a.nome);
    linha.appendChild(menos);
    const valor = el("div", "valor", rascunho.atributos[a.chave]);
    valor.id = "valor-" + a.chave;
    linha.appendChild(valor);
    const mais = botao("+", "", () => mudar(a.chave, +1));
    mais.setAttribute("aria-label", "Aumentar " + a.nome);
    linha.appendChild(mais);
    caixa.appendChild(linha);
  });
  const pontos = el("p", "pontos");
  pontos.id = "pontos";
  caixa.appendChild(pontos);
  const derivados = el("p", "fraco");
  derivados.id = "derivados";
  caixa.appendChild(derivados);

  caixa.appendChild(el("h3", "", "ITENS INICIAIS (escolha " + regras.n_itens + ")"));
  const itens = el("div", "itens");
  regras.itens.forEach((item) => {
    const marcado = rascunho.itens.indexOf(item) >= 0;
    const b = botao(item, marcado ? "ligado" : "", () => {
      const i = rascunho.itens.indexOf(item);
      if (i >= 0) rascunho.itens.splice(i, 1);
      else { rascunho.itens.push(item); while (rascunho.itens.length > regras.n_itens) rascunho.itens.shift(); }
      montarFormulario();
    });
    b.setAttribute("aria-pressed", marcado ? "true" : "false");
    itens.appendChild(b);
  });
  caixa.appendChild(itens);

  const problemas = el("p", "erro");
  problemas.id = "problemas";
  problemas.setAttribute("role", "alert");
  caixa.appendChild(problemas);
  const fila = el("div", "fila direita");
  fila.appendChild(botao("Aleatório", "", aleatorio));
  const criar = botao("Criar personagem", "principal", criarPersonagem);
  criar.id = "b-criar";
  criar.disabled = true;
  fila.appendChild(criar);
  caixa.appendChild(fila);
  pintarPontos();
  conferir();
}

function pintarPontos() {
  const falta = regras.pontos - custo(rascunho.atributos);
  const p = $("pontos");
  if (!p) return;
  p.textContent = "Pontos restantes: " + falta + " (total " + regras.pontos + ")";
  p.className = "pontos" + (falta > 0 ? " sobra" : (falta < 0 ? " erro" : ""));
}

function mudar(chave, delta) {
  const novo = rascunho.atributos[chave] + delta;
  if (novo < regras.minimo || novo > regras.maximo) return;
  const teste = Object.assign({}, rascunho.atributos);
  teste[chave] = novo;
  if (custo(teste) > regras.pontos) return;
  rascunho.atributos = teste;
  const v = $("valor-" + chave);
  if (v) v.textContent = novo;
  pintarPontos();
  conferir();
}

function conferir() {
  clearTimeout(conferido);
  conferido = setTimeout(async () => {
    const pedido = JSON.stringify(rascunho);
    let r;
    try { r = await api("/api/conferir", rascunho); } catch (e) { return; }
    if (!rascunho || JSON.stringify(rascunho) !== pedido || !$("problemas")) return;
    $("problemas").textContent = r.problemas.length ? "Falta: " + r.problemas.join("; ") : "";
    $("derivados").textContent = r.derivados || "";
    $("b-criar").disabled = r.problemas.length > 0;
    for (const chave in r.exibidos) { const v = $("valor-" + chave); if (v) v.textContent = r.exibidos[chave]; }
  }, 160);
}

async function aleatorio() {
  try {
    const d = await api("/api/aleatorio", {});
    rascunho = { nome: d.nome || "", conceito: d.conceito || "", historia: d.historia || "", classe: d.classe || "",
      atributos: d.atributos || Object.assign({}, regras.iniciais), itens: d.itens || [] };
    montarFormulario();
  } catch (e) { avisar(e.message, 4000); }
}

async function criarPersonagem() {
  $("b-criar").disabled = true;
  try {
    await api("/api/personagem", rascunho);
    rascunho = null;
    limpar($("formulario"));
  } catch (e) {
    $("problemas").textContent = e.message.charAt(0).toUpperCase() + e.message.slice(1) + ".";
    $("b-criar").disabled = false;
  }
}

/* ------------------------------------------------------------- ficha --- */
function barra(rotulo, valor, maximo, classe) {
  const caixa = el("div");
  const medida = el("div", "medida");
  medida.appendChild(el("span", "", rotulo));
  medida.appendChild(el("span", "", valor + "/" + maximo));
  caixa.appendChild(medida);
  const b = el("div", "barra" + (classe ? " " + classe : ""));
  const cheio = el("i");
  cheio.style.width = Math.max(0, Math.min(100, maximo ? 100 * valor / maximo : 0)) + "%";
  b.appendChild(cheio);
  caixa.appendChild(b);
  return caixa;
}

function desenharFicha(f) {
  const painel = $("ficha");
  const chave = JSON.stringify(f);
  if (painel.dataset.chave === chave) return;
  painel.dataset.chave = chave;
  limpar(painel);
  if (!f) return;
  painel.appendChild(el("div", "nome", f.nome));
  const quem = [f.conceito, f.classe].filter(Boolean).join(" · ");
  if (quem) painel.appendChild(el("p", "fraco", quem));
  painel.appendChild(barra(f.sistema === "fantasia" ? "PV" : "Vida", f.vida, f.vida_max, ""));
  if (f.sanidade_max) painel.appendChild(barra("Sanidade", f.sanidade, f.sanidade_max, "san"));

  painel.appendChild(el("h3", "", "ATRIBUTOS"));
  const attrs = el("div", "attrs" + (f.formato === "grade" ? "" : " linhas"));
  (f.atributos || []).forEach((par) => {
    const caixa = el("div");
    if (f.formato === "grade") { caixa.appendChild(el("b", "", par[1])); caixa.appendChild(document.createTextNode(par[0])); }
    else { caixa.appendChild(el("span", "", par[0])); caixa.appendChild(el("b", "", par[1])); }
    attrs.appendChild(caixa);
  });
  painel.appendChild(attrs);
  (f.implantes || []).forEach((implante) => {
    const linha = el("p", "fraco", "Implante: ");
    linha.appendChild(el("b", "", implante));
    painel.appendChild(linha);
  });

  painel.appendChild(el("h3", "", "COMO AS PESSOAS O VEEM"));
  painel.appendChild(el("p", "", f.atitude));
  const regua = el("div", "barra rep");
  const marca = el("i");
  marca.style.left = Math.max(0, Math.min(100, (f.reputacao + 100) / 2)) + "%";
  regua.appendChild(marca);
  painel.appendChild(regua);

  painel.appendChild(el("h3", "", "INVENTÁRIO"));
  if ((f.inventario || []).length) {
    const lista = el("ul");
    f.inventario.forEach((item) => lista.appendChild(el("li", "", item)));
    painel.appendChild(lista);
  } else painel.appendChild(el("p", "fraco", "vazio"));

  if ((f.crew || []).length) {
    painel.appendChild(el("h3", "", f.titulo_do_grupo || "GRUPO"));
    f.crew.forEach((c) => {
      const caixa = el("div", "colega" + (c.da_vez ? " da-vez" : "") + (c.fim ? " fora" : ""));
      const nome = el("p");
      nome.appendChild(el("b", "", c.nome));
      const detalhe = [c.classe, c.da_vez ? "na vez" : "", c.nota].filter(Boolean).join(" · ");
      if (detalhe) nome.appendChild(el("span", "fraco", " — " + detalhe));
      caixa.appendChild(nome);
      caixa.appendChild(barra(f.sistema === "fantasia" ? "PV" : "Vida", c.vida, c.vida_max, ""));
      if (c.sanidade_max) caixa.appendChild(barra("Sanidade", c.sanidade, c.sanidade_max, "san"));
      painel.appendChild(caixa);
    });
  }
  const som = botao("Som na minha vez: " + (sessao.som ? "ligado" : "desligado"), "", () => {
    sessao.som = !sessao.som;
    guardar();
    prepararSom();
    painel.dataset.chave = "";
    desenharFicha(f);
  });
  painel.appendChild(som);
  painel.appendChild(botao("Sair da mesa", "", () => { if (window.confirm("Sair da mesa? O personagem fica com o anfitrião.")) sair(); }));
}

/* ------------------------------------------------------------- ações --- */
function ajustarAltura() {
  const c = $("acao");
  c.style.height = "auto";
  c.style.height = Math.min(120, c.scrollHeight + 2) + "px";
}

async function agir() {
  const texto = $("acao").value.trim();
  if (!texto || $("b-agir").disabled) return;
  $("b-agir").disabled = true;
  try {
    await api("/api/acao", { texto: texto });
    $("acao").value = "";
    ajustarAltura();
  } catch (e) {
    avisar(e.message.charAt(0).toUpperCase() + e.message.slice(1) + ".", 5000);
    if (quadro) atualizarRodape();
  }
}

async function falar() {
  const texto = $("conversa").value.trim();
  if (!texto) return;
  try { await api("/api/conversa", { texto: texto }); $("conversa").value = ""; } catch (e) { avisar(e.message, 3000); }
}

async function passar() {
  try { await api("/api/passar", {}); } catch (e) { avisar(e.message, 4000); }
}

/* ----------------------------------------------------------- ligações --- */
$("b-entrar").addEventListener("click", entrar);
$("codigo").addEventListener("keydown", (e) => { if (e.key === "Enter") $("nome").focus(); });
$("nome").addEventListener("keydown", (e) => { if (e.key === "Enter") entrar(); });
$("b-assistir").addEventListener("click", () => { assistindo = true; atualizar(); });
$("b-sair").addEventListener("click", sair);
$("b-agir").addEventListener("click", agir);
$("acao").addEventListener("input", ajustarAltura);
$("acao").addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); agir(); } });
$("b-falar").addEventListener("click", falar);
$("conversa").addEventListener("keydown", (e) => { if (e.key === "Enter") falar(); });
$("b-passar").addEventListener("click", passar);
$("b-ficha").addEventListener("click", () => {
  const aberta = document.body.classList.toggle("ficha-aberta");
  $("b-ficha").setAttribute("aria-expanded", aberta ? "true" : "false");
  $("b-ficha").textContent = aberta ? "Fechar" : "Ficha";
});
$("miolo").addEventListener("click", () => {
  if (!largo.matches && document.body.classList.contains("ficha-aberta")) $("b-ficha").click();
});
document.addEventListener("click", prepararSom, { once: true });

(async function comecar() {
  recuperar();
  const c = new URLSearchParams(window.location.search).get("c");
  if (c) $("codigo").value = c.toUpperCase().slice(0, 8);
  try { aplicarSala(await api("/api/sala")); } catch (e) { avisar("Sem contato com o jogo do anfitrião."); }
  atualizar();
  if (sessao.token) escutar();
  else ($("codigo").value ? $("nome") : $("codigo")).focus();
})();

})();
</script>
</body>
</html>
"""
