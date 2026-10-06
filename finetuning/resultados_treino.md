# Treinos LoRA (Colab, GPU T4, 01/10/2026)

Base: unsloth/Llama-3.2-3B-Instruct-bnb-4bit (= llama3.2:3b no Ollama) · LoRA r=16, alpha=16, 7 módulos
(q,k,v,o,gate,up,down) · 24,3 M parâmetros treináveis de 3,24 B (0,75%) · 2 épocas · lr 2e-4 · lote efetivo 8
· perda só nas respostas do Mestre.

| Estilo | Exemplos (treino/val) | Passos | Tempo | Perda treino (ép. 1 → 2) | Perda validação (ép. 1 → 2) |
|---|---|---|---|---|---|
| terror (gm-terror-3b) | 168 / 18 (100 jogo + 86 TST) | 42 | 10,9 min | 1,533 → 1,341 | 1,468 → 1,428 |
| fantasia (gm-fantasia-3b) | 89 / 9 (só jogo) | 24 | 8,7 min | 1,832 → 1,577 | 1,732 → 1,671 |

Amostra da célula 8 (um exemplo de validação, temperatura 0,8): os dois devolveram JSON completo e válido.
Terror: narração em português, 2ª pessoa, mas sem vocabulário marcadamente lovecraftiano e com frases estranhas
("seus olhos estão para fora"). Fantasia: local_atual ("Clareira das orquídeas negras") diferente do valor de
localizacao ("Floresta de Ulmaghor") e repetição sem sentido ("O odo do Odo"). Uma amostra não mede nada: a
comparação com o modelo base é feita por avaliar.py e avaliar_estilo.py.
