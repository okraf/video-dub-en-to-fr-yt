# video-dub-en-to-fr-yt — doublage automatique EN → FR + vidéo YouTube (local, CPU)

Pipeline 100% local (pas de cloud, pas de GPU) qui transforme une vidéo `.mp4`
en anglais en :

1. un **texte de relecture** (transcription EN + traduction FR alignées sur
   les timestamps) — **à corriger toi-même avant de continuer**, c'est
   l'étape qui fait toute la différence de qualité du doublage,
2. un **mp3 doublé en français** (voix de synthèse) généré à partir de ce
   texte validé,
3. une **vidéo YouTube** (`.mp4`) construite à partir de ce mp3, avec un fond
   animé de barres réactives à la voix,
4. une **vignette** (thumbnail) assortie.

Testé et validé sur ~11h de vidéos de formation (playlist CISSP). Tourne
entièrement sur CPU, sans carte graphique.

🎬 Résultat en conditions réelles : [playlist YouTube complète (8 vidéos)](https://www.youtube.com/playlist?list=PLThKCActjtqY).

## Aperçu

<p align="center">
  <img src="assets/demo-bars-active.png" width="480" alt="Les barres réagissant à la voix, extrait d'une vidéo générée"><br>
  <sub>Extrait d'une vidéo générée — les barres réagissent en direct au volume de la voix.</sub>
</p>

<p align="center">
  <img src="assets/demo-thumbnail.png" width="480" alt="Exemple de vignette générée"><br>
  <sub>Vignette générée automatiquement à partir du nom de fichier (<code>thumbnail.py</code>).</sub>
</p>

## Vue d'ensemble de la stack

| Étape | Outils | Où ça tourne |
|---|---|---|
| Téléchargement (optionnel) | `yt-dlp` | en local |
| Transcription EN | faster-whisper | **Docker** |
| Traduction EN→FR | Argos Translate | **Docker** |
| **Relecture / correction** | **toi** (édition du `.review.txt`) | **manuel, obligatoire** |
| Voix FR | Piper, ou toute API HTTP de synthèse | **Docker** (Piper) ou en local |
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
ensuite — voir l'étape 5).

### 1. Transcription + traduction (génère le texte à relire)

Depuis le dossier `video-dub-en-to-fr-yt/` :

```bash
docker compose build   # une seule fois — télécharge et "cuit" les modèles dans l'image
```

Place ta vidéo dans `io/` (crée-le si besoin), puis lance :

```bash
docker compose run --rm dub "ma_video.mp4" "ma_video.fr.mp3"
```

Cela extrait l'audio, transcrit avec Whisper, regroupe les segments en
phrases complètes, traduit avec Argos, écrit `io/ma_video.fr.review.txt`
(phrases EN/FR alignées sur les timestamps) — puis **s'arrête sans générer
l'audio**.

**Options :** qualité de transcription via `WHISPER_MODEL` (`tiny`/`base`
= plus rapide, `small` = défaut, `medium` = plus précis mais plus lent) :

```bash
docker compose run --rm -e WHISPER_MODEL=base dub "ma_video.mp4"
```

### 2. Relecture manuelle (obligatoire)

Ouvre `io/ma_video.fr.review.txt` et corrige les lignes `FR:` si la
traduction est maladroite ou incohérente. C'est **l'étape qui fait toute la
différence de qualité** du doublage final — la traduction automatique brute
(Argos) produit un français globalement correct mais parfois lourd ou
contresens sur certains tournures ; sans cette relecture, ces erreurs se
retrouvent telles quelles dans la voix de synthèse.

Ne touche pas aux lignes `[xxxx] début-fin`, elles servent au calage du
rythme (voir plus bas).

### 3. Génération de l'audio doublé

Une fois le `.review.txt` corrigé, relance **exactement la même commande**
qu'à l'étape 1 :

```bash
docker compose run --rm dub "ma_video.mp4" "ma_video.fr.mp3"
```

Le script détecte que `ma_video.fr.review.txt` existe déjà, saute la
transcription/traduction, et génère `io/ma_video.fr.mp3` directement à partir
du texte validé.

**Comment le rythme est géré :** chaque phrase française est synthétisée à
sa **vitesse naturelle**, sans étirement/compression forcé, puis les
phrases sont posées les unes à la suite des autres avec une pause naturelle
(200–900 ms). Résultat : un rendu de type « podcast », dont la durée totale
peut dériver de la vidéo source (l'écart est affiché en fin d'exécution).
Pour resynchroniser plus finement, ajuste `MIN_GAP_MS` / `MAX_GAP_MS` ou
`SENTENCE_MAX_S` dans `dub.py`.

#### Choisir la voix (`--voice-config`)

Sans configuration, la voix est **Piper** (`fr_FR-gilles-low`), phrase par
phrase, dans Docker. Pour une voix plus naturelle, `dub.py` sait appeler
**n'importe quelle API HTTP de synthèse** (serveur de clonage ou de
conception de voix, local ou distant) qui reçoit un formulaire et renvoie un
fichier audio :

