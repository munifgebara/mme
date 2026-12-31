# Monlevade Motion Engine

[English](README.md) · **Português do Brasil**

Motor de animação limitada para quadrinhos narrados. Um roteiro JSON define cortes em milissegundos, enquadramentos e camadas gráficas. Python organiza os planos. FFmpeg processa as imagens, codifica cada trecho e monta o episódio com uma única faixa de narração.

[Gere uma série a partir do áudio sincronizado](docs/serial.pt-BR.md) com o renderizador opcional em Python. Ele inclui retratos, legendas no quadro e navegação por cena.

## Manter o visual dos primeiros capítulos

Para os próximos episódios, use o renderizador local original em 1280 × 720 a 24 fps. Gere a narração separadamente no Colab e importe os tempos com `mme.aligned.read_aligned(path, duration_ms)`. Cada bloco recebe suas próprias palavras pelo identificador. Use `split_cues(row, limit=54)` para falas e `split_cues(row, limit=83)` para narração. A função retorna início e fim absolutos em milissegundos e o texto. Subtraia o início do plano apenas para a camada ASS. Vincule o balão ao identificador do personagem e use uma legenda com nome se faltar uma posição confiável.

Monte os planos com `Panel` e salve o resultado de `classic_script(shots, audio, subtitles, duration_ms)` como JSON junto aos arquivos referenciados. O último corte acompanha a duração do áudio, incluindo o silêncio final. Renderize com `python -m mme episodio.json -o out/episodio.mp4 -j 2` e confira com `python -m mme episodio.json --verify out/episodio.mp4`. A escolha automática usa a CPU quando o NVENC não inicia. O renderizador original dispensa pacotes opcionais do Python.

Use `python -m mme episodio.json --verify out/episodio.mp4 --json` para obter um relatório com dimensões, codec, total de quadros e cenas, desvio de tempo e níveis de áudio. Ele omite os caminhos locais e as falas.

Antes da entrega, adicione `--decode` ao comando com `--verify` para decodificar todos os quadros e o áudio esperado. A verificação detecta pacotes danificados mesmo quando os metadados parecem corretos.

`split_cues` corta primeiro na pontuação. Sem ela, mantém conectivos como “da” e “uma” junto da palavra seguinte. `Panel.narration(inicio, fim, texto)` desenha uma caixa baixa do tamanho do texto, que deixa mais da arte à vista do que uma caixa de largura total.

### Reusar imagens sem parecer estático

`mme.variety.schedule(quantidade, imagens, hold=3)` mantém a ordem da história e muda de imagem depois de alguns planos. `beats(falas, split)` agrupa as legendas em planos de até 8 s, para que um bloco longo de narração tenha mais de um quadro. `framings(planos)` escolhe zoom, foco e deslocamento, compara com os últimos enquadramentos da mesma imagem e deixa a câmera parada nas falas. `repetition(planos_do_roteiro)` informa a maior permanência em uma imagem e os cortes que quase não mudam o quadro. Defina `limit` no plano quando o arquivo for pequeno demais para closes. Projete as âncoras dos personagens com o zoom e o foco escolhidos antes de posicionar os balões.

### Encontrar imagens que faltam

Lista as cenas sem imagem, as cenas longas com poucas imagens e os arquivos menores que 1280 × 720. Os nomes seguem `Cxx-Syy-zz`, com qualquer descrição depois.

```powershell
python -m mme.inventory local/C03/linha_do_tempo.json local/C03/art --chapter 3 --every 90
```

`--every` define os segundos desejados por imagem. Use `--duration-ms` para incluir o silêncio final e `--json` para a saída legível por programas, que inclui nomes de arquivos.

### Entregar uma série local

Mantenha os MP4 aprovados e a lista de reprodução na mesma pasta. Informe os episódios na ordem desejada e use um nome novo para cada exportação.

```python
from mme.collection import checksums, playlist

itens = [("out/01.mp4", "01 · Abertura", 12000), ("out/02.mp4", "02 · Volta", 15420)]
playlist(itens, "out/episodios.m3u8")
checksums([item[0] for item in itens], "out/SHA256SUMS")
```

