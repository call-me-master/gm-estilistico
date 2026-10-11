"""
Sons do jogo (sons.py): o que dá para conferir sem ouvir
=========================================================
- cada efeito, cada voz e cada laço de ambiente é gerado, cabe em [-1, 1] sem estourar e vira um WAV válido;
- os laços de ambiente emendam sem degrau;
- a regra de prioridade (a voz do Mestre não corta um ferimento; um clique não corta a fanfarra);
- o volume, o cache em disco e o silêncio sem erro quando não há placa de som;
- o processo auxiliar do som ambiente nasce, é trocado e morre junto com o jogo.

Se os sons são AGRADÁVEIS, só ouvindo: `python sons.py` toca um por um.
"""
from __future__ import annotations

import math
import os
import statistics
import sys
import tempfile
import time
import unittest
import wave
from pathlib import Path
from unittest import mock

import sons


class TocadorFalso:
    """Guarda o que foi pedido para tocar, no lugar da placa de som."""

    disponivel = True

    def __init__(self) -> None:
        self.tocados: list[str] = []
        self.parado = 0

    def tocar(self, caminho: Path) -> None:
        self.tocados.append(Path(caminho).name)

    def parar(self) -> None:
        self.parado += 1


def laco_falso(_caminho: Path) -> list[str]:
    """Um 'tocador de laço' que só espera o jogo fechar o canal (como o de verdade faz)."""
    return [sys.executable, "-c", "import sys; sys.stdin.read()"]


def esperar(condicao, limite: float = 5.0) -> bool:
    fim = time.monotonic() + limite
    while time.monotonic() < fim:
        if condicao():
            return True
        time.sleep(0.02)
    return False


