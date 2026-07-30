# video-dub-en-to-fr-yt — doublage automatique EN → FR + vidéo YouTube (local, CPU)

Pipeline 100% local (pas de cloud, pas de GPU) qui transforme une vidéo `.mp4`
en anglais en :

1. un **mp3 doublé en français** (voix de synthèse),
2. une **vidéo YouTube** (`.mp4`) construite à partir de ce mp3, avec un fond
   animé de barres réactives à la voix,
3. une **vignette** (thumbnail) assortie.

Testé et validé sur ~11h de vidéos de formation (playlist CISSP). Tourne
entièrement sur CPU, sans carte graphique.

## Vue d'ensemble de la stack

| Étape | Outils | Où ça tourne |
|---|---|---|
| Téléchargement (optionnel) | `yt-dlp` | en local |
| Transcription EN | faster-whisper | **Docker** |
| Traduction EN→FR | Argos Translate | **Docker** |
| Voix FR | Piper | **Docker** |
| Montage audio | pydub / ffmpeg | **Docker** |
| Vidéo (barres réactives) | ffmpeg + numpy + Pillow | en local |
| Vignette | Pillow | en local |

Le doublage (Whisper/Argos/Piper) tourne dans Docker car ces modèles sont
lourds à installer ; la génération vidéo/vignette est un simple traitement de
signal + dessin d'image, donc plus simple et plus rapide en local, sans
Docker.

## Prérequis

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) — pour le doublage
- Python 3 + `ffmpeg`/`ffprobe` installés en local (via ton gestionnaire de
  paquets habituel) — pour la vidéo/vignette
- Dépendances Python locales : `pip install numpy pillow yt-dlp`

## Pipeline complet

### 0. (optionnel) Télécharger une vidéo source depuis YouTube

```bash
python3 download_yt_to_mp4.py "https://www.youtube.com/watch?v=XXXX" -o io
```