As durações são em milissegundos. Para conferir a integridade após a cópia, execute `sha256sum -c SHA256SUMS` na pasta copiada.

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
python -m mme examples/demo.json --verify out/demo.mp4
python -m unittest discover -s tests -v
```

O primeiro comando cria um cartão de teste. O segundo valida o roteiro sem renderizar. O terceiro produz um MP4 com dois planos e 96 quadros. O quarto confere o vídeo e o último executa os testes. Use um nome de saída novo a cada tentativa. O parâmetro `-j 4` processa até quatro planos em paralelo.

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
- `fps` aceita inteiros de 1 a 60 e assume 24. A saída padrão é 1280 × 720, H.264, yuv420p. Use `height` igual a 1080 para gerar 1920 × 1080. O recorte central preenche 16:9.
- Cada plano começa no fim do anterior. `end_ms` é o tempo absoluto do corte, exclusivo. O motor arredonda a posição de cada corte para o quadro mais próximo e exige pelo menos um quadro por plano.
- `image` aceita JPG, PNG ou MP4. Um MP4 começa no primeiro quadro, usa só o vídeo e mantém o último quadro se for curto.
- `focus_end` indica o centro final, opcional. A câmera se desloca a partir de `focus` com a mesma suavização do zoom. Exige zoom acima de 1.
- `zoom` define os fatores inicial e final de 1 a 10 para uma imagem. `focus` indica o centro desejado em coordenadas normalizadas após o recorte, limitado às bordas. A câmera usa frações de pixel para suavizar aproximações lentas. Os padrões são [1, 1] e [0.5, 0.5].
- `parallax` dá movimento de profundidade a uma imagem preparada. É opcional. Veja o [guia de animação](docs/animacao.md#dar-profundidade-a-uma-única-ilustração).
- `overlay` é um arquivo ASS opcional com tempos relativos ao início do plano. As formas e falas ficam gravadas na imagem. As fontes instaladas influenciam o desenho. Testado com Arial, Comic Sans MS, Impact e Consolas no Windows.
- `audio` aceita WAV, MP3, FLAC e M4A. A faixa global é codificada em AAC, aparada ou completada com silêncio até o último corte. `subtitles` incorpora o SRT como faixa opcional em português. Ambos são opcionais.

## Animar uma cena

O [guia de camadas, paralaxe, painéis diagonais e letreiramento](docs/animacao.md) explica os campos opcionais `layers` e `camera`. Os exemplos do observatório e dos balões funcionam sem os materiais privados. Para as camadas, use FFmpeg com suporte a `-/filter_complex`.

## Criar um balão

Execute o exemplo a partir da pasta que vai receber o arquivo de sobreposição, com o pacote disponível no caminho do Python.

```python
from pathlib import Path
from mme.comic import Panel

panel = Panel(5000)
panel.frame()
panel.caption(0, 1800, "Na oficina")
panel.dialogue(1900, 4900, "Lia", "Ouviu isso?", {"Lia": (420, 290)})
panel.save(Path("fala.ass"))
```

## Mixar o áudio e verificar a sincronização

Prepare as faixas alinhadas ao instante zero. Para atrasar um efeito, inclua silêncio no começo da faixa. A primeira faixa determina a duração. Os ganhos são em dB. Antes de gravar o WAV PCM16 a 48 kHz, o motor mede o pico em ponto flutuante e rejeita valores iguais ou superiores a 0 dBFS. Escolha um nome novo e indique `mix.wav` em `audio` no roteiro.

```python
from pathlib import Path
from mme.sync import mix_audio

