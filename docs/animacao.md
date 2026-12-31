# Camadas e letreiramento

[English](animation.md) · **Português do Brasil** · [Início](../README.pt-BR.md)

## Dois exemplos independentes

Execute na raiz do repositório, com FFmpeg e FFprobe no PATH. O motor usa a opção `-/filter_complex` para ler o arquivo de filtros. Os testes usaram FFmpeg 9.0.1, libass e libx264. Os exemplos geram desenhos vetoriais originais e exigem caminhos livres. Para reaproveitar os roteiros, execute só os comandos `mme` com novos nomes de MP4.

```powershell
python -m examples.observatory
python -m mme out/observatory/demo.json -o out/observatory/sky.mp4
python -m mme out/observatory/demo.json --verify out/observatory/sky.mp4
python -m examples.lettering
python -m mme out/lettering-720/chart.json -o out/lettering-720/page.mp4
python -m mme out/lettering-1080/chart.json -o out/lettering-1080/page.mp4
```

No [observatório](../examples/observatory.py), o telescópio gira em torno de uma articulação no terraço em movimento. A cidade ao fundo se desloca a 23% da velocidade do terraço. O [teste de letreiramento](../examples/lettering.py) compara caixas de narração, falas, pensamentos e onomatopeias em português nas duas resoluções.

## Uma peça móvel

Salve este exemplo reduzido junto das artes do observatório. O arquivo `demo.json` gerado contém a montagem completa.

```json
{
  "version": 1,
  "height": 720,
  "fps": 24,
  "shots": [{
    "image": "sky.png",
    "end_ms": 4000,
    "camera": [{"frame": 0, "x": -84, "y": 0}, {"frame": 95, "x": 84, "y": 0}],
    "layers": [{
      "image": "scope.png",
      "depth": 3,
      "anchor": [0.4, 0.5],
      "parallax": 1,
      "start_frame": 0,
      "end_frame": 96,
      "keyframes": [
        {"frame": 0, "x": 640, "y": 365, "rotation": 3, "scale": 1},
        {"frame": 26, "x": 640, "y": 365, "rotation": -32, "ease": "hold"},
        {"frame": 48, "x": 640, "y": 365, "rotation": -32},
        {"frame": 95, "x": 640, "y": 365, "rotation": -19}
      ]
    }]
  }]
}
```

- As coordenadas usam uma tela de 1280 × 720. O campo `height` aceita 720 ou 1080. A escala é uniforme e o eixo y cresce de cima para baixo.
- O fundo mantém seu próprio `zoom` e `focus`. As camadas PNG aparecem sobre ele, em ordem crescente de `depth`. Empates seguem a ordem do roteiro. O ASS fica por cima.
- `anchor` indica o pivô em frações da largura e da altura do PNG. O padrão é o centro. Cada quadro-chave define a posição do pivô, a escala uniforme (padrão 1) e a rotação horária em graus (padrão 0). Use 360 para uma volta completa.
- Os quadros de cada plano começam em zero. O intervalo inclui o início e exclui o fim. O padrão é o plano inteiro. Os quadros-chave devem ser estritamente crescentes e estar dentro desse intervalo. A primeira e a última poses se mantêm nas extremidades.
- `ease` determina o movimento até o próximo quadro-chave. Use `smooth` para suavização por cosseno, `linear` para velocidade constante e `hold` para pausa seguida de mudança instantânea. O padrão é `smooth`.
- A trilha opcional `camera` desloca as camadas PNG. A posição de cada peça é reduzida pelo deslocamento da câmera multiplicado por `parallax`, cujo padrão é 1. Use 0 para instrumentos fixos. Peças conectadas devem compartilhar o mesmo fator e ter pivôs alinhados.
- Para desenhos gerados pelo programa, `Panel.sprite(path, width, height)` converte as formas ASS do instante inicial em PNG transparente.

## Dar profundidade a uma única ilustração

Uma ilustração plana pode se mover como se tivesse volume (2.5D). O `mme.depth` recorta as figuras, pinta o cenário atrás delas e mede a profundidade de cada ponto. Depois o renderizador desliza os pontos próximos e distantes em velocidades diferentes.

