#!/usr/bin/env python3
"""
Rendu complet de la vidéo YouTube (mp3 doublé -> mp4 avec barres réactives).
Style B (bandes de fréquence indépendantes, façon égaliseur), validé sur les
tests 20s. Brique indépendante de dub.py, réutilise l'analyse audio de
waveform_test.py et l'habillage de theme.py.

Usage :
  python3 waveform_render.py "io/ma_video.fr.mp3"
  python3 waveform_render.py "io/ma_video.fr.mp3" --theme local/theme.json \\
      --title "Titre de l'épisode" --subtitle "Partie 1"
  python3 waveform_render.py "io/ma_video.fr.mp3" --start 60 --duration 20 \\
      --out io/apercu.mp4          # aperçu de 20 s avant un rendu complet

Le fond, le titre et le logo sont fixes (dessinés une fois) ; seules les
barres bougent. Pour plusieurs fichiers, lancer plusieurs commandes.
"""

import argparse
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

import theme as th
import waveform_test as wt
from thumbnail import parse_title


def output_path(src: Path) -> Path:
    return src.with_name(src.name.replace(".fr.mp3", ".fr.youtube.mp4"))


def base_frame(t, title, subtitle, credit):
    img = th.background(t["background"], t["size"])
    th.draw_text_block(img, t["text"], title, subtitle)
    th.paste_logo(img, t["logo"])
    th.draw_credit(img, t["credit"], credit)
    return np.asarray(img.convert("RGB")).astype(np.float32)


def render(src, out, t, title, subtitle, credit, start=0.0, duration=None):
    total = float(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(src)]).strip())
    duration = min(duration or total, total - start)
    fps = t["fps"]
    W, H = t["size"]
    bars = t["bars"]
    n = bars["count"]

    print(f"[render] {src.name} : {duration/60:.1f} min à partir de {start:.0f} s")
    t0 = time.time()
    audio = wt.load_pcm_range(src, start, duration)
    win = wt.AUDIO_SR // fps
    n_frames = int(duration * fps)
    n_bands = (n + 1) // 2 if bars.get("mirror") else n
    print("[render] enveloppes par bande de fréquence...")
    env = wt.band_envelopes(audio, win, n_frames, n_bands, wt.AUDIO_SR,
                            bars.get("attack", wt.ATTACK), bars.get("release", wt.RELEASE))

    base = base_frame(t, title, subtitle, credit)
    xs, cy = th.bar_geometry(bars)
    color = th.rgba(bars["color"])
    # zone des barres seulement : le reste de l'image ne change jamais
    y_lo = max(0, int(cy - bars["max_h"] / 2) - 2)
    y_hi = min(H, int(cy + bars["max_h"] / 2) + 3)
    band = base[y_lo:y_hi]
    out_img = base.astype(np.uint8)

    cmd = ["ffmpeg", "-y", "-loglevel", "error",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps), "-i", "pipe:0",
           "-ss", str(start), "-t", str(duration), "-i", str(src),
           "-map", "0:v", "-map", "1:a",
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "medium", "-crf", "18", "-tune", "animation",
           "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(out)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for i in range(n_frames):
        v = env[i]
        if bars.get("mirror"):
            v = th.mirror_heights(v, n)
        heights = bars["min_h"] + (bars["max_h"] - bars["min_h"]) * v
        f = band.copy()
        th.draw_bars_np(f, bars, heights, xs, cy - y_lo, color)
        out_img[y_lo:y_hi] = np.clip(f + 0.5, 0, 255).astype(np.uint8)
        proc.stdin.write(out_img.tobytes())
        if i and i % (fps * 300) == 0:
            el = time.time() - t0
            print(f"  {i/fps/60:.0f} min rendues ({el/60:.1f} min écoulées, fin dans ~{el*(n_frames/i-1)/60:.0f} min)", flush=True)
    proc.stdin.close()
    proc.wait()
    print(f"✅ {out.name} ({(time.time()-t0)/60:.1f} min)\n")


def main():
    ap = argparse.ArgumentParser(description="Génère la vidéo YouTube (barres réactives) à partir d'un mp3 doublé.")
    ap.add_argument("source", help="chemin du mp3 .fr.mp3")
    ap.add_argument("--theme", help="fichier de thème JSON (voir theme.example.json)")
    ap.add_argument("--title", help="titre affiché (défaut : tiré du nom de fichier si le thème affiche un titre)")
    ap.add_argument("--subtitle", default=None)
    ap.add_argument("--credit", default=None, help="crédit de la source, si le thème le place")
    ap.add_argument("--start", type=float, default=0.0, help="début en secondes (aperçu)")
    ap.add_argument("--duration", type=float, default=None, help="durée en secondes (aperçu)")
    ap.add_argument("--out", help="fichier de sortie (défaut : <nom>.fr.youtube.mp4)")
    args = ap.parse_args()

    src = Path(args.source)
    if not src.exists():
        print(f"Fichier introuvable : {src}")
        sys.exit(1)
    out = Path(args.out) if args.out else output_path(src)
    if out.exists() and not args.out:
        print(f"[skip] {out.name} existe déjà.")
        return
    t = th.load(args.theme, "video")
    title, subtitle = args.title, args.subtitle
    if title is None and t["text"]:
        title, sub = parse_title(src)
        subtitle = subtitle if subtitle is not None else sub
    render(src, out, t, title, subtitle or "", args.credit, args.start, args.duration)


if __name__ == "__main__":
    main()