Télécharge en `io/Titre [ID].mp4`. Renomme ensuite le fichier si besoin (le
nom sert de titre affiché dans la vidéo doublée et la vignette générées
ensuite — voir l'étape 3).

### 1. Doublage EN → FR

Depuis le dossier `video-dub-en-to-fr-yt/` :

```bash
docker compose build   # une seule fois — télécharge et "cuit" les modèles dans l'image
```

Place ta vidéo dans `io/` (crée-le si besoin), puis lance une première fois :

```bash
docker compose run --rm dub "ma_video.mp4" "ma_video.fr.mp3"
```

Cela transcrit l'audio, traduit, et écrit `io/ma_video.fr.review.txt`
(phrases EN/FR alignées sur les timestamps) — puis **s'arrête sans générer
l'audio**. Relis ce fichier, corrige les lignes `FR:` si la traduction est
maladroite ou incohérente (c'est l'étape qui fait toute la différence de
qualité), puis relance **exactement la même commande** :

```bash
docker compose run --rm dub "ma_video.mp4" "ma_video.fr.mp3"
```

Le script détecte que `ma_video.fr.review.txt` existe déjà, saute la
transcription/traduction, et génère `io/ma_video.fr.mp3` directement à partir
du texte validé.

**Comment le rythme est géré :** les segments Whisper (souvent de simples
fragments) sont d'abord regroupés en phrases complètes avant traduction, pour
que Argos ait assez de contexte. Chaque phrase française est ensuite
synthétisée par Piper à sa **vitesse naturelle**, sans étirement/compression
forcé, puis posées les unes à la suite des autres avec une pause naturelle
(200–900 ms). Résultat : un rendu de type « podcast », dont la durée totale
peut légèrement dériver de la vidéo source (l'écart est affiché en fin
d'exécution). Pour resynchroniser plus finement, ajuste `MIN_GAP_MS` /
`MAX_GAP_MS` ou `SENTENCE_MAX_S` dans `dub.py`.

**Options :** qualité de transcription via `WHISPER_MODEL` (`tiny`/`base`
= plus rapide, `small` = défaut, `medium` = plus précis mais plus lent) :

```bash
docker compose run --rm -e WHISPER_MODEL=base dub "ma_video.mp4"
```

### 2. Vidéo YouTube (barres réactives)

Une fois `io/ma_video.fr.mp3` généré, produit la vidéo finale (mêmes
dimensions/fps que YouTube, fond + barres animées qui réagissent à la voix) :

```bash
python3 waveform_render.py "io/ma_video.fr.mp3"
```

Produit `io/ma_video.fr.youtube.mp4` (1920×1080, 24fps, h264/aac). Idempotent :
si le fichier de sortie existe déjà, il est sauté.

Pour traiter plusieurs vidéos, lance simplement plusieurs commandes (au
besoin en parallèle, chacune dans son propre process — il n'y a pas de mode
batch intégré, par choix, pour garder le contrôle sur la charge CPU).

**Comment ça marche :** l'amplitude de la voix est découpée en bandes de
fréquence (façon égaliseur) sur des fenêtres alignées au fps vidéo, lissée
avec un lissage attack/release pour un mouvement naturel (pas de saccades),
puis dessinée comme une rangée de barres arrondies centrées à l'écran. Les
frames sont générées avec Pillow et streamées directement à ffmpeg (pas de
PNG intermédiaires sur disque), qui encode et remuxe avec l'audio d'origine.

**Personnalisation** (constantes en haut de `waveform_test.py`, dont
`waveform_render.py` réutilise la logique) :

| Constante | Rôle | Valeur actuelle |
|---|---|---|
| `BG` | couleur de fond | beige `(240, 236, 220)` |
| `BAR` | couleur des barres | vert olive `(93, 110, 64)` |
| `N_BARS` / `BAR_W` / `GAP` | nombre / largeur / espacement des barres | 48 / 16 / 8 |
| `MIN_H` / `MAX_H` | hauteur min (silence) / max (voix forte) | 16 / 416 |
| `W`, `H`, `FPS` | résolution et fps de sortie | 1920×1080, 24 |

`waveform_test.py` génère aussi, en lançant simplement `python3
waveform_test.py`, deux extraits de 20s (début du mp3 configuré dans `SRC`)
comparant deux styles de barres — utile pour prévisualiser un réglage avant
de lancer un rendu complet (plusieurs minutes) :
- **style A (global)** : toutes les barres bougent ensemble, silhouette en
  cloche qui pulse avec le volume global ;
- **style B (bandes)**, retenu par défaut dans `waveform_render.py` : chaque
  barre réagit à sa propre bande de fréquence, effet égaliseur.

### 3. Vignette YouTube

```bash
python3 thumbnail.py "io/ma_video.fr.mp3"
```

Produit `io/ma_video.thumbnail.png` (1280×720, thème identique à la vidéo :
fond beige, texte brun/vert olive, police League Spartan Bold incluse dans
`fonts/`).

Le titre affiché est extrait du **nom de fichier** : le motif `CISSP Domaine
N - Sujet.fr.mp3` donne titre `CISSP DOMAINE N` + sous-titre `SUJET`. Pour
tout autre nom de fichier, le titre retombe sur `CISSP` par défaut — si tu
traites des vidéos hors playlist CISSP, adapte `parse_title()` dans
`thumbnail.py` à ta propre convention de nommage.

## Structure du projet

```
video-dub-en-to-fr-yt/
├── dub.py                    # doublage EN→FR (tourne dans Docker)
├── Dockerfile, docker-compose.yml, requirements.txt
├── download_yt_to_mp4.py     # téléchargement YouTube (étape 0, local)
├── waveform_test.py          # logique de rendu vidéo + aperçu 2 styles (local)
├── waveform_render.py        # rendu vidéo complet, CLI (local)
├── thumbnail.py               # génération de vignette (local)
├── fonts/                    # police League Spartan Bold (OFL), pour thumbnail.py
└── io/                       # tes fichiers (non versionné, voir .gitignore)
```

`io/` n'est jamais versionné : il contient tes fichiers vidéo/audio
personnels et, potentiellement, du contenu source sous droit d'auteur (ex.
vidéos de formation téléchargées). Seuls les scripts et la logique du
pipeline sont partagés ici.

## Dépannage

- **Docker tue le job sans erreur explicite (exit code 137) sur une vidéo
  longue** : la VM Docker Desktop manque de RAM. Vérifie `docker info | grep
  -i "total memory"` et augmente l'allocation dans Docker Desktop → Settings
  → Resources → Memory.
- Traiter les jobs `docker compose run --rm dub` un par un, jamais en
  parallèle (risque de contention CPU/mémoire).
