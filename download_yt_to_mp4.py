#!/usr/bin/env python3
"""
Télécharge une vidéo YouTube en MP4 en affichant la progression.

Dépendances:
  pip install -U yt-dlp

Usage:
  python download_yt_to_mp4.py "https://www.youtube.com/watch?v=XXXX"
  python download_yt_to_mp4.py "https://youtu.be/XXXX" -o "videos"
  python download_yt_to_mp4.py "https://youtu.be/d5HV1PBcZII" -o "limitless_3"
"""

import argparse
import os
import sys

try:
    from yt_dlp import YoutubeDL
except ImportError:
    print("Erreur: dépendance manquante. Installe yt-dlp avec: pip install -U yt-dlp", file=sys.stderr)
    raise


def make_progress_hook():
    def hook(d):
        status = d.get("status")
        if status == "downloading":
            # Exemples de clés: _percent_str, _speed_str, _eta_str, downloaded_bytes, total_bytes/total_bytes_estimate
            percent = d.get("_percent_str", "").strip()
            speed = d.get("_speed_str", "").strip()
            eta = d.get("_eta_str", "").strip()
            filename = os.path.basename(d.get("filename", ""))

            parts = [p for p in [percent, f"speed {speed}" if speed else "", f"eta {eta}" if eta else ""] if p]
            line = " | ".join(parts)
            if filename:
                line = f"{filename} :: {line}"

            # Affichage sur une seule ligne (style progress)
            print("\r" + line.ljust(120), end="", flush=True)

        elif status == "finished":
            filename = d.get("filename", "")
            print("\nTéléchargement terminé, post-traitement en cours...")
            if filename:
                print(f"Fichier: {filename}")

        elif status == "error":
            print("\nErreur pendant le téléchargement.", file=sys.stderr)

    return hook


def download(url: str, outdir: str):
    os.makedirs(outdir, exist_ok=True)

    ydl_opts = {
        # Meilleur flux vidéo+audio, en privilégiant MP4 (sinon fallback).
        # Note: si la vidéo n'a pas de combinaison MP4 disponible, yt-dlp peut choisir un autre conteneur.
        "format": "bv*[ext=mp4]+ba[ext=m4a]/b[ext=mp4]/best",
        "outtmpl": os.path.join(outdir, "%(title)s [%(id)s].%(ext)s"),
        "noplaylist": True,
        "progress_hooks": [make_progress_hook()],
        # Afficher moins de logs (la progression vient du hook)
        "quiet": True,
        "no_warnings": True,
        # Plus robuste sur certains réseaux
        "retries": 10,
        "fragment_retries": 10,
        "concurrent_fragment_downloads": 4,
    }

    with YoutubeDL(ydl_opts) as ydl:
        ydl.download([url])


def main():
    parser = argparse.ArgumentParser(description="Télécharger une vidéo YouTube en MP4 avec progression.")
    parser.add_argument("url", help="URL YouTube")
    parser.add_argument("-o", "--outdir", default="downloads", help="Dossier de sortie (défaut: downloads)")
    args = parser.parse_args()

    download(args.url, args.outdir)


if __name__ == "__main__":
    main()