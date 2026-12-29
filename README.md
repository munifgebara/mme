# Monlevade Motion Engine

Motor de animação limitada para quadrinhos narrados. Um roteiro JSON define cortes em milissegundos, enquadramentos e camadas gráficas. Python organiza os planos. FFmpeg processa as imagens, codifica cada trecho e monta o episódio com uma única faixa de narração.

## Erros e acertos · amostra de 15 segundos

[Assistir ao trecho do capítulo 1 com áudio (MP4, 733 KiB)](https://raw.githubusercontent.com/munifgebara/mme/main/docs/amostra.mp4)

Zero tira a mão do mouse. Aos poucos, os pontos começam a aparecer sobre o mapa de Maringá.

O trecho de *O Mistério da Rua Monlevade*, de Munif Gebara Junior, mostra a abertura pré-renderizada em C# e integrada ao piloto pelo MME. O episódio completo e os materiais de produção permanecem privados. [Como o piloto foi produzido](docs/piloto.md).

## Teste local de quatro segundos

Use Python 3.11 ou superior, FFmpeg com libx264 e libass e FFprobe no PATH. A execução a partir da raiz do repositório usa apenas a biblioteca padrão do Python. Não requer chave de API.

```powershell
ffmpeg -v error -f lavfi -i testsrc2=size=1280x720 -frames:v 1 -update 1 examples/chart.png
python -m mme examples/demo.json
python -m mme examples/demo.json -o out/demo.mp4
python -m unittest discover -s tests -v
```

O primeiro comando cria um cartão de teste. O segundo valida o roteiro sem renderizar. O terceiro produz um MP4 com dois planos e 96 quadros. Use um nome de saída novo a cada tentativa. O parâmetro `-j 4` processa até quatro planos em paralelo.

## Roteiro v1

```json
{
  "version": 1,
  "fps": 12,
  "audio": "voz.wav",
  "subtitles": "legendas.srt",
  "shots": [
    {"image": "abertura.mp4", "end_ms": 3000},
    {"image": "cena.jpg", "end_ms": 8000, "focus": [0.35, 0.4],
     "zoom": [1.0, 1.65], "overlay": "fala.ass"}
  ]
}
```

- Todos os caminhos de entrada são relativos ao JSON ou absolutos. Use apenas material local confiável.
- `fps` aceita inteiros de 1 a 60 e assume 24. A saída é 1280 × 720, H.264, yuv420p. O recorte central preenche 16:9.
- Cada plano começa no fim do anterior. `end_ms` é o tempo absoluto do corte, exclusivo. O motor arredonda a posição de cada corte para o quadro mais próximo e exige pelo menos um quadro por plano.
- `image` aceita JPG, PNG ou MP4. Um MP4 começa no primeiro quadro, usa só o vídeo e mantém o último quadro se for curto.
- `zoom` define os fatores inicial e final de 1 a 10 para uma imagem. `focus` indica o centro desejado em coordenadas normalizadas após o recorte, limitado às bordas. Os padrões são [1, 1] e [0.5, 0.5].
- `overlay` é um arquivo ASS opcional com tempos relativos ao início do plano. As formas e falas ficam gravadas na imagem. As fontes instaladas influenciam o desenho. Testado com Arial, Comic Sans MS, Impact e Consolas no Windows.
- `audio` aceita WAV, MP3, FLAC e M4A. A faixa global é codificada em AAC, aparada ou completada com silêncio até o último corte. `subtitles` incorpora o SRT como faixa opcional em português. Ambos são opcionais.

## Criar um balão

Execute o exemplo a partir da pasta que vai receber o arquivo de sobreposição, com o pacote disponível no caminho do Python.

```python
from pathlib import Path
from mme.comic import Panel

panel = Panel(5000)
panel.frame()
panel.caption(0, 1800, "Na oficina")
panel.speech(1900, 4900, "Lia", "Ouviu isso?", right=True)
panel.save(Path("fala.ass"))
```

## Organização

| Módulo | Responsabilidade |
| --- | --- |
| `mme.timeline` | Validar a estrutura, localizar mídias e calcular os quadros dos cortes |
| `mme.comic` | Desenhar molduras, balões, caixas de narração e gráficos em ASS |
| `mme.poses` | Projetar pontos da arte na câmera e desenhar poses de olhos e boca |
| `mme.render` | Processar planos em paralelo, reutilizar segmentos e montar áudio e legendas |

O diretório `.mme-cache` fica ao lado do vídeo. O conteúdo da imagem, do overlay e os parâmetros de codificação identificam o segmento. Uma alteração de áudio reaproveita o vídeo. Mudanças nas fontes do sistema ou no FFmpeg exigem nova pasta de saída para evitar reaproveitar quadros antigos.

A versão inicial exige direção por cena. O autor marca os pontos do rosto e prepara as poses e falas antes da montagem. A validação do JSON confere arquivo e extensão. A decodificação de mídia é feita pelo FFmpeg.

## Materiais do livro

Guarde roteiros privados, arte, áudio e cenas em `local/`, ignorado pelo Git. Use `out/` para resultados. Confira os arquivos preparados antes de qualquer publicação. A única mídia publicada é o trecho autorizado em `docs/amostra.mp4`.

[Próximas etapas e critérios de aceite](https://github.com/munifgebara/mme/issues)
