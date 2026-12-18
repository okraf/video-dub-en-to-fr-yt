#!/usr/bin/env python3
"""
Test de rendu "waveform" (vidéo générée à partir d'un mp3 déjà doublé).
Brique indépendante : ne touche pas à dub.py / Dockerfile / docker-compose.yml.
Tourne en local (ffmpeg CLI + numpy + Pillow), pas de Docker nécessaire.

Génère 2 clips de test de 20s à partir du début du mp3 défini dans SRC
ci-dessous (à modifier avant de lancer) :
  - test_style_A_global.mp4 : toutes les barres réagissent au même niveau
    sonore global (silhouette en cloche, forme fixe, hauteur qui pulse).
  - test_style_B_bands.mp4  : chaque barre réagit à sa propre bande de
    fréquence (façon égaliseur), donc les barres bougent indépendamment
    les unes des autres au même instant.

Usage : python3 waveform_test.py
"""

import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

SRC = Path(__file__).parent / "io" / "ma_video.fr.mp3"  # <- mp3 à prévisualiser
OUT_DIR = Path(__file__).parent / "io" / "tests"

DURATION_S = 20
FPS = 24
W, H = 1920, 1080

BG = (240, 236, 220)   # beige
BAR = (93, 110, 64)    # vert olive

N_BARS = 48
BAR_W = 16             # dézoom -20% (était 20)
GAP = 8                # dézoom -20% (était 10)
MIN_H = BAR_W          # hauteur minimale = juste un point rond
MAX_H = 416            # dézoom -20% (était 520)

AUDIO_SR = 44100
FLOOR_DB, CEIL_DB = -50.0, -6.0
ATTACK, RELEASE = 0.6, 0.15


def load_pcm(path, duration_s):
    cmd = [
        "ffmpeg", "-y", "-i", str(path), "-t", str(duration_s),
        "-f", "s16le", "-acodec", "pcm_s16le", "-ar", str(AUDIO_SR), "-ac", "1",
        "pipe:1",
    ]
    raw = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=True).stdout
    return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0


def load_pcm_range(path, start_s, duration_s):
    cmd = [
        "ffmpeg", "-y", "-ss", str(start_s), "-i", str(path), "-t", str(duration_s),
        "-f", "s16le", "-acodec", "pcm_s16le", "-ar", str(AUDIO_SR), "-ac", "1",
        "pipe:1",
    ]
    raw = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=True).stdout
    return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0


def attack_release(values, attack=ATTACK, release=RELEASE):
    out = np.zeros_like(values)
    prev = 0.0
    for i, v in enumerate(values):
        coeff = attack if v > prev else release
        prev = prev + coeff * (v - prev)
        out[i] = prev
    return out


def rms_envelope(audio, win, n_frames):
    env = np.zeros(n_frames)
    for i in range(n_frames):
        chunk = audio[i * win:(i + 1) * win]
        env[i] = np.sqrt(np.mean(chunk ** 2) + 1e-9) if len(chunk) else 1e-9
    return env


def to_db_norm(env, floor_db=FLOOR_DB, ceil_db=CEIL_DB):
    db = np.clip(20 * np.log10(env + 1e-9), floor_db, ceil_db)
    return np.clip((db - floor_db) / (ceil_db - floor_db), 0, 1)


def band_envelopes(audio, win, n_frames, n_bands, sr, attack=ATTACK, release=RELEASE):
    fft_win = win * 2
    hann = np.hanning(fft_win)
    freqs = np.fft.rfftfreq(fft_win, d=1 / sr)
    edges = np.geomspace(80, 4000, n_bands + 1)
    bin_idx = [int(np.searchsorted(freqs, e)) for e in edges]

    bands = np.zeros((n_frames, n_bands))
    for i in range(n_frames):
        center = i * win + win // 2
        s = max(0, center - fft_win // 2)
        chunk = audio[s:s + fft_win]
        if len(chunk) < fft_win:
            chunk = np.pad(chunk, (0, fft_win - len(chunk)))
        spec = np.abs(np.fft.rfft(chunk * hann))
        for b in range(n_bands):
            lo, hi = bin_idx[b], max(bin_idx[b] + 1, bin_idx[b + 1])
            bands[i, b] = spec[lo:hi].mean() if hi > lo else spec[lo]

    # normalisation min-max par bande (chaque bande a une énergie de base différente)
    smoothed = np.zeros_like(bands)
    for b in range(n_bands):
        smoothed[:, b] = attack_release(bands[:, b], attack, release)
    lo = smoothed.min(axis=0, keepdims=True)
    hi = smoothed.max(axis=0, keepdims=True)
    return np.clip((smoothed - lo) / np.maximum(hi - lo, 1e-6), 0, 1)


def render_frame(heights):
    img = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(img)
    total_w = N_BARS * BAR_W + (N_BARS - 1) * GAP
    x0 = (W - total_w) // 2
    cy = H // 2
    for b, h in enumerate(heights):
        x = x0 + b * (BAR_W + GAP)
        y0 = cy - h / 2
        y1 = cy + h / 2
        draw.rounded_rectangle([x, y0, x + BAR_W, y1], radius=BAR_W / 2, fill=BAR)
    return img


def render_video(heights_per_frame, out_path, src_audio, duration_s=DURATION_S):
    cmd = [
        "ffmpeg", "-y",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
        "-i", "pipe:0",
        "-i", str(src_audio),
        "-t", str(duration_s),
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "fast",
        "-c:a", "aac", "-b:a", "192k",
        "-shortest",
        str(out_path),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)
    for heights in heights_per_frame:
        proc.stdin.write(render_frame(heights).tobytes())
    proc.stdin.close()
    proc.wait()


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    audio = load_pcm(SRC, DURATION_S)
    win = AUDIO_SR // FPS
    n_frames = DURATION_S * FPS

    # --- Style A : niveau global, silhouette en cloche fixe ---
    env = rms_envelope(audio, win, n_frames)
    level = attack_release(to_db_norm(env))
    center = (N_BARS - 1) / 2
    taper = 0.35 + 0.65 * np.exp(-(((np.arange(N_BARS) - center) / (N_BARS / 4)) ** 2))
    heights_a = [MIN_H + (MAX_H - MIN_H) * level[i] * taper for i in range(n_frames)]
    print("[style A] rendu...")
    render_video(heights_a, OUT_DIR / "test_style_A_global.mp4", SRC)

    # --- Style B : bandes de fréquence indépendantes (égaliseur) ---
    bands_norm = band_envelopes(audio, win, n_frames, N_BARS, AUDIO_SR)
    heights_b = [MIN_H + (MAX_H - MIN_H) * bands_norm[i] for i in range(n_frames)]
    print("[style B] rendu...")
    render_video(heights_b, OUT_DIR / "test_style_B_bands.mp4", SRC)

    print(f"\nOK -> {OUT_DIR}/test_style_A_global.mp4")
    print(f"OK -> {OUT_DIR}/test_style_B_bands.mp4")


if __name__ == "__main__":
    main()
