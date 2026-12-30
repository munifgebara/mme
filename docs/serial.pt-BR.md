# Gerar uma série a partir do áudio sincronizado

[Motor](../README.pt-BR.md) · [English](serial.md)

Esta API opcional em Python usa o MP3 pronto e as ilustrações locais. Ela dispensa chamadas a serviços de geração de voz ou imagem. O quadro traz o título Monlevade e a abertura em português. A interface de linha de comando com JSON continua independente.

Com Python 3.11 ou superior, FFmpeg (libx264, AAC, mov_text) e FFprobe no PATH, execute `python -m pip install -e ".[serial]"` na raiz do repositório. Use uma fonte TrueType com acentos.

## Preparar um capítulo

Para um exemplo de 30 segundos, coloque estes arquivos em uma pasta chamada `C01`.

- `C01.mp3` contém a narração completa com as pausas. O nome sem extensão deve ser igual ao da pasta.
- `fonte.json` contém `{"duracao_ms": 30000}`. Informe a duração real. O áudio decodificado admite diferença de até 50 ms.
- `legendas.srt` contém frases curtas em UTF-8 nos tempos do MP3. Evite sobreposições e mudanças de personagem dentro de uma legenda.
- `linha_do_tempo.json` define os blocos de fala em ordem, com tempos inteiros em milissegundos. Os números das cenas devem ser positivos e nunca diminuir.

```json
{"blocos": [
  {"inicio_ms": 0, "fim_ms": 9300, "cena": 1, "personagem": "NARRADOR", "voz": "reader1"},
  {"inicio_ms": 9600, "fim_ms": 30000, "cena": 2, "personagem": "LIA", "voz": "reader2"}
]}
```

Coloque suas imagens e a fonte nos caminhos do exemplo. Informe ao menos uma ilustração por cena e escolha explicitamente a substituta quando faltar uma imagem.

```python
from pathlib import Path
from mme.serial import encode

record = encode(
    folder=Path("C01"), output=Path("out/C01.mp4"),
    images={"street": "art/street.jpg", "room": "art/room.jpg"},
    artwork={1: ["street"], 2: ["room", "street"]},
    portraits={"LIA": ("room", (.35, .45), .52)},
    font="art/DejaVuSans-Bold.ttf", levels={"reader2": -2.0},
    number=1, title="Um encontro", fps=12,
    focus={"room": [(.35, .45), (.65, .42)]},
)
print(record)
```

- Cada chave de imagem identifica um arquivo. O motor alterna as imagens de uma cena em planos de cerca de dez segundos. Os pontos de foco são frações da imagem a partir do canto superior esquerdo.
- Cada retrato indica a imagem, o centro normalizado e a fração do recorte em (0, 1]. Use como chave o nome exato de quem fala. Sem retrato, aparecem o nome e um detalhe da cena. A maior sobreposição de tempo determina quem fala em cada legenda.
- O ganho por voz usa o identificador da voz e vai de −12 a +12 dB. O padrão é 0 dB. Confira a mixagem de ouvido antes de publicar.
- Para comparar fotos, passe `boards={2: {"photos": [("room", (.4, .5)), ("street", (.5, .5))], "points": [((110, 75), (450, 90))]}}`. Os pontos representam pixels no painel de 708 × 396. As comparações aparecem nos planos de índice 1, 4, 7 e assim por diante, contando a partir de zero, se a cena tiver essa configuração.

## Executar e retomar

Chame `encode` uma vez por capítulo com um destino exclusivo. Use `notify(frame, total)` para acompanhar cada minuto de vídeo e `preview(frame, rgb, fps)` para coletar amostras. A saída é H.264 em 960 × 540 com AAC mono, marcadores de cena, texto no quadro e uma faixa de legendas em português desativada por padrão.

Antes de salvar, o motor confere a quantidade e os tempos dos quadros, o início e o fim do áudio, os tempos das legendas e a quantidade de cenas. A tolerância é de um quadro. Mantenha o arquivo `.verified.json` junto do vídeo. Com os mesmos parâmetros, fontes, renderizador e tamanho do MP4, uma nova chamada retorna o relatório salvo. Essa verificação não detecta alterações que preservem o tamanho do vídeo. Se os insumos mudaram ou falta o relatório, escolha outro destino. Um capítulo interrompido recomeça do início.

Execute `python -m unittest discover -s tests -p test_serial.py` para testar os tempos e uma renderização de dois segundos. Esta última exige os pacotes opcionais, codificação MP3 e uma fonte. Defina `MME_FONT` se necessário.
