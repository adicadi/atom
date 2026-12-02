"""Create a hand-sketch-style customer drawing (PNG) for testing image intake.

Deliberately omits the design temperature so the agent must ask (CLARIFY step).
Run: python scripts/make_sample_sketch.py
"""
from __future__ import annotations

import math
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parent.parent / "benchmark" / "sample_inputs" / "customer_sketch_dn150.png"


def wobble_circle(d: ImageDraw.ImageDraw, cx: float, cy: float, r: float, width: int = 3) -> None:
    pts = []
    for i in range(0, 361, 4):
        a = math.radians(i)
        rr = r + random.uniform(-1.5, 1.5)
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    d.line(pts, fill=(30, 30, 90), width=width)


def main() -> None:
    random.seed(7)
    img = Image.new("RGB", (1400, 900), (250, 248, 240))
    d = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("segoepr.ttf", 30)  # Segoe Print, handwriting-like
        small = ImageFont.truetype("segoepr.ttf", 24)
    except OSError:
        font = small = ImageFont.load_default()
    for y in range(0, 900, 36):  # notebook lines
        d.line([(0, y), (1400, y)], fill=(215, 225, 240), width=1)
    cx, cy, R = 380, 450, 300
    wobble_circle(d, cx, cy, R)
    wobble_circle(d, cx, cy, R * 212 / 300)
    for k in range(8):
        a = math.radians(22.5 + 45 * k)
        wobble_circle(d, cx + 250 * math.cos(a), cy + 250 * math.sin(a), 22, 2)
    d.line([(cx - R, cy + R + 40), (cx + R, cy + R + 40)], fill=(160, 30, 30), width=2)
    d.text((cx - 60, cy + R + 45), "Ø300 ?", font=small, fill=(160, 30, 30))
    notes = [
        "BLIND FLANGE - need quote",
        "pipe DN 150, mates to EN 1092-1 PN40",
        "medium: saturated steam",
        "design pressure 40 bar",
        "8 holes (as std)",
        "material: P265GH pref.",
        "qty: 8 pcs, 3.1 certs",
        "raised face, std gasket",
    ]
    y = 120
    for n in notes:
        d.text((760, y), n, font=font, fill=(30, 30, 90))
        y += 70
    d.text((760, y + 20), "- Jan, maintenance", font=small, fill=(90, 90, 90))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    img.save(OUT)
    print(OUT)


if __name__ == "__main__":
    main()
