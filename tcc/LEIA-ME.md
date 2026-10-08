# TCC — como o .docx é gerado

O arquivo que vai para a banca é **`TCC_GM_Estilistico.docx`** (modelo da Fatec Ourinhos v1.6).
Ele pode ser aberto e editado direto no Word; não é preciso ter LaTeX instalado.

As pastas ao lado existem só para o texto poder ser **regenerado** quando um número mudar
(por exemplo, depois de uma rodada nova):

| item | para que serve |
|---|---|
| `partes/*.tex` | o texto do TCC, em partes (um subconjunto pequeno de marcação: seção, negrito, citação, tabela) |
| `figuras/` | Figura 1 (arquitetura) e Figura 2 (tela do jogo) |
| `gerar_figura1.py` | redesenha a Figura 1 (precisa do matplotlib; a imagem pronta já vem na pasta) |
| `modelo_fatec_v1.6.docx` | o modelo oficial, de onde vêm capa, margens e estilos |
| `gerar_docx.py` | junta as partes e escreve o .docx (só biblioteca padrão do Python) |

    python tcc/gerar_docx.py        (a partir da pasta do projeto)

O gerador roda os testes do projeto antes e escreve no texto o número de testes que rodaram e
passaram naquele momento (os pulados — a janela, o navegador, o OpenCV — não entram na conta);
se algum teste falhar, o .docx não é gerado.

**Atenção:** o que for editado à mão no Word se perde se o .docx for gerado de novo. Mudança
que precise sobreviver a uma nova geração deve ser feita na parte correspondente em `partes/`.

Conferido neste projeto: geração no Linux (Python 3.11, 3.12 e 3.13), validação da estrutura do arquivo
e leitura página a página do PDF exportado pelo LibreOffice. **Não conferido:** a geração no
Windows e a abertura no Microsoft Word — abra o arquivo no Word e confira a primeira página,
as tabelas e as figuras.
