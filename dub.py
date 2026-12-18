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
    6. Voix     : synthèse vocale FR à vitesse naturelle (pas d'étirement ni
       de compression pour coller au timing d'origine). Moteur au choix
       (voices.py) : Piper par défaut, phrase par phrase ; ou une API HTTP,
       par groupes de 2 ou 3 phrases pour une intonation naturelle.
    7. pydub    : montage séquentiel, groupes séparés par des pauses
       naturelles -> mp3. La durée finale n'est donc pas forcée à coller
       exactement à la durée de la vidéo (son "podcast", pas un doublage
       synchro labiale).

Usage :
  python dub.py entree.mp4 [sortie.fr.mp3] [--voice-config local/voice.json]
                [--blocks 0-40]

--voice-config : configuration du moteur de voix (voir voice.example.json).
  Par défaut local/voice.json s'il existe à côté du script, sinon Piper.
--blocks A-B   : ne synthétise que les blocs A à B du .review.txt (extrait
  d'essai, ou découpe d'une longue vidéo en parties).
--review PATH  : .review.txt à lire (par défaut <sortie>.review.txt), pour
  tirer un extrait ou une partie du texte d'une vidéo entière.
"""

import argparse
import hashlib
import json
import os
import re
import sys
import subprocess
import tempfile
from pathlib import Path

import voices

WHISPER_MODEL = os.environ.get("WHISPER_MODEL", "small")
DEFAULT_VOICE_CONFIG = Path(__file__).resolve().parent / "local" / "voice.json"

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
    from faster_whisper import WhisperModel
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
    import argostranslate.translate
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


def group_blocks(sentences, fr_texts, max_blocks, max_chars):
    """Regroupe les blocs consécutifs (2 ou 3 phrases, sans grande pause entre
    eux) : un modèle neuronal qui reçoit plusieurs phrases d'un coup garde une
    intonation naturelle, alors que phrase par phrase on entend un robot."""
    groups = []  # (début, fin, texte, [indices])
    for i, ((s, e), fr) in enumerate(zip(sentences, fr_texts)):
        if not fr.strip():
            continue
        t = ensure_terminal_punctuation(fr)
        if groups:
            gs, ge, gt, gi = groups[-1]
            if (len(gi) < max_blocks and len(gt) + 1 + len(t) <= max_chars
                    and s - ge <= SENTENCE_GAP_S):
                groups[-1] = (gs, e, gt + " " + t, gi + [i])
                continue
        groups.append((s, e, t, [i]))
    return groups


def trim_silence(clip, thresh_db=-45, keep_ms=60):
    from pydub.silence import detect_leading_silence
    lead = detect_leading_silence(clip, silence_threshold=thresh_db)
    tail = detect_leading_silence(clip.reverse(), silence_threshold=thresh_db)
    start = max(0, lead - keep_ms)
    end = max(start + 1, len(clip) - max(0, tail - keep_ms))
    return clip[start:end]


def assemble_sequential(sentences, fr_texts, cfg, out_path):
    """Place les groupes les uns après les autres à leur rythme naturel de
    synthèse, séparés par une pause dérivée de la pause d'origine (au lieu
    d'étirer/compresser chaque segment pour coller à la durée d'origine).
    Chaque groupe est gardé dans <sortie>.chunks/ : une génération coupée
    reprend là où elle s'est arrêtée."""
    from pydub import AudioSegment

    voice = voices.make_voice(cfg)
    sr = voice.sample_rate
    if voice.group_max_blocks > 1:
        groups = group_blocks(sentences, fr_texts, voice.group_max_blocks, voice.group_max_chars)
    else:
        groups = [(s, e, ensure_terminal_punctuation(fr) if fr else " ", [i])
                  for i, ((s, e), fr) in enumerate(zip(sentences, fr_texts))]

    sig = json.dumps({k: v for k, v in cfg.items() if k != "http"}, sort_keys=True)
    sig += json.dumps(cfg.get("http", {}).get("fields", {}), sort_keys=True)
    cache = Path(re.sub(r"\.(mp3|wav)$", "", out_path, flags=re.I) + ".chunks")
    cache.mkdir(exist_ok=True)

    print(f"[voix:{cfg.get('engine', 'piper')}] {len(groups)} groupes à synthétiser...")
    track = AudioSegment.silent(duration=0, frame_rate=sr)
    prev_end, warnings = None, []
    for n, (s, e, text, idx) in enumerate(groups):
        said = voice.prepare(text)
        h = hashlib.sha1((said + sig).encode("utf-8")).hexdigest()[:10]
        wav = cache / f"{idx[0]:05d}-{h}.wav"
        if not wav.exists():
            for attempt in range(3):
                tmp = str(wav) + ".tmp.wav"
                voice.synth(said, tmp, attempt)
                dur = len(AudioSegment.from_wav(tmp)) / 1000
                if not hasattr(voice, "plausible") or voice.plausible(said, dur):
                    break
            else:
                warnings.append(f"blocs {idx[0]}-{idx[-1]} : débit anormal ({len(said)} car. en {dur:.1f} s)")
            os.replace(tmp, wav)
        clip = AudioSegment.from_wav(wav).set_frame_rate(sr).set_channels(1)
        if cfg.get("trim_silence"):
            clip = trim_silence(clip)
        clip = clip.fade_in(15).fade_out(15)

        gap_ms = MIN_GAP_MS if prev_end is None else int((s - prev_end) * 1000)
        gap_ms = max(MIN_GAP_MS, min(gap_ms, MAX_GAP_MS))
        track += AudioSegment.silent(duration=gap_ms, frame_rate=sr)
        track += clip
        prev_end = e
        print(f"  groupe {n+1}/{len(groups)} (blocs {idx[0]}-{idx[-1]})", flush=True)

    track += AudioSegment.silent(duration=MAX_GAP_MS, frame_rate=sr)
    with tempfile.TemporaryDirectory() as tmp:
        raw = f"{tmp}/track.wav"
        track.export(raw, format="wav")
        cmd = ["ffmpeg", "-y", "-i", raw]
        if cfg.get("final_filter"):
            cmd += ["-af", cfg["final_filter"]]
        cmd += ["-ar", str(sr), "-ac", "1"]
        cmd += ["-b:a", "192k"] if out_path.lower().endswith(".mp3") else []
        subprocess.run(cmd + [out_path], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if warnings:
        print("\n⚠️  Groupes à écouter :\n  " + "\n  ".join(warnings))
    return len(track)


def main():
    ap = argparse.ArgumentParser(description="Doublage EN -> FR d'une vidéo.")
    ap.add_argument("video")
    ap.add_argument("out", nargs="?")
    ap.add_argument("--voice-config", default=str(DEFAULT_VOICE_CONFIG) if DEFAULT_VOICE_CONFIG.exists() else None)
    ap.add_argument("--blocks", help="A-B : ne synthétiser que ces blocs du .review.txt")
    ap.add_argument("--review", help="fichier de relecture à utiliser (par défaut : <sortie>.review.txt)")
    args = ap.parse_args()

    video = args.video
    out_path = args.out or str(Path(video).with_suffix(".fr.mp3"))

    if not Path(video).exists():
        print(f"Fichier introuvable : {video}")
        sys.exit(1)

    review_path = re.sub(r"\.(mp3|wav)$", "", out_path, flags=re.I) + ".review.txt"
    if args.review:  # extrait ou partie : le .review.txt de la vidéo entière
        review_path = args.review

    if Path(review_path).exists():
        print(f"[review] {review_path} trouvé -- relecture du texte existant (pas de retranscription).")
        sentences, fr_texts = load_review(review_path)
    else:
        # transcription gardée : un plantage de la traduction ne la coûte pas
        seg_path = Path(re.sub(r"\.review\.txt$", "", review_path) + ".segments.json")
        if seg_path.exists():
            print(f"[whisper] {seg_path} trouvé -- transcription reprise.")
            raw_segments = [tuple(x) for x in json.loads(seg_path.read_text(encoding="utf-8"))]
        else:
            with tempfile.TemporaryDirectory() as tmp:
                wav = f"{tmp}/audio.wav"
                extract_audio(video, wav)
                raw_segments = transcribe(wav)
            seg_path.write_text(json.dumps(raw_segments, ensure_ascii=False), encoding="utf-8")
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

    if args.blocks:
        a, b = (int(x) for x in args.blocks.split("-"))
        sentences, fr_texts = sentences[a:b + 1], fr_texts[a:b + 1]

    cfg = voices.load_config(args.voice_config)
    final_ms = assemble_sequential(sentences, fr_texts, cfg, out_path)

    total = video_duration_ms(video)
    drift_s = (final_ms - total) / 1000
    print(f"\n✅ Terminé : {out_path}")
    print(f"   Durée audio : {final_ms/1000:.1f}s / durée vidéo : {total/1000:.1f}s (écart {drift_s:+.1f}s)")


if __name__ == "__main__":
    main()
