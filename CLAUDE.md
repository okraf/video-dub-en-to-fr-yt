# video-dub-en-to-fr-yt

Pipeline local (Docker + Python) qui double n'importe quelle vidéo anglaise
en français et produit du contenu prêt à poster sur YouTube (vidéo avec
barres réactives + vignette). Voir `README.md` pour l'usage détaillé ; ce
fichier documente l'architecture et les décisions qui ne se lisent pas
directement dans le code.

## Pipeline (5 étapes)

1. Transcription + traduction (Docker, `dub.py`) → `.review.txt`
2. **Relecture manuelle obligatoire** du `.review.txt` — l'étape qui a le
   plus d'impact sur la qualité finale
3. Génération audio (Docker, `dub.py`, même commande relancée) → `.fr.mp3`
4. Vidéo YouTube (`waveform_render.py`, **local, pas Docker**) → `.fr.youtube.mp4`
5. Vignette (`thumbnail.py`, **local**) → `.thumbnail.png`

## Décisions d'architecture

- **Style vidéo** : style B (chaque barre réagit à sa propre bande de
  fréquence, façon égaliseur) plutôt que style A (barres globales,
  silhouette unique) — comparé sur des extraits de test avant de trancher.
  `waveform_test.py` porte encore les deux implémentations et un générateur
  d'aperçu 20s si un futur changement de style doit être re-comparé.
- **Exécution unitaire, pas de mode batch** : `waveform_render.py` et
  `thumbnail.py` prennent chacun **un seul fichier en argument**. Pour
  traiter plusieurs vidéos, on lance plusieurs commandes en parallèle,
  comme des jobs indépendants — ce rendu (numpy/Pillow/ffmpeg) est léger et
  s'y prête bien. Le doublage Docker (`dub.py`), lui, doit rester
  séquentiel (voir Dépannage dans le README, risque de contention
  CPU/mémoire avec Whisper/Piper).
- **`parse_title()` de `thumbnail.py`** reconnaît génériquement un nom de
  fichier `Préfixe N - Sujet.fr.mp3` (avec ou sans numéro) pour en extraire
  titre/sous-titre — volontairement pas lié à une convention de nommage
  particulière, pour rester réutilisable sur n'importe quel contenu.
- **Police** : League Spartan Bold, committée dans `fonts/` (licence OFL)
  plutôt que référencée via un chemin système, pour que le rendu soit
  reproductible sur n'importe quelle machine.
- **Moteur de voix** (`voices.py`) : Piper reste le défaut (aucune config).
  Le moteur `http` envoie **2 ou 3 phrases par requête** (`group_blocks` dans
  `dub.py`) : phrase par phrase, une voix neuronale a la même intonation à
  chaque phrase et sonne robotique. Graine fixe, groupe refait avec la graine
  suivante si le débit sort de `expected_chars_per_s`, cache par groupe dans
  `<sortie>.chunks/` (clé = texte dit + réglages).
- **Thème** (`theme.py`) : le défaut reproduit le rendu historique ; un
  thème JSON ne surcharge que les clés présentes. Le fond, le texte et le
  logo de la vidéo sont dessinés une fois ; par image, seule la bande des
  barres est redessinée en numpy (bords anti-crénelés au sous-pixel).
- **Configuration statique** : `*.example.json` versionnés, copies réelles
  dans `local/` (ignoré par git). Rien de propre à une marque ou à un
  serveur dans le dépôt.
- **`io/` jamais versionné** : contient des fichiers volumineux et
  potentiellement du contenu tiers sous droit d'auteur. Voir `.gitignore`.
