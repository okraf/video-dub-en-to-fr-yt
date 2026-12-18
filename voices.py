"""
Moteurs de voix de dub.py.

- piper (défaut) : Piper en local, une requête par phrase.
- http : n'importe quelle API HTTP qui reçoit un texte (formulaire
  multipart) et renvoie un fichier audio. Pensé pour les modèles
  neuronaux récents (clonage, conception de voix) qui sonnent plus
  naturel quand on leur donne 2 ou 3 phrases d'un coup : dub.py regroupe
  alors les phrases avant de les envoyer.

La configuration est un fichier JSON statique (voir voice.example.json),
jamais des variables d'environnement.
"""

import json
import os
import subprocess
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

import fr_text


def load_config(path):
    if not path:
        return {"engine": "piper"}
    cfg = json.loads(Path(path).read_text(encoding="utf-8"))
    cfg.setdefault("engine", "piper")
    return cfg


def make_voice(cfg):
    engine = cfg.get("engine", "piper")
    if engine == "piper":
        return PiperVoice(cfg.get("piper", {}))
    if engine == "http":
        return HttpVoice(cfg["http"], cfg)
    raise ValueError(f"moteur de voix inconnu : {engine}")


class PiperVoice:
    """Piper : une phrase par requête (comportement historique)."""

    group_max_blocks = 1
    group_max_chars = 0

    def __init__(self, cfg):
        self.model = cfg.get("model", os.environ.get("PIPER_MODEL", "/models/piper/fr_FR-gilles-low.onnx"))
        self.sample_rate = int(cfg.get("sample_rate", 16000))
        self.post_filter = cfg.get("post_filter")

    def prepare(self, text):
        return text

    def synth(self, text, out_wav, attempt=0):
        raw = out_wav + ".raw.wav" if self.post_filter else out_wav
        subprocess.run(["piper", "-m", self.model, "-f", raw], input=text.encode("utf-8"),
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if self.post_filter:
            apply_filter(raw, out_wav, self.post_filter, self.sample_rate)
            os.remove(raw)


class HttpVoice:
    """API HTTP générique : POST multipart, réponse = fichier audio."""

    def __init__(self, cfg, root):
        self.url = cfg["url"]
        key = ""
        if cfg.get("key_file"):
            raw = Path(os.path.expanduser(cfg["key_file"])).read_text(encoding="utf-8")
            if cfg.get("key_var"):  # fichier .env : lire VAR=valeur
                vals = dict(l.split("=", 1) for l in raw.splitlines() if "=" in l and not l.startswith("#"))
                raw = vals[cfg["key_var"]]
            key = raw.strip().strip('"').strip("'")
        self.headers = {k: v.replace("{key}", key) for k, v in cfg.get("headers", {}).items()}
        self.fields = {k: _form_value(v) for k, v in cfg.get("fields", {}).items()}
        self.text_field = cfg.get("text_field", "text")
        self.seed_field = cfg.get("seed_field")
        self.seed = cfg.get("seed")
        self.files = cfg.get("files", {})  # champ -> chemin d'un fichier joint (ex. extrait de référence)
        self.timeout = int(cfg.get("timeout_s", 600))
        self.retries = int(cfg.get("retries", 3))
        self.sample_rate = int(root.get("sample_rate", 24000))
        self.post_filter = root.get("post_filter")
        self.group_max_blocks = int(root.get("group_max_blocks", 3))
        self.group_max_chars = int(root.get("group_max_chars", 350))
        self.text_rules = root.get("text_rules", {})
        self.chars_per_s = root.get("expected_chars_per_s", [7, 30])

    def prepare(self, text):
        return fr_text.apply(text, self.text_rules)

    def synth(self, text, out_wav, attempt=0):
        fields = dict(self.fields)
        fields[self.text_field] = text
        if self.seed_field and self.seed is not None:
            fields[self.seed_field] = str(int(self.seed) + attempt)
        body, ctype = _multipart(fields, self.files)
        last = None
        for i in range(self.retries):
            req = urllib.request.Request(self.url, data=body, method="POST",
                                         headers={**self.headers, "Content-Type": ctype})
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as r:
                    audio = r.read()
                break
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                last = e
                time.sleep(min(60, 5 * (i + 1)))  # serveur occupé : attendre de plus en plus
        else:
            raise RuntimeError(f"API de voix injoignable : {last}")
        raw = out_wav + ".raw"
        Path(raw).write_bytes(audio)
        apply_filter(raw, out_wav, self.post_filter, self.sample_rate)
        os.remove(raw)

    def plausible(self, text, duration_s):
        """Une génération trop courte (mots sautés) ou trop longue (bégaiement,
        bruit) se repère au débit : on la refait avec la graine suivante."""
        lo, hi = self.chars_per_s
        cps = len(text) / max(duration_s, 0.01)
        return lo <= cps <= hi


def apply_filter(src, dst, af, sample_rate):
    cmd = ["ffmpeg", "-y", "-i", src]
    if af:
        cmd += ["-af", af]
    cmd += ["-ac", "1", "-ar", str(sample_rate), dst]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _form_value(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    return str(v)


def _multipart(fields, files):
    boundary = uuid.uuid4().hex
    parts = []
    for k, v in fields.items():
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n'.encode()
                     + v.encode("utf-8") + b"\r\n")
    for k, path in files.items():
        p = Path(os.path.expanduser(path))
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"; filename="{p.name}"\r\n'
                     f"Content-Type: application/octet-stream\r\n\r\n".encode() + p.read_bytes() + b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode())
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"
