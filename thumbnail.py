#!/usr/bin/env python3
"""
Génère une vignette YouTube (1280x720) à partir du nom du fichier vidéo,
aux couleurs du thème Perceval (fond beige, texte brun/vert olive).
Brique indépendante, ne touche pas au reste du pipeline.

Titre extrait du nom de fichier : "CISSP Domaine 1 - Security and Risk
Management.fr.mp3" -> titre "CISSP DOMAINE 1", sous-titre "SECURITY AND
RISK MANAGEMENT".

Usage :
  python3 thumbnail.py                                   # Domaine 1 (défaut)
  python3 thumbnail.py "io/CISSP Domaine 2 - Asset Security.fr.mp3"

Pour plusieurs fichiers, lancer plusieurs commandes (au besoin en parallèle).
"""

import argparse
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

IO_DIR = Path(__file__).parent / "io"
W, H = 1280, 720
BG = (240, 236, 220)             # beige Perceval
TITLE_COLOR = (77, 69, 43)       # brun olive (logo Perceval)
SUBTITLE_COLOR = (93, 110, 64)   # vert olive (barres)

FONT_PATH = str(Path(__file__).parent / "fonts" / "LeagueSpartan-Bold.ttf")

TITLE_RE = re.compile(r"CISSP Domaine (\d+) - (.+?)\.(?:fr\.mp3|fr\.youtube\.mp4|mp4)$")
SUFFIX_RE = re.compile(r"\.(fr\.mp3|fr\.youtube\.mp4|mp4)$")


def parse_title(path: Path):
    m = TITLE_RE.match(path.name)
    if m:
        num, name = m.groups()
        return f"CISSP DOMAINE {num}", name.upper()
    return "CISSP", SUFFIX_RE.sub("", path.name).upper()


def fit_font(draw, text, max_width, start_size, min_size=24):
    size = start_size
    while size > min_size:
        font = ImageFont.truetype(FONT_PATH, size)
        if draw.textbbox((0, 0), text, font=font)[2] <= max_width:
            return font
        size -= 2
    return ImageFont.truetype(FONT_PATH, min_size)


def render_thumbnail(title, subtitle, out_path):
    img = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(img)
    max_w = W - 2 * 100

    title_font = fit_font(draw, title, max_w, 110)
    subtitle_font = fit_font(draw, subtitle, max_w, 56)

    t_bbox = draw.textbbox((0, 0), title, font=title_font)
    s_bbox = draw.textbbox((0, 0), subtitle, font=subtitle_font)
    t_h, s_h = t_bbox[3] - t_bbox[1], s_bbox[3] - s_bbox[1]
    gap = 30
    y = (H - (t_h + gap + s_h)) // 2

    t_w = t_bbox[2] - t_bbox[0]
    draw.text(((W - t_w) // 2, y - t_bbox[1]), title, font=title_font, fill=TITLE_COLOR)

    y2 = y + t_h + gap
    s_w = s_bbox[2] - s_bbox[0]
    draw.text(((W - s_w) // 2, y2 - s_bbox[1]), subtitle, font=subtitle_font, fill=SUBTITLE_COLOR)

    img.save(out_path)
    print(f"✅ {out_path}")


def main():
    parser = argparse.ArgumentParser(description="Génère une vignette YouTube (thème Perceval) à partir d'un mp3 doublé.")
    parser.add_argument("source", nargs="?", help="chemin du mp3 .fr.mp3 (défaut : Domaine 1)")
    args = parser.parse_args()

    src = Path(args.source) if args.source else IO_DIR / "CISSP Domaine 1 - Security and Risk Management.fr.mp3"
    title, subtitle = parse_title(src)
    out = src.with_name(SUFFIX_RE.sub("", src.name) + ".thumbnail.png")
    render_thumbnail(title, subtitle, out)


if __name__ == "__main__":
    main()