```bash
mkdir -p local && cp voice.example.json local/voice.json   # puis adapter
python3 dub.py "io/ma_video.mp4" "io/ma_video.fr.mp3"      # lit local/voice.json
```

`local/` n'est jamais versionné : URL du serveur, fichier de clé, identifiant
de voix y restent. La phase 2 en API HTTP n'a besoin ni de Whisper ni de
Docker : `pip install pydub numpy` suffit (plus `audioop-lts` en Python
3.13 et plus).

| Clé | Rôle |
|---|---|
| `engine` | `piper` (défaut) ou `http` |
| `http.url`, `http.headers`, `http.key_file`, `http.key_var` | adresse, en-têtes (`{key}` remplacé par le contenu de `key_file`, ou par la variable `key_var` si `key_file` est un fichier `.env`) |
| `http.fields`, `http.files` | champs du formulaire, fichiers joints (ex. extrait de référence d'une voix clonée) |
| `http.text_field`, `http.seed_field`, `http.seed` | nom du champ texte, graine fixe (incrémentée si une génération est refaite) |
| `group_max_blocks`, `group_max_chars` | **2 ou 3 phrases par génération** : phrase par phrase, les modèles neuronaux sonnent robotiques |
| `post_filter`, `final_filter` | filtre ffmpeg par groupe (ex. débruitage `afftdn`) et sur le fichier final (ex. `loudnorm`) |
| `expected_chars_per_s` | débit plausible : hors de cette plage (mots sautés, bégaiement), le groupe est refait avec la graine suivante |
| `text_rules` | réécritures du texte dit (`fr_text.py`) : verbes en -er, s final muet, graphies phonétiques (`replace`) |

Chaque groupe généré est gardé dans `io/ma_video.fr.chunks/` : une génération
coupée reprend là où elle s'était arrêtée. Pour écouter un extrait avant de
tout générer, ou découper une longue vidéo en parties :

```bash
python3 dub.py "io/ma_video.mp4" "io/ma_video.extrait.fr.mp3" \
    --review "io/ma_video.fr.review.txt" --blocks 0-40
```

### 4. Vidéo YouTube (barres réactives)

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

**Personnalisation : le thème** (`--theme`, voir plus bas) règle le fond,
les barres, le titre, le logo et le crédit. Sans thème, le rendu historique
(constantes en haut de `waveform_test.py`) :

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

**Aperçu avant un rendu complet** : `--start 60 --duration 20 --out
io/apercu.mp4` rend 20 s seulement. Titre et crédit : `--title`,
`--subtitle`, `--credit`.

### 5. Vignette YouTube

```bash
python3 thumbnail.py "io/ma_video.fr.mp3"
```

Produit `io/ma_video.thumbnail.png` (1280×720, thème identique à la vidéo :
fond beige, texte brun/vert olive, police League Spartan Bold incluse dans
`fonts/`).

Avec un thème : `python3 thumbnail.py "io/ma_video.fr.mp3" --theme
local/theme.json --title "Titre" --subtitle "Sous-titre" --credit
"Source : ..."`. Sans `--title`, le titre/sous-titre affichés sont extraits
du **nom de fichier**. Le motif
`Préfixe N - Sujet.fr.mp3` donne titre `PRÉFIXE N` + sous-titre `SUJET` (ex.
`Cours Chapitre 3 - Les bases.fr.mp3` → titre `COURS CHAPITRE 3`, sous-titre
`LES BASES`). Sans numéro, `Préfixe - Sujet` fonctionne aussi. Sans motif
reconnu, le nom de fichier entier sert de titre, sans sous-titre.

### Thème (vidéo et vignette)

```bash
cp theme.example.json local/theme.json   # puis adapter
```

Un seul fichier JSON avec une partie `video` et une partie `thumbnail` :
fond (`{"color": ...}` ou `{"image": ...}`), barres (nombre, largeur,
écart, angles, hauteurs, centre, symétrie, attaque/relâchement), bloc de
texte (titre, filet d'accent, sous-titre : police, graisse, taille, couleur,
ancre), logo (image, largeur, ancre), crédit, forme d'onde décorative de la
vignette. Couleurs `#RRGGBB` ou `#RRGGBBAA`. Les chemins relatifs se lisent
depuis le dossier du thème, donc images, polices et logo d'une marque
restent dans `local/`.

## Structure du projet

```
video-dub-en-to-fr-yt/
├── dub.py                    # doublage EN→FR (tourne dans Docker)
├── voices.py, fr_text.py     # moteurs de voix (Piper, API HTTP), texte dit
├── theme.py                  # habillage vidéo et vignette
├── voice.example.json, theme.example.json   # à copier dans local/
├── Dockerfile, docker-compose.yml, requirements.txt
├── download_yt_to_mp4.py     # téléchargement YouTube (étape 0, local)
├── waveform_test.py          # logique de rendu vidéo + aperçu 2 styles (local)
├── waveform_render.py        # rendu vidéo complet, CLI (local)
├── thumbnail.py               # génération de vignette (local)
├── fonts/                    # police League Spartan Bold (OFL), pour thumbnail.py
├── local/                    # ta config réelle : voix, thème, images (non versionné)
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