```powershell
python -m pip install -e ".[depth]" "torch==2.9.1"
python -m mme.depth local/scene.jpg -o local/scenes --depth-model local/models/depth_anything_v2_vits_dynamic.onnx --matte-model local/models/isnet-general-use.onnx --fill-model local/models/big-lama.pt
```

Baixe os modelos por conta própria: [Depth Anything V2 Small](https://github.com/fabio-sim/Depth-Anything-ONNX/releases/tag/v2.0.0), [IS-Net general use](https://github.com/danielgatis/rembg/releases/tag/v0.0.0) e [LaMa](https://github.com/Sanster/models/releases/tag/add_big_lama). Eles rodam na CPU e a arte não sai da sua máquina. Prepare cada imagem uma vez. Sem `--fill-model` não é preciso instalar o PyTorch, mas o cenário atrás das figuras vira um borrão que aparece em movimentos maiores. O arquivo do LaMa precisa de `torch.jit.load`, que o PyTorch 2.16 não tem mais. Testado com a versão 2.9.1.

```json
{"image": "scene.jpg", "end_ms": 6000, "zoom": [1.1, 1.15],
 "parallax": {"scene": "scenes/scene", "move": [0.05, 0, 0.025], "pivot": 0.4, "defocus": 0}}
```

- `move` é o percurso do início ao corte em x, em y e em direção à cena, como fração da imagem. A faixa comum vai de 0,02 a 0,06. A velocidade é constante.
- `pivot` é a profundidade que acompanha a câmera comum, de 0 (longe) a 1 (perto). Use a profundidade de quem fala para manter a cauda do balão na boca.
- `defocus` desfoca o que está além do pivô, em pixels de uma imagem com 1280 de largura.
- `parallax.moves(shots, views)` preenche esses campos a partir da saída de `variety.framings` e deixa folga nas bordas.

Confira `plate.png` e `front.png`. Um objeto que o recorte não pegou fica no cenário e entorta um pouco no contorno. Para corrigir, chame `mme.depth.prepare` no Python com `solid_areas`, uma lista de polígonos em frações do painel que pertencem ao primeiro plano. `far_areas` devolve ao cenário as figuras distantes que o recorte pegou pela metade. Também dá para reduzir `move`, passar `depth_scale` abaixo de 1 para `moves` ou deixar essa imagem sem `parallax`.

## Associar a fala ao personagem certo

Este trecho usa as imagens dos robôs na pasta do teste de letreiramento. Use `duo.png` como imagem do plano e `duo.ass` como sobreposição. Os tempos são locais, em milissegundos.

```python
from pathlib import Path
from mme.comic import Panel
from mme.lettering import Style
from mme.panels import View, spread

style = Style(dots=0.12, size=35, margin=44)
left, right = spread(
    [View(Path("bot0.png"), (80, 0, 640)), View(Path("bot1.png"), (80, 0, 640))],
    Path("duo.png"), tilt=55, style=style
)
faces = {"Lia": left.project(400, 357), "Beto": right.project(400, 357)}
faces = {key: pt for key, pt in faces.items() if pt is not None}
p = Panel(3000, style)
p.frame()
p.caption(0, 3000, "Estação orbital")
p.dialogue(0, 1500, "Lia", "Você também ouviu esse barulho?", faces)
p.effect(600, 2400, 1124, 97, "CRÁ!", 61)
p.dialogue(1500, 3000, "Beto", "Será que foi a antena?", faces, thought=True)
p.save(Path("duo.ass"))
```

`View` recebe a borda esquerda, o topo e a largura do recorte em pixels da fonte. A altura segue a proporção do painel. Deixe arte suficiente dos dois lados para a diagonal. `spread` aceita dois ou três recortes. Use inclinação zero para divisórias verticais. `Style.dots` ajusta a intensidade da retícula de 0 a 1 antes da aplicação do texto.

Informe as posições das bocas visíveis por identificador do personagem. Omita pontos que a projeção devolva como `None`. Em aproximações, use `Camera.project` no meio da fala. Se faltar o personagem, a caixa mostra o nome sem cauda. Use `label` para mudar o nome impresso sem mudar o identificador. Para falas longas, use `split_speech` com os tempos originais das palavras.

O cálculo de largura é aproximado. Revise as falas longas quando mudar de fonte. Os exemplos usam Arial, Impact e Consolas disponíveis no sistema. O repositório não distribui fontes. As licenças de uso são as dos respectivos fornecedores.