peak = mix_audio([
    (Path("voice.wav"), -1),
    (Path("room.wav"), -12),
    (Path("effects.wav"), -6),
], Path("mix.wav"))
print(f"{peak:.2f} dBFS")
```

Use um SRT em UTF-8. Para ajustar uma fala, edite seus tempos no arquivo. Para deslocar todas, acrescente `"subtitle_offset_ms": 150` ao roteiro, no mesmo nível de `subtitles`. O exemplo atrasa as legendas em 150 ms. Valores negativos antecipam a exibição. O padrão é zero. O leitor indica a primeira entrada vazia, inválida, invertida ou sobreposta. Os tempos ajustados devem caber no vídeo.

O comando `python -m mme roteiro.json --verify filme.mp4` usa o FFprobe para comparar os horários dos quadros, os limites do áudio e cada intervalo de legenda com o roteiro. Um desvio superior a um quadro causa erro. A conferência mede os tempos do arquivo. A revisão do movimento da boca em relação à voz continua manual.

## Organização

| Módulo | Responsabilidade |
| --- | --- |
| `mme.timeline` | Validar a estrutura, localizar mídias e calcular os quadros dos cortes |
| `mme.comic` | Desenhar molduras, balões, caixas de narração e gráficos em ASS |
| `mme.layers` | Animar camadas transparentes, articulações e paralaxe de câmera |
| `mme.depth` e `mme.parallax` | Separar uma imagem em planos de profundidade e deslizá-los (extra opcional `depth`) |
| `mme.panels` e `mme.lettering` | Compor os recortes e vincular falas aos personagens |
| `mme.poses` | Projetar pontos da arte na câmera e desenhar poses de olhos e boca |
| `mme.sync` | Ler SRT, mixar áudio e conferir os tempos do MP4 |
| `mme.render` | Processar planos em paralelo, reutilizar segmentos e montar áudio e legendas |

O diretório `.mme-cache` fica ao lado do vídeo. O conteúdo da imagem e das camadas, os quadros-chave, o overlay e os parâmetros de codificação identificam o segmento. Uma alteração de áudio reaproveita o vídeo. Mudanças nas fontes do sistema ou no FFmpeg exigem nova pasta de saída para evitar reaproveitar quadros antigos.

A versão inicial exige direção por cena. O autor marca os pontos do rosto e prepara as poses e falas antes da montagem. A validação do JSON confere arquivo e extensão. A decodificação de mídia é feita pelo FFmpeg.

## Materiais do livro

Guarde roteiros privados, arte, áudio e cenas em `local/`, ignorado pelo Git. Use `out/` para resultados. Confira os arquivos preparados antes de qualquer publicação. A única mídia publicada é o trecho autorizado em `docs/amostra.mp4`.

[Próximas etapas e critérios de aceite](https://github.com/munifgebara/mme/issues)

## Prévias e codificação

Use `python -m mme examples/demo.json --preview -o out/previa.mp4` para gerar uma cópia em 640 × 360 mantendo os cortes, os quadros e o áudio. A linha de comando testa o NVENC com dois quadros. Use `--encoder libx264` para forçar a CPU ou `--encoder h264_nvenc` para exigir uma GPU compatível. A aceleração se aplica à codificação.

Execute `python -m examples.benchmark` após criar a imagem de demonstração acima. Para medir um roteiro local, execute `python -m examples.benchmark local/script.json --shots 6 --cache`. Omita `--shots` para usar o roteiro inteiro. O teste corta as legendas no último quadro selecionado e usa arquivos temporários.

Cada combinação de resolução e codificador começa com cache vazio e um único processo de codificação por vez. Com `--cache`, o teste repete a montagem sem alterações e depois acrescenta uma legenda temporária em um plano central. Cada linha JSON informa quantos segmentos foram gerados, tempo em segundos, maior pico de memória de um processo FFmpeg em KiB quando disponível, tamanho em bytes e desvio de sincronismo. O tempo inclui a montagem e a inicialização do codificador. A verificação fica fora da medição. O teste inclui NVENC apenas quando a GPU consegue codificar quadros de teste.

## Volume das falas

Use uma faixa de voz isolada em PCM16 mono antes de misturar os efeitos. Informe intervalos em milissegundos, em ordem e sem sobreposição. O [exemplo em Python](README.md#dialogue-levels) mede LUFS e pico verdadeiro por fala. Desconsidere silêncio e amostras abaixo de 400 ms ao escolher o ganho de cada personagem. Os ajustes por emoção e por fala são relativos e têm transições de 12 ms por padrão. Verifique a mixagem codificada com `check_mix`.
