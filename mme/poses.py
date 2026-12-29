"""Poses vetoriais para animação limitada. Pontos no espaço da arte de origem."""

from dataclasses import dataclass
from math import cos, pi

from .comic import Panel


@dataclass(frozen=True)
class Camera:
    width: int
    height: int
    frames: int
    zoom: tuple[float, float]
    focus: tuple[float, float]

    def project(self, i: int, x: float, y: float) -> tuple[float, float]:
        """Espelha o recorte central 16:9 e a trajetória do filtro zoompan."""
        k = min(i / max(1, round((self.frames - 1) * 0.83)), 1)
        z = self.zoom[0] + (self.zoom[1]-self.zoom[0])*(1-cos(pi*k))/2
        scale = max(1920 / self.width, 1080 / self.height)
        x = (x-self.width/2)*scale + 960
        y = (y-self.height/2)*scale + 540
        w, h = int(1920/z), int(1080/z)
        left = int(max(0, min(1920-w, self.focus[0]*1920 - 960/z)))
        top = int(max(0, min(1080-h, self.focus[1]*1080 - 540/z)))
        return (x-left)*1280/w, (y-top)*720/h


def draw_pose(p: Panel, a, b, cam, i, pose, form):
    """Cada pose usa o centro da feição, raio horizontal, altura e tom de pele."""
    x, y, w, h, skin = pose
    cx, cy = cam.project(i, x, y)
    if not (-80 < cx < 1360 and -40 < cy < 760):
        return

    def draw(path, fill, layer):
        parts = []
        for point in path:
            if isinstance(point, str):
                parts.append(point)
            else:
                u, v = cam.project(i, x+w*point[0], y+h*point[1])
                parts.append(f"{round(u)} {round(v)}")
        p.shape(a, b, " ".join(parts), fill, layer)

    if form == "blink":
        draw(["m", (-1.1, 0), "b", (-1.1, -1.23), (1.1, -1.23), (1.1, 0),
              "b", (1.1, 1.22), (-1.1, 1.22), (-1.1, 0)], skin, 2)
        draw(["m", (-1, -.14), "b", (-.3, .46), (.42, .47), (1, -.12),
              "b", (.56, .71), (-.46, .71), (-1, -.14)], "412529", 3)
    else:
        height = 0.72 if form == "mid" else 1.08
        draw(["m", (-1, -.04), "b", (-.51, -.51), (.59, -.45), (1, -.05),
              "b", (.8, height), (-.5, height), (-1, -.04)], "401D21", 2)
        draw(["m", (-.78, -.05), "b", (-.32, -.3), (.55, -.29), (.8, -.1),
              "b", (.44, .07), (-.33, .09), (-.78, -.05)], "FFF5DD", 3)
        if form == "open":
            draw(["m", (-.37, .53), "b", (-.2, .30), (.24, .26), (.59, .5),
                  "b", (.27, .73), (-.09, .72), (-.37, .53)], "C67368", 3)


def split_speech(text, timed_words, limit=68):
    """Dividir balões sem alterar o texto. Preferir pontuação e tempos reais."""
    words = text.split()
    if len(words) != len(timed_words) or not words:
        return [(0, text)]
    groups = []
    first = 0
    while first < len(words):
        if len(" ".join(words[first:])) <= limit:
            stop = len(words)
        else:
            choices = []
            for j in range(first+1, len(words)):
                chars = len(" ".join(words[first:j]))
                if chars > limit:
                    break
                score = abs(chars-48)
                if words[j-1].endswith((".", "!", "?", ",")):
                    score -= 20
                if len(" ".join(words[j:])) < 16:
                    score += 40
                choices.append((score, j))
            stop = min(choices)[1] if choices else first + 1
        groups.append((timed_words[first]-timed_words[0], " ".join(words[first:stop])))
        first = stop
    return groups

def mouth_pose(character, speaker, samples, *, thought=False, override=None,
               quiet=1080, loud=3960):
    """Pose de um quadro a partir de amostras mono PCM16 e do locutor ativo.

    Retorna None para manter o desenho de repouso. A correção manual só se
    aplica a uma fala audível do personagem em quadro.
    """
    if not character or speaker != character or thought or not len(samples):
        return None
    if not 0 <= quiet < loud:
        raise ValueError("Limiares de energia inválidos")
    if override not in (None, "closed", "mid", "open"):
        raise ValueError("Pose inválida")
    energy = sum(int(s) ** 2 for s in samples) / len(samples)
    if energy <= quiet ** 2 or override == "closed":
        return None
    return override or ("open" if energy > loud ** 2 else "mid")
