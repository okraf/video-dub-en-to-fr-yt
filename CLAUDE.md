# video-dub-en-to-fr-yt

Pipeline local (Docker + Python) qui double des vidéos de formation EN → FR
et produit du contenu prêt à poster sur YouTube (vidéo avec barres réactives
+ vignette). Voir `README.md` pour l'usage détaillé ; ce fichier documente
l'architecture et les décisions qui ne se lisent pas directement dans le
code.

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
- **Pas de flag `--all`** sur `waveform_render.py` / `thumbnail.py` — un
  seul argument fichier par exécution. Pour traiter plusieurs vidéos,
  lancer plusieurs commandes (en parallèle si besoin — ce rendu est léger,
  contrairement au doublage Docker qui doit lui rester séquentiel, voir
  Dépannage dans le README).
- **Police** : League Spartan Bold, committée dans `fonts/` (licence OFL)
  plutôt que référencée via un chemin système, pour que le rendu soit
  reproductible sur n'importe quelle machine.
- **`io/` jamais versionné** : contient des fichiers volumineux et
  potentiellement du contenu tiers sous droit d'auteur (vidéos de formation
  téléchargées). Voir `.gitignore`.
- **`CISSP Domain 1.mp4`** à la racine (hors `io/`) : premier rendu de test
  laissé intentionnellement en place, gitignored via le pattern `*.mp4`
  générique — ne pas le renommer/déplacer.

## Exemple de référence : la série CISSP

Le pipeline a été validé sur la playlist YouTube "CISSP FULL Course 2026"
(chaîne **Computer Networks Decoded**) :
https://www.youtube.com/playlist?list=PLNoUpEKd6YvCCLFlyIlines6A5-dsE_0X

| Domaine | Sujet | ID vidéo source |
|---|---|---|
| 1 | Security and Risk Management | `J-su239XmCE` |
| 2 | Asset Security | `dNIcfKYeJI8` |
| 3 | Security Architecture and Engineering | `P5So8_NKxz4` |
| 4 | Communication and Network Security | `tQCgAteRyIo` |
| 5 | Identity and Access Management | `VknzQFVUfIc` |
| 6 | Security Assessment and Testing | `lt_-KqplT5o` |
| 7 | Security Operations | `8zM89KMRniM` |
| 8 | Software Development Security | `vg-o5lKcwsA` |

Bonus (source téléchargée, pas encore doublée) : `uKxZElIl-VI` (Network
Security Fundamentals), `NqgqJj9bpWc` (Network Security Full Course -
Google's Course).

Gabarit de description YouTube utilisé pour cette série (créditer la source
+ le repo, rester court) :

```
🎓 Doublage IA en français du cours CISSP "{SUJET}" (Domaine {N}/8).
🔗 Vidéo originale : https://www.youtube.com/watch?v={ID} (Computer Networks Decoded)
🛠️ Pipeline open source : https://github.com/okraf/video-dub-en-to-fr-yt
📚 Série complète : les 8 domaines CISSP doublés avec le même outil.
#CISSP #Cybersécurité #InfoSec
```
