FROM python:3.11-slim

# ffmpeg = extraction audio + time-stretch ; curl = téléchargement voix
RUN apt-get update && apt-get install -y --no-install-recommends \
        ffmpeg curl ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# --- On "cuit" les modèles dans l'image pour un runtime offline et rapide ---

# 1) Voix française Piper (gilles, low)
RUN mkdir -p /models/piper && \
    curl -L -o /models/piper/fr_FR-gilles-low.onnx \
      "https://huggingface.co/rhasspy/piper-voices/resolve/main/fr/fr_FR/gilles/low/fr_FR-gilles-low.onnx" && \
    curl -L -o /models/piper/fr_FR-gilles-low.onnx.json \
      "https://huggingface.co/rhasspy/piper-voices/resolve/main/fr/fr_FR/gilles/low/fr_FR-gilles-low.onnx.json"

# 2) Paquet de traduction EN -> FR (Argos)
RUN python -c "import argostranslate.package as p; p.update_package_index(); \
pkg=next(x for x in p.get_available_packages() if x.from_code=='en' and x.to_code=='fr'); \
p.install_from_path(pkg.download())"

# 3) Modèle Whisper (small, int8 CPU)
RUN python -c "from faster_whisper import WhisperModel; WhisperModel('small', device='cpu', compute_type='int8')"

# Logs sans tampon : suivre l'avancement d'un long job.
ENV PYTHONUNBUFFERED=1

COPY dub.py voices.py fr_text.py ./
ENTRYPOINT ["python", "/app/dub.py"]