class ComPasta(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.pasta = Path(self._tmp.name)
        self.tocador = TocadorFalso()
        self.som = sons.Som(self.pasta, self.tocador, laco_falso)

    def tearDown(self) -> None:
        self.som.encerrar()
        self.som.aguardar()  # (um arquivo ainda sendo gerado na pasta que vai ser apagada)
        self._tmp.cleanup()


class TestSintese(unittest.TestCase):
    def test_todo_efeito_cabe_sem_estourar(self) -> None:
        for nome in sons.EFEITOS:
            for estilo in (sons.ESTILOS if nome == "abertura" else ("geral",)):
                with self.subTest(som=nome, estilo=estilo):
                    amostras = sons.sintetizar(nome, estilo)
                    duracao = len(amostras) / sons.TAXA
                    self.assertTrue(0.02 <= duracao <= 2.0, duracao)
                    pico = max(abs(a) for a in amostras)
                    self.assertTrue(0.05 <= pico <= 0.9, pico)  # audível e longe do estouro
                    self.assertLess(abs(sum(amostras) / len(amostras)), 0.01)  # sem deslocamento do zero
                    self.assertLess(abs(amostras[-1]), 0.05)  # termina em silêncio (sem estalo no fim)
                    self.assertFalse(any(math.isnan(a) for a in amostras))

    def test_som_desconhecido(self) -> None:
        with self.assertRaises(KeyError):
            sons.sintetizar("trovão")

    def test_cada_estilo_tem_a_sua_abertura_e_a_sua_voz(self) -> None:
        aberturas = {estilo: sons.sintetizar("abertura", estilo) for estilo in sons.ESTILOS}
        self.assertEqual(len({(len(a), round(sum(abs(x) for x in a), 3)) for a in aberturas.values()}), len(sons.ESTILOS))
        vozes = {estilo: sons.silabas_da_voz(estilo) for estilo in sons.ESTILOS}
        for estilo, silabas in vozes.items():
            self.assertEqual(len(silabas), 12, estilo)  # 4 vogais x 3 alturas
            self.assertTrue(all(max(abs(x) for x in s) <= 0.5 for s in silabas))
        self.assertNotEqual(vozes["cyberpunk"][0], vozes["terror"][0])

    def test_lacos_de_ambiente_emendam_sem_degrau(self) -> None:
        for estilo in sons.ESTILOS:
            with self.subTest(estilo=estilo):
                a = sons.ambiente(estilo)
                self.assertEqual(len(a), int(sons.TAXA_DO_AMBIENTE * sons.DURACAO_DO_AMBIENTE))
                self.assertLess(max(abs(x) for x in a), 0.6)
                passos = sorted(abs(a[i + 1] - a[i]) for i in range(len(a) - 1))
                # o salto do último para o primeiro ponto é do tamanho dos saltos de dentro do laço
                self.assertLessEqual(abs(a[0] - a[-1]), passos[int(len(passos) * 0.999)])
                # e o volume no fim é parecido com o do começo (a onda lenta fecha o ciclo)
                def rms(trecho: list[float]) -> float:
                    return math.sqrt(sum(x * x for x in trecho) / len(trecho))
                inicio, fim = rms(a[:2000]), rms(a[-2000:])
                self.assertLess(abs(inicio - fim), 0.6 * max(inicio, fim) + 0.01)

    def test_o_ambiente_e_mais_baixo_que_os_efeitos(self) -> None:
        def rms(a: list[float]) -> float:
            return math.sqrt(sum(x * x for x in a) / len(a))
        fundo = max(rms(sons.ambiente(e)) for e in sons.ESTILOS)
        eventos = statistics.median(rms(sons.sintetizar(n)) for n in ("ferimento", "sucesso", "falha", "etapa", "morte"))
        self.assertLess(fundo, eventos)


class TestArquivos(ComPasta):
    def test_arquivo_em_uso_no_windows_nao_desliga_o_som(self) -> None:
        # (o antivírus abre o .tmp recém-gravado: os.replace falha com "acesso negado" e, na tentativa seguinte, passa)
        replace, falhas = os.replace, []

        def replace_ocupado(origem, destino):
            if len(falhas) < 2:
                falhas.append(origem)
                raise PermissionError(13, "acesso negado", str(origem))
            replace(origem, destino)

        with mock.patch.object(sons.os, "replace", replace_ocupado), mock.patch.object(sons.time, "sleep"):
            duracao = sons.gravar_wav(self.pasta / "x.wav", [0.0] * 100, sons.TAXA)
        self.assertEqual(len(falhas), 2)
        self.assertTrue((self.pasta / "x.wav").exists())
        self.assertAlmostEqual(duracao, 100 / sons.TAXA)

    def test_wav_valido_e_cache(self) -> None:
        arquivos = self.som._preparar("sucesso")
        self.assertEqual(len(arquivos), 1)
        caminho, duracao = arquivos[0]
        with wave.open(str(caminho), "rb") as w:
            self.assertEqual((w.getnchannels(), w.getsampwidth(), w.getframerate()), (1, 2, sons.TAXA))
            self.assertAlmostEqual(w.getnframes() / sons.TAXA, duracao, places=3)
        quando = caminho.stat().st_mtime_ns
        outro = sons.Som(self.pasta, TocadorFalso(), laco_falso)  # outra sessão: usa o arquivo que já existe
        self.assertEqual(outro._preparar("sucesso")[0][0], caminho)
        self.assertEqual(caminho.stat().st_mtime_ns, quando)
        self.assertFalse(list(self.pasta.glob("*.tmp")))
        outro.encerrar()

    def test_voz_tem_varias_silabas(self) -> None:
        self.assertEqual(len(self.som._preparar("voz_cyberpunk")), 12)
        self.assertEqual(self.som._preparar("voz_marciano")[0][1], self.som._preparar("voz_geral")[0][1])

    def test_volume_muda_o_arquivo(self) -> None:
        def pico(caminho: Path) -> int:
            with wave.open(str(caminho), "rb") as w:
                dados = w.readframes(w.getnframes())
            return max(abs(int.from_bytes(dados[i:i + 2], "little", signed=True)) for i in range(0, len(dados), 2))

        self.assertEqual((self.som.volume_efeitos, self.som.volume_ambiente), (100, 100))  # começa no máximo
        alto = pico(self.som._preparar("etapa")[0][0])
        self.assertEqual(self.som.definir_volumes(efeitos=50), (50, 100))  # o ambiente fica como estava
        caminho = self.som._preparar("etapa")[0][0]
        self.assertTrue(caminho.name.endswith("_v50.wav"), caminho.name)  # cada volume é um arquivo
        self.assertAlmostEqual(pico(caminho) / alto, 0.25, delta=0.01)  # 50% percebido = amplitude 0,25
        self.assertEqual(self.som.definir_volumes(efeitos=0), (0, 100))
        self.assertFalse(self.som.tocar("clique"))  # 0% = mudo: nem toca
        self.assertEqual(self.som.definir_volumes(efeitos=100), (100, 100))
        self.assertTrue(self.som.tocar("clique"))

    def test_porcentagens(self) -> None:
        for valor, esperado in ((0, 0), (47, 50), (100, 100), (130, 100), (-5, 0), ("70", 70), (None, 100),
                                ("alto", 100), (float("nan"), 100)):
            self.assertEqual(sons.arredondar_volume(valor), esperado, repr(valor))
        for volume, fator in ((0, 0.0), (10, 0.01), (50, 0.25), (100, 1.0)):
            self.assertAlmostEqual(sons.amplitude(volume), fator)
        # os três níveis de antes migram para o volume de som mais próximo
        for antigo, novo in zip((0.45, 0.7, 1.0), sons.VOLUMES_ANTIGOS):
            self.assertLess(abs(sons.amplitude(novo) - antigo), 0.06)

    def test_arquivo_do_ambiente(self) -> None:
        caminho = self.som.arquivo_do_ambiente("cyberpunk")
        with wave.open(str(caminho), "rb") as w:
            self.assertEqual(w.getframerate(), sons.TAXA_DO_AMBIENTE)
            self.assertAlmostEqual(w.getnframes() / w.getframerate(), sons.DURACAO_DO_AMBIENTE, places=2)

    def test_preparar_de_antemao(self) -> None:
        self.som.preparar(("clique", "dado", "som que não existe"))
        self.assertTrue(esperar(lambda: len(list(self.pasta.glob("dado_*.wav"))) == 1))
        self.assertTrue(esperar(lambda: len(list(self.pasta.glob("clique_*.wav"))) == 1))


class TestPrioridade(ComPasta):
    def test_a_voz_nao_corta_um_acontecimento(self) -> None:
        with mock.patch("sons.time.monotonic", return_value=100.0):
            self.assertTrue(self.som.tocar("ferimento"))
            self.assertFalse(self.som.tocar("voz_terror"))  # o ferimento ainda está tocando
            self.assertFalse(self.som.tocar("clique"))
            self.assertTrue(self.som.tocar("morte"))  # outro acontecimento pode entrar por cima
        with mock.patch("sons.time.monotonic", return_value=100.0 + 2.0):
            self.assertTrue(self.som.tocar("voz_terror"))  # o som acabou: a voz volta
            self.assertTrue(self.som.tocar("voz_terror"))  # a voz corta a própria voz (uma sílaba por vez)
            self.assertTrue(self.som.tocar("clique"))
        self.assertEqual(len(self.tocador.tocados), 5)
        self.assertTrue(self.tocador.tocados[0].startswith("ferimento"))

    def test_todo_som_usado_pela_interface_existe(self) -> None:
        codigo = (Path(sons.__file__).parent / "interface_grafica.py").read_text(encoding="utf-8")
        codigo += (Path(sons.__file__).parent / "efeitos.py").read_text(encoding="utf-8")
        import re
        pedidos = set(re.findall(r'_som\("([a-z_]+)"\)', codigo)) | set(re.findall(r'som\.tocar\("([a-z_]+)"', codigo))
        self.assertGreater(len(pedidos), 15)
        for nome in pedidos:
            self.assertIn(nome, sons.PRIORIDADES, f"a interface pede o som '{nome}', que não existe")

    def test_som_desconhecido_nao_desliga_os_outros(self) -> None:
        self.assertFalse(self.som.tocar("trovão"))
        self.assertTrue(self.som.ligado)
        self.assertTrue(self.som.tocar("clique"))

    def test_desligado_ou_sem_placa_de_som(self) -> None:
        self.som.ligado = False
        self.assertFalse(self.som.tocar("clique"))
        mudo = sons.Som(self.pasta, None, laco_falso)  # o tocador do sistema: fora do Windows, não há
        if not mudo.disponivel:
            self.assertFalse(mudo.tocar("clique"))
            mudo.definir_ambiente("terror")
            self.assertIsNone(mudo._laco)
            self.assertIsNone(mudo._estilo_do_laco)
        mudo.encerrar()

    def test_falha_da_placa_de_som_vira_silencio(self) -> None:
        self.tocador.tocar = mock.Mock(side_effect=RuntimeError("dispositivo ocupado"))
        self.assertFalse(self.som.tocar("clique"))
        self.assertFalse(self.som.ligado)  # desistiu dos sons, sem derrubar o jogo


# Gerar o laço (síntese em Python puro) e abrir o processo auxiliar: no Windows, com o antivírus e a máquina ocupada,
# passou dos 5 s de esperar() (11/10/2026, i3-9100F, test_encerrar_para_tudo). A espera acaba assim que o laço vive.
LIMITE_DO_LACO = 30.0


class TestAmbiente(ComPasta):
    def _vivo(self) -> bool:
        return self.som._laco is not None and self.som._laco.poll() is None

    def esperar_o_laco(self, condicao=None) -> None:
        """Espera o laço de ambiente ficar vivo; se não ficar, diz por quê (para quem roda os testes no Windows)."""
        if esperar(condicao or self._vivo, LIMITE_DO_LACO):
            return
        laco = self.som._laco
        self.fail(f"o laço de ambiente não ficou vivo em {LIMITE_DO_LACO:.0f} s: laço={laco!r}, "
                  f"código de saída={laco.poll() if laco is not None else None}, "
                  f"ambiente_ligado={self.som.ambiente_ligado}, arquivos={sorted(x.name for x in self.pasta.iterdir())}")

    def test_liga_troca_e_desliga(self) -> None:
        self.som.definir_ambiente("terror")
        self.esperar_o_laco()
        primeiro = self.som._laco
        self.som.definir_ambiente("terror")  # o mesmo estilo: nada muda
        self.assertIs(self.som._laco, primeiro)
        self.som.definir_ambiente("cyberpunk")
        self.esperar_o_laco(lambda: self._vivo() and self.som._laco is not primeiro)
        self.assertIsNotNone(primeiro.poll())  # o laço antigo terminou
        self.assertTrue((self.pasta / "ambiente_cyberpunk_v100.wav").exists())
        segundo = self.som._laco
        self.som.definir_ambiente(None)
        self.assertIsNone(self.som._laco)
        self.assertIsNotNone(segundo.poll())

    def test_ambiente_desligado_nas_opcoes(self) -> None:
        self.som.ambiente_ligado = False
        self.som.definir_ambiente("fantasia")
        time.sleep(0.2)
        self.assertIsNone(self.som._laco)
        self.assertTrue(self.som.tocar("clique"))  # os efeitos continuam

    def test_trocas_rapidas_deixam_um_laco_so(self) -> None:
        for estilo in ("terror", "fantasia", "cyberpunk", "geral", "terror"):
            self.som.definir_ambiente(estilo)
        self.esperar_o_laco()
        time.sleep(0.5)
        self.assertEqual(self.som._estilo_do_laco, "terror")
        # Windows, 08/10: cada pedido ultrapassado gerava o seu arquivo antes de desistir, e o laço do último
        # chegou depois de 5 s. Agora quem ficou para trás nem gera (no máximo o 1º, que já estava gerando).
        self.som.aguardar()
        gerados = sorted(p.name for p in self.pasta.glob("ambiente_*.wav"))
        self.assertLessEqual(len(gerados), 2, gerados)
        self.assertIn("ambiente_terror_v100.wav", gerados)
        self.som.encerrar()
        self.assertIsNone(self.som._laco)

    def test_mudar_o_volume_recomeca_o_laco(self) -> None:
        self.som.definir_ambiente("geral")
        self.esperar_o_laco()
        antigo = self.som._laco
        self.som.definir_volumes(ambiente=40)
        self.esperar_o_laco(lambda: self._vivo() and self.som._laco is not antigo)
        self.assertIsNotNone(antigo.poll())  # o laço no volume antigo terminou
        self.assertEqual(self.som._estilo_do_laco, "geral")
        self.assertTrue((self.pasta / "ambiente_geral_v40.wav").exists())
        segundo = self.som._laco
        self.som.definir_volumes(efeitos=20)  # o volume dos efeitos não mexe no laço
        self.assertIs(self.som._laco, segundo)

    def test_ambiente_no_zero_para_e_volta_no_tema_certo(self) -> None:
        self.som.definir_ambiente("geral")
        self.esperar_o_laco()
        laco = self.som._laco
        self.som.definir_volumes(ambiente=0)
        self.assertIsNone(self.som._laco)
        self.assertIsNotNone(laco.poll())
        self.som.definir_ambiente("terror")  # o jogo troca de tema enquanto o ambiente está no zero: nada toca...
        time.sleep(0.2)
        self.assertIsNone(self.som._laco)
        self.som.definir_volumes(ambiente=60)  # ...e, quando o volume volta, toca o tema de agora
        self.esperar_o_laco()
        self.assertEqual(self.som._estilo_do_laco, "terror")
        self.assertTrue((self.pasta / "ambiente_terror_v60.wav").exists())
        self.som.definir_ambiente(None)  # (desligado pelo jogo: mudar o volume não o religa)
        self.som.definir_volumes(ambiente=80)
        time.sleep(0.2)
        self.assertIsNone(self.som._laco)

    def test_encerrar_para_tudo(self) -> None:
        self.som.definir_ambiente("fantasia")
        self.esperar_o_laco()
        processo = self.som._laco
        self.som.encerrar()
        self.assertIsNotNone(processo.poll())
        self.assertEqual(self.tocador.parado, 1)

    def test_sem_processo_auxiliar_os_efeitos_continuam(self) -> None:
        som = sons.Som(self.pasta, self.tocador, lambda _c: ["programa-que-nao-existe-gm"])
        som.definir_ambiente("terror")
        self.assertTrue(esperar(lambda: not som.ambiente_ligado))
        self.assertTrue(som.tocar("clique"))
        som.encerrar()


class TestProcessoAuxiliar(unittest.TestCase):
    """O corpo do processo que toca o laço (sons.tocar_ambiente), com um 'winsound' de mentira."""

    def test_toca_ate_o_canal_fechar(self) -> None:
        leitura, escrita = os.pipe()
        chamadas: list[str] = []

        def tocar_em_laco(arquivo: str):
            chamadas.append(f"toca {arquivo}")
            return lambda: chamadas.append("para")

        import threading
        resultado: list[int] = []
        with os.fdopen(leitura, "r") as entrada:
            t = threading.Thread(target=lambda: resultado.append(
                sons.tocar_ambiente("laco.wav", 0, tocar_em_laco, entrada, intervalo=0.05)))
            t.start()
            time.sleep(0.3)
            self.assertEqual(chamadas, ["toca laco.wav"])  # tocando, à espera
            os.close(escrita)  # o jogo fechou o canal (ou morreu)
            t.join(3)
        self.assertEqual((resultado, chamadas), ([0], ["toca laco.wav", "para"]))

    def test_para_quando_o_jogo_some(self) -> None:
        chamadas: list[str] = []
        leitura, escrita = os.pipe()  # canal que ninguém fecha: quem avisa é o sumiço do processo do jogo
        with os.fdopen(leitura, "r") as entrada, mock.patch("sons._pai_vivo", return_value=lambda: False):
            codigo = sons.tocar_ambiente("laco.wav", 4242, lambda a: (lambda: chamadas.append("para")), entrada, intervalo=0.05)
            os.close(escrita)  # (solta a thread que ainda lia o canal, antes de fechá-lo deste lado)
            time.sleep(0.1)
        self.assertEqual((codigo, chamadas), (0, ["para"]))

    def test_sem_como_saber_que_o_jogo_fechou_nao_toca(self) -> None:
        chamadas: list[str] = []
        with mock.patch("sons._pai_vivo", return_value=None), mock.patch("sons.sys.stdin", None):
            codigo = sons.tocar_ambiente("laco.wav", 0, lambda a: chamadas.append("toca"), None)
        self.assertEqual((codigo, chamadas), (2, []))

    def test_linha_de_comando(self) -> None:
        self.assertEqual(sons.principal_do_ambiente(["sons.py"]), 2)
        self.assertEqual(sons.principal_do_ambiente(["sons.py", "--tocar-ambiente"]), 2)
        comando = sons.comando_do_ambiente(Path("laco.wav"))
        self.assertEqual(comando[-3:], ["--tocar-ambiente", "laco.wav", str(os.getpid())])
        self.assertTrue(comando[1].endswith("sons.py"))

    def test_processo_de_verdade_com_winsound_de_mentira(self) -> None:
        """O caminho inteiro: o jogo lança `python sons.py --tocar-ambiente`, que toca em laço e para ao fechar."""
        with tempfile.TemporaryDirectory() as pasta:
            diario = Path(pasta) / "diario.txt"
            (Path(pasta) / "winsound.py").write_text(
                "SND_FILENAME, SND_ASYNC, SND_LOOP, SND_NODEFAULT, SND_PURGE = 1, 2, 4, 8, 16\n"
                "def PlaySound(arquivo, modo):\n"
                f"    open({str(diario)!r}, 'a', encoding='utf-8').write(f'{{arquivo}}|{{modo}}\\n')\n", encoding="utf-8")
            ambiente = dict(os.environ, PYTHONPATH=pasta + os.pathsep + os.environ.get("PYTHONPATH", ""))
            with mock.patch.dict(os.environ, ambiente):
                som = sons.Som(Path(pasta), TocadorFalso())  # comando de verdade: o próprio sons.py
                som.definir_ambiente("terror")
                self.assertTrue(esperar(lambda: diario.exists() and diario.read_text(encoding="utf-8").count("\n") >= 1, 15))
                processo = som._laco
                self.assertIsNone(processo.poll())  # tocando
                som.encerrar()
                self.assertTrue(esperar(lambda: processo.poll() is not None))
            linhas = diario.read_text(encoding="utf-8").splitlines()
            self.assertTrue(linhas[0].endswith("ambiente_terror_v100.wav|15"), linhas)  # arquivo + laço sem esperar
            self.assertEqual(linhas[-1], "None|16")  # parou o som ao sair
            self.assertEqual(processo.returncode, 0)


if __name__ == "__main__":
    unittest.main()
