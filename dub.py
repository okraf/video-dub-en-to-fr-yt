#!/usr/bin/env python3
"""
Doublage automatique EN -> FR, 100% local / CPU.

Pipeline en deux phases :

  Phase 1 (relecture) :
    1. ffmpeg   : extraction de l'audio de la vidéo
    2. Whisper  : transcription EN avec timestamps (faster-whisper)
    3. Regroupement des segments Whisper (souvent des fragments) en phrases
       complètes, pour donner à Argos un contexte suffisant
    4. Argos    : traduction EN -> FR (offline)
    5. Écriture d'un fichier <sortie>.review.txt et arrêt : à relire/corriger
       avant de lancer la génération vocale.

  Phase 2 (génération, sur relance de la même commande une fois le fichier
  <sortie>.review.txt présent) :
    6. Piper    : synthèse vocale FR, phrase par phrase, à vitesse naturelle
       (pas d'étirement/compression forcé pour coller au timing d'origine)
    7. pydub    : montage séquentiel, phrases séparées par des pauses
       naturelles -> mp3. La durée finale n'est donc pas forcée à coller
       exactement à la durée de la vidéo (son "podcast", pas un doublage
       synchro labiale).

Usage :
  python dub.py entree.mp4 [sortie.fr.mp3]
"""

import os
import re
import sys
import subprocess
import tempfile
from pathlib import Path

from faster_whisper import WhisperModel
import argostranslate.translate
from pydub import AudioSegment

PIPER_MODEL   = os.environ.get("PIPER_MODEL", "/models/piper/fr_FR-gilles-low.onnx")
WHISPER_MODEL = os.environ.get("WHISPER_MODEL", "small")
SAMPLE_RATE   = 16000  # sortie de la voix Piper gilles-low

SENTENCE_GAP_S  = 1.2   # pause au-delà de laquelle on force une coupure de phrase
SENTENCE_MAX_S  = 15.0  # durée max d'une phrase avant coupure forcée (Whisper omet
                         # souvent la ponctuation finale sur un cours parlé en continu ;
                         # sans cette limite, group_sentences ne coupe jamais et Argos
                         # se met à boucler/halluciner sur des pavés de texte trop longs)
SENTENCE_END_RE = re.compile(r'[.!?]"?$')

MIN_GAP_MS = 200   # pause minimale entre deux phrases FR (rythme naturel)
MAX_GAP_MS = 900   # pause maximale entre deux phrases FR (pas de blancs interminables)

REVIEW_BLOCK_RE = re.compile(
    r"\[(\d+)\]\s+([\d.]+)-([\d.]+)\nEN:[^\n]*\nFR:\s*(.*?)\n\n", re.S
)


def ensure_terminal_punctuation(text):
    """Les phrases sont découpées arbitrairement toutes les ~15s (souvent en
    plein milieu d'une phrase, sans ponctuation). Un TTS neuronal (Piper/VITS)
    ne sait alors pas terminer proprement l'énoncé et produit parfois un
    artefact sonore en fin de clip (un "r" roulé parasite). Ajouter une
    ponctuation de fin donne au modèle un point d'arrêt propre."""
    t = text.rstrip()
    if t and t[-1] not in ".!?…:;,":
        return t + ","
    return t


def run(cmd):
    subprocess.run(cmd, check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def extract_audio(video, wav):
    run(["ffmpeg", "-y", "-i", video, "-vn", "-ac", "1", "-ar", "16000", wav])


def video_duration_ms(video):
    out = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", video,
    ])
    return int(float(out.strip()) * 1000)


def transcribe(wav):
    print(f"[whisper] transcription (modèle={WHISPER_MODEL}, CPU)...")
    model = WhisperModel(WHISPER_MODEL, device="cpu", compute_type="int8")
    segments, _ = model.transcribe(wav, language="en", vad_filter=True)
    segs = [(s.start, s.end, s.text.strip()) for s in segments if s.text.strip()]
    print(f"[whisper] {len(segs)} segments.")
    return segs


def group_sentences(segments):
    """Regroupe les segments Whisper (souvent des fragments courts) en phrases
    complètes : Argos traduit nettement mieux une phrase entière qu'un
    fragment isolé, ce qui évite les tournures incohérentes une fois doublées."""
    sentences = []
    cur_start, cur_end, cur_text = None, None, []
    for start, end, text in segments:
        if cur_start is None:
            cur_start = start
        elif start - cur_end > SENTENCE_GAP_S:
            sentences.append((cur_start, cur_end, " ".join(cur_text)))
            cur_start, cur_text = start, []
        cur_text.append(text)
        cur_end = end
        if SENTENCE_END_RE.search(text) or (cur_end - cur_start) >= SENTENCE_MAX_S:
            sentences.append((cur_start, cur_end, " ".join(cur_text)))
            cur_start, cur_text = None, []
    if cur_text:
        sentences.append((cur_start, cur_end, " ".join(cur_text)))
    return sentences


