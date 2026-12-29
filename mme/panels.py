"""Static comic spreads with independent portrait crops and diagonal gutters."""

from dataclasses import dataclass
from pathlib import Path
import subprocess

from .lettering import Style


@dataclass(frozen=True)
class View:
    image: Path
    crop: tuple[int, int, int]  # left, top, width in source pixels


@dataclass(frozen=True)
class Projection:
    left: int
    top: int
    scale: float
    origin: int
    end: int
    tilt: int

    def project(self, x, y):
        """Map an original feature to this panel, returning None when clipped."""
        u = (x-self.left)*self.scale + self.origin
        v = (y-self.top)*self.scale
        offset = self.tilt*(2*v/720-1)
        if 0 <= v < 720 and self.origin+offset <= u < self.end+offset:
            return u, v
        return None


def spread(views: list[View], path: Path, *, tilt=55, style=Style(), height=720):
    """Render a reusable still and return one face projection per input."""
    if len(views) not in (2, 3) or type(tilt) is not int or abs(tilt) > 120:
        raise ValueError("Use two or three views and tilt between -120 and 120")
    if height not in (720, 1080) or path.suffix.lower() != ".png":
        raise ValueError("Expected a PNG target at 720p or 1080p")
    ratio = height / 720
    width = height*16//9
    bounds = [round(i*1280/len(views)) for i in range(len(views)+1)]
    params = ["ffmpeg", "-v", "error", "-n", "-nostdin", "-filter_complex_threads", "1"]
    graph, maps = [], []
    for i, view in enumerate(views):
        x, y, w = view.crop
        if not all(type(v) is int and v >= 0 for v in (x, y, w)) or w == 0:
            raise ValueError("Invalid source crop")
        start, stop = bounds[i:i+2]
        scale = (stop-start)/w
        maps.append(Projection(x, y, scale, start, stop, tilt))
        params += ["-i", str(view.image.resolve())]
        # Fit uniformly before shifting the selected window onto the canvas.
        dx = round((start-x*scale)*ratio)
        dy = round(y*scale*ratio)
        graph.append(f"[{i}:v]format=gbrp,scale=w=round(iw*{scale*ratio}):h=-1,"
                     f"pad=iw+{width}:ih+{height}:{max(dx,0)}:0,"
                     f"crop={width}:{height}:{max(-dx,0)}:{dy},setsar=1[v{i}]")
        if i:
            prev = "v0" if i == 1 else f"pair{i-1}"
            line = f"X-({start*ratio}+({tilt*ratio})*(2*Y/H-1))"
            graph.append(f"[{prev}][v{i}]blend=all_expr='if(lt({line},0),A,B)'[pair{i}]")
    stream = f"pair{len(views)-1}"
    if style.dots:
        # Fixed in page space. Text is laid down after this pass.
        strength = style.dots
        expr = (f"1-{strength}*clip(2.5-hypot(mod(X/{ratio},9)-4,"
                f"mod(Y/{ratio},9)-4),0,1)")
        graph.append(f"[{stream}]geq=r='r(X,Y)*({expr})':g='g(X,Y)*({expr})':"
                     f"b='b(X,Y)*({expr})'[print]")
        stream = "print"
    for i, edge in enumerate(bounds[1:-1]):
        line = f"abs(X-({edge*ratio}+({tilt*ratio})*(2*Y/H-1)))"
        for label, colour, radius in (("ink", style.ink, 10), ("paper", style.paper, 5)):
            if len(colour) != 6 or any(c not in "abcdefABCDEF0123456789" for c in colour):
                raise ValueError("Invalid gutter colour")
            graph.append(f"color=c=0x{colour}:s={width}x{height}:d=1,format=gbrp[c{i}{label}]")
            graph.append(f"[{stream}][c{i}{label}]blend=shortest=1:all_expr="
                         f"'if(lt({line},{radius*ratio}),B,A)'[edge{i}{label}]")
            stream = f"edge{i}{label}"
    subprocess.run([*params, "-filter_complex", ";".join(graph), "-map", f"[{stream}]",
                    "-frames:v", "1", "-update", "1", str(path.resolve())], check=True)
    return maps
