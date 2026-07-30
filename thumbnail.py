#!/usr/bin/env python3
"""
Génère une vignette YouTube (1280x720) à partir du nom du fichier vidéo,
aux couleurs du thème Perceval (fond beige, texte brun/vert olive).
Brique indépendante, ne touche pas au reste du pipeline.

Titre/sous-titre extraits du nom de fichier. Motif reconnu : "Préfixe N -
Sujet.fr.mp3" (ex. "Cours Chapitre 3 - Les bases.fr.mp3" -> titre "COURS
CHAPITRE 3", sous-titre "LES BASES"). Sans numéro, "Préfixe - Sujet" est
aussi reconnu. Sinon, le nom de fichier entier sert de titre.

Usage :
  python3 thumbnail.py "io/ma_video.fr.mp3"

Pour plusieurs fichiers, lancer plusieurs commandes (au besoin en parallèle).
"""

import argparse
import re
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H = 1280, 720
BG = (240, 236, 220)             # beige Perceval
TITLE_COLOR = (77, 69, 43)       # brun olive (logo Perceval)
SUBTITLE_COLOR = (93, 110, 64)   # vert olive (barres)

FONT_PATH = str(Path(__file__).parent / "fonts" / "LeagueSpartan-Bold.ttf")

NUMBERED_RE = re.compile(r"^(.+?)\s+(\d+)\s*-\s*(.+?)\.(?:fr\.mp3|fr\.youtube\.mp4|mp4)$")
TITLED_RE = re.compile(r"^(.+?)\s*-\s*(.+?)\.(?:fr\.mp3|fr\.youtube\.mp4|mp4)$")
SUFFIX_RE = re.compile(r"\.(fr\.mp3|fr\.youtube\.mp4|mp4)$")


def parse_title(path: Path):
    m = NUMBERED_RE.match(path.name)
    if m:
        prefix, num, subject = m.groups()
        return f"{prefix.upper()} {num}", subject.upper()
    m = TITLED_RE.match(path.name)
    if m:
        title, subject = m.groups()
        return title.upper(), subject.upper()
    return SUFFIX_RE.sub("", path.name).upper(), ""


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
    t_bbox = draw.textbbox((0, 0), title, font=title_font)
    t_h = t_bbox[3] - t_bbox[1]

    if subtitle:
        subtitle_font = fit_font(draw, subtitle, max_w, 56)
        s_bbox = draw.textbbox((0, 0), subtitle, font=subtitle_font)
        s_h = s_bbox[3] - s_bbox[1]
        gap = 30
    else:
        s_h = gap = 0

    y = (H - (t_h + gap + s_h)) // 2
    t_w = t_bbox[2] - t_bbox[0]
    draw.text(((W - t_w) // 2, y - t_bbox[1]), title, font=title_font, fill=TITLE_COLOR)

    if subtitle:
        y2 = y + t_h + gap
        s_w = s_bbox[2] - s_bbox[0]
        draw.text(((W - s_w) // 2, y2 - s_bbox[1]), subtitle, font=subtitle_font, fill=SUBTITLE_COLOR)

    img.save(out_path)
    print(f"✅ {out_path}")


def main():
    parser = argparse.ArgumentParser(description="Génère une vignette YouTube (thème Perceval) à partir d'un mp3 doublé.")
    parser.add_argument("source", help="chemin du mp3 .fr.mp3")
    args = parser.parse_args()

    src = Path(args.source)
    # if not src.exists():
    #     print(f"Fichier introuvable : {src}")
    #     sys.exit(1)

    title, subtitle = parse_title(src)
    out = src.with_name(SUFFIX_RE.sub("", src.name) + ".thumbnail.png")
    render_thumbnail(title, subtitle, out)


if __name__ == "__main__":
    main()
