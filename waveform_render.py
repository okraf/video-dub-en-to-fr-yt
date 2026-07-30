#!/usr/bin/env python3
"""
Rendu complet de la vidéo YouTube (mp3 doublé -> mp4 avec barres réactives).
Style B (bandes de fréquence indépendantes, façon égaliseur), validé sur les
tests 20s. Brique indépendante de dub.py, réutilise sa logique de rendu.

Usage :
  python3 waveform_render.py                          # Domaine 1 (défaut)
  python3 waveform_render.py "io/xxx.fr.mp3"           # un fichier précis

Pour plusieurs fichiers, lancer plusieurs commandes (au besoin en parallèle,
chacune dans son propre process).
"""

import argparse
import subprocess
import sys
import time
from pathlib import Path

import waveform_test as wt

DEFAULT_SRC = wt.SRC  # Domaine 1


def output_path(src: Path) -> Path:
    return src.with_name(src.name.replace(".fr.mp3", ".fr.youtube.mp4"))


def render_one(src: Path):
    out = output_path(src)
    if out.exists():
        print(f"[skip] {out.name} existe déjà.")
        return

    duration_s = float(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(src),
    ]).strip())

    print(f"[render] source : {src.name} ({duration_s/60:.1f} min)")
    t0 = time.time()

    audio = wt.load_pcm(src, duration_s)
    win = wt.AUDIO_SR // wt.FPS
    n_frames = int(duration_s * wt.FPS)

    print("[render] calcul des enveloppes par bande de fréquence...")
    bands_norm = wt.band_envelopes(audio, win, n_frames, wt.N_BARS, wt.AUDIO_SR)
    heights = [wt.MIN_H + (wt.MAX_H - wt.MIN_H) * bands_norm[i] for i in range(n_frames)]

    print(f"[render] {n_frames} frames -> encodage vidéo (ça va prendre plusieurs minutes)...")
    wt.render_video(heights, out, src, duration_s=duration_s)

    print(f"✅ {src.name} -> {out.name} ({(time.time()-t0)/60:.1f} min)\n")


def main():
    parser = argparse.ArgumentParser(description="Génère la vidéo YouTube (barres réactives) à partir d'un mp3 doublé.")
    parser.add_argument("source", nargs="?", help="chemin du mp3 .fr.mp3 (défaut : Domaine 1)")
    args = parser.parse_args()

    src = Path(args.source) if args.source else DEFAULT_SRC
    if not src.exists():
        print(f"Fichier introuvable : {src}")
        sys.exit(1)
    render_one(src)


if __name__ == "__main__":
    main()
