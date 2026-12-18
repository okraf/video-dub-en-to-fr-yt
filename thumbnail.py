#!/usr/bin/env python3
"""
Génère une vignette YouTube (1280x720) pour un mp3 doublé.
Brique indépendante, ne touche pas au reste du pipeline.

Sans thème : fond beige, titre et sous-titre centrés en capitales (League
Spartan). Avec --theme (voir theme.example.json) : fond image ou couleur,
polices, filet d'accent, forme d'onde décorative, logo, crédit.

Titre/sous-titre : --title/--subtitle, sinon extraits du nom de fichier.
Motif reconnu : "Préfixe N - Sujet.fr.mp3" (ex. "Cours Chapitre 3 - Les
bases.fr.mp3" -> titre "Cours Chapitre 3", sous-titre "Les bases"). Sans
numéro, "Préfixe - Sujet" est aussi reconnu. Sinon, le nom de fichier
entier sert de titre.

Usage :
  python3 thumbnail.py "io/ma_video.fr.mp3"
  python3 thumbnail.py "io/ma_video.fr.mp3" --theme local/theme.json \\
      --title "Titre" --subtitle "Sous-titre" --credit "Source : ..."
"""

import argparse
import re
from pathlib import Path

import theme as th

NUMBERED_RE = re.compile(r"^(.+?)\s+(\d+)\s*-\s*(.+?)\.(?:fr\.mp3|fr\.youtube\.mp4|mp4)$")
TITLED_RE = re.compile(r"^(.+?)\s*-\s*(.+?)\.(?:fr\.mp3|fr\.youtube\.mp4|mp4)$")
SUFFIX_RE = re.compile(r"\.(fr\.mp3|fr\.youtube\.mp4|mp4)$")


def parse_title(path: Path):
    m = NUMBERED_RE.match(path.name)
    if m:
        prefix, num, subject = m.groups()
        return f"{prefix} {num}", subject
    m = TITLED_RE.match(path.name)
    if m:
        title, subject = m.groups()
        return title, subject
    return SUFFIX_RE.sub("", path.name), ""


def render_thumbnail(t, title, subtitle, credit, out_path):
    img = th.background(t["background"], t["size"])
    th.static_wave(img, t["wave"])
    th.draw_text_block(img, t["text"], title, subtitle)
    th.paste_logo(img, t["logo"])
    th.draw_credit(img, t["credit"], credit)
    img.convert("RGB").save(out_path)
    print(f"✅ {out_path}")


def main():
    parser = argparse.ArgumentParser(description="Génère une vignette YouTube à partir d'un mp3 doublé.")
    parser.add_argument("source", help="chemin du mp3 .fr.mp3")
    parser.add_argument("--theme", help="fichier de thème JSON (voir theme.example.json)")
    parser.add_argument("--title")
    parser.add_argument("--subtitle")
    parser.add_argument("--credit")
    parser.add_argument("--out", help="fichier de sortie (défaut : <nom>.thumbnail.png)")
    args = parser.parse_args()

    src = Path(args.source)
    title, subtitle = parse_title(src)
    title = args.title or title
    subtitle = args.subtitle if args.subtitle is not None else subtitle
    out = Path(args.out) if args.out else src.with_name(SUFFIX_RE.sub("", src.name) + ".thumbnail.png")
    render_thumbnail(th.load(args.theme, "thumbnail"), title, subtitle, args.credit, out)


if __name__ == "__main__":
    main()