def translate_texts(texts):
    print("[argos] traduction EN -> FR...")
    return [argostranslate.translate.translate(t, "en", "fr") for t in texts]


def write_review(sentences, fr_texts, path):
    with open(path, "w", encoding="utf-8") as f:
        f.write(
            "# Relecture de la traduction avant génération vocale.\n"
            "# Corrige les lignes 'FR:' si besoin (traduction, ponctuation, sens).\n"
            "# Ne touche pas aux lignes '[xxxx] debut-fin' (utilisées pour le rythme).\n"
            "# Une fois satisfait, relance la même commande pour générer l'audio.\n\n"
        )
        for i, ((s, e, en), fr) in enumerate(zip(sentences, fr_texts)):
            f.write(f"[{i:04d}] {s:.2f}-{e:.2f}\nEN: {en}\nFR: {fr}\n\n")


def load_review(path):
    content = Path(path).read_text(encoding="utf-8")
    sentences, fr_texts = [], []
    for m in REVIEW_BLOCK_RE.finditer(content):
        _, s, e, fr = m.groups()
        sentences.append((float(s), float(e)))
        fr_texts.append(fr.strip())
    return sentences, fr_texts


def piper_tts(text, out_wav):
    subprocess.run(
        ["piper", "-m", PIPER_MODEL, "-f", out_wav],
        input=text.encode("utf-8"),
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )


def assemble_sequential(sentences, fr_texts, tmp, out_path):
    """Place les phrases les unes après les autres à leur rythme naturel de
    synthèse, séparées par une pause dérivée de la pause d'origine (au lieu
    d'étirer/compresser chaque segment pour coller à la durée d'origine)."""
    print("[piper+assemble] synthèse et montage séquentiel...")
    track = AudioSegment.silent(duration=0, frame_rate=SAMPLE_RATE)
    prev_end = None
    for i, ((s, e), fr) in enumerate(zip(sentences, fr_texts)):
        raw = f"{tmp}/seg{i}.wav"
        piper_tts(ensure_terminal_punctuation(fr) if fr else " ", raw)
        clip = AudioSegment.from_wav(raw).set_frame_rate(SAMPLE_RATE)
        clip = clip.fade_in(15).fade_out(15)

        gap_ms = int(s * 1000) if prev_end is None else int((s - prev_end) * 1000)
        gap_ms = max(MIN_GAP_MS, min(gap_ms, MAX_GAP_MS))

        track += AudioSegment.silent(duration=gap_ms, frame_rate=SAMPLE_RATE)
        track += clip
        prev_end = e
        print(f"  phrase {i+1}/{len(sentences)} synthétisée")

    fmt = "mp3" if out_path.lower().endswith(".mp3") else "wav"
    track.export(out_path, format=fmt, bitrate="192k")
    return len(track)


def main():
    if len(sys.argv) < 2:
        print("Usage: python dub.py entree.mp4 [sortie.fr.mp3]")
        sys.exit(1)

    video = sys.argv[1]
    out_path = sys.argv[2] if len(sys.argv) > 2 else str(Path(video).with_suffix(".fr.mp3"))

    if not Path(video).exists():
        print(f"Fichier introuvable : {video}")
        sys.exit(1)

    review_path = re.sub(r"\.(mp3|wav)$", "", out_path, flags=re.I) + ".review.txt"

    if Path(review_path).exists():
        print(f"[review] {review_path} trouvé -- relecture du texte existant (pas de retranscription).")
        sentences, fr_texts = load_review(review_path)
    else:
        with tempfile.TemporaryDirectory() as tmp:
            wav = f"{tmp}/audio.wav"
            extract_audio(video, wav)

            raw_segments = transcribe(wav)
            if not raw_segments:
                print("Aucune parole détectée.")
                sys.exit(1)

            sentences_full = group_sentences(raw_segments)
            print(f"[group] {len(sentences_full)} phrases.")
            fr_texts = translate_texts([t for _, _, t in sentences_full])

        write_review(sentences_full, fr_texts, review_path)
        print(f"\n📝 Texte traduit écrit dans : {review_path}")
        print("   Relis-le (corrige les lignes 'FR:' si besoin), puis relance la même")
        print("   commande pour générer l'audio à partir de ce texte.")
        return

    with tempfile.TemporaryDirectory() as tmp:
        final_ms = assemble_sequential(sentences, fr_texts, tmp, out_path)

    total = video_duration_ms(video)
    drift_s = (final_ms - total) / 1000
    print(f"\n✅ Terminé : {out_path}")
    print(f"   Durée audio : {final_ms/1000:.1f}s / durée vidéo : {total/1000:.1f}s (écart {drift_s:+.1f}s)")


if __name__ == "__main__":
    main()
