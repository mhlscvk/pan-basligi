"""Pan başlığı gövdesi: üstü açık, dört yan duvarlı ve tabanlı alüminyum kutu.

Parametreler (mm): length, width, height (dış zarf), wall (duvar ve taban kalınlığı).
Model (SysML v2) bu değerlerin sahibidir; bu dosya yalnızca onlardan geometri üretir.
"""
from build123d import Align, Box, Pos


def build(p):
    length, width, height, wall = p["length"], p["width"], p["height"], p["wall"]
    if min(length, width, height) <= 2 * wall:
        raise ValueError("Duvar kalınlığı zarfa göre çok büyük")
    outer = Box(length, width, height, align=(Align.CENTER, Align.CENTER, Align.MIN))
    cavity = Pos(0, 0, wall) * Box(length - 2 * wall, width - 2 * wall, height - wall,
                                   align=(Align.CENTER, Align.CENTER, Align.MIN))
    return outer - cavity
