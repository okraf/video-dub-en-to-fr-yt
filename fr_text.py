"""
Préparation du texte dit pour les voix neuronales françaises.

Certains modèles lisent mal l'orthographe française : « commander » lu
« commandère », s final muet prononcé (« messagesse »). Ces règles
réécrivent le texte envoyé à la voix seulement (le .review.txt n'est pas
modifié). Toutes sont optionnelles, réglées par "text_rules" dans la
configuration de voix :

  "text_rules": {
    "er_to_e": true,            # verbes en -er écrits « é »
    "er_exceptions": ["..."],
    "silent_s": true,           # s final muet retiré (mots de 5 lettres et plus)
    "s_exceptions": ["..."],
    "replace": [["motif regex", "remplacement"], ...]   # graphies phonétiques
  }
"""

import re

# Mots en -er prononcés « ère » : jamais réécrits.
ER_ERE = {"mer", "fer", "ver", "hier", "hiver", "cher", "super", "amer", "enfer", "cancer", "laser", "poker",
          "hamster", "master", "cluster", "docker", "cyber", "hyper", "inter", "hacker", "trader", "joker",
          "speaker", "reporter", "teaser", "freelancer", "designer", "bitter", "gangster", "rocker", "biker",
          "boxer", "container", "scanner", "printer", "computer", "partner", "after", "never", "user", "server",
          "router", "leader", "manager", "starter", "poster", "jupiter", "uber", "tinder", "twitter", "flyer",
          "revolver", "bunker", "geyser", "ether", "tuner", "player", "power", "fier", "copywriter", "writer",
          "founder", "newsletter", "creator", "marketer", "influencer", "podcaster", "youtuber"}

# Mots où le s final se dit.
S_DIT = {"bus", "fils", "os", "ours", "mars", "plus", "tous", "sens", "jadis", "oasis", "maïs", "hélas", "atlas",
         "iris", "lapsus", "virus", "bonus", "campus", "cactus", "consensus", "processus", "corpus", "rébus",
         "thermos", "pathos", "tennis", "express", "gratis", "vis", "as", "albatros", "autobus", "terminus",
         "papyrus", "humus", "blocus", "sinus", "mœurs", "moeurs", "texas", "linux", "windows", "news", "chaos",
         "focus", "business", "process"}
# Mots outils et de liaison : le modèle les lit bien, on n'y touche pas.
LIAISON = {"les", "des", "mes", "tes", "ses", "ces", "nos", "vos", "leurs", "aux", "deux", "trois", "six", "dix",
           "quelques", "plusieurs", "certains", "certaines", "différents", "différentes", "grands", "grandes",
           "petits", "petites", "bons", "bonnes", "mauvais", "mauvaises", "nouveaux", "nouvelles", "anciens",
           "anciennes", "premiers", "premières", "derniers", "dernières", "autres", "toutes", "nous", "vous",
           "ils", "elles", "dans", "chez", "sans", "sous", "très", "trop", "pas", "mais", "vers", "dès", "après",
           "depuis", "moins", "jamais", "toujours", "gros", "beaux", "vieux", "faux", "vrais", "vraies", "hauts",
           "hautes", "alors", "parfois", "ailleurs", "dehors", "volontiers", "désormais"}


def er_to_e(text, exceptions=()):
    exc = ER_ERE | {e.lower() for e in exceptions}

    def r(m):
        w = m.group(0)
        if len(w) < 4 or w.lower() in exc:
            return w
        return w[:-2] + ("É" if w[-2:].isupper() else "é")
    return re.sub(r"\b\w+er\b", r, text)


def silent_s(text, exceptions=()):
    keep = S_DIT | LIAISON | {e.lower() for e in exceptions}

    def r(m):
        w = m.group(1)
        low = w.lower()
        if len(w) < 5 or low in keep or w.isupper() or low.endswith(("ss", "ès", "'s")):
            return w
        return w[:-1]
    return re.sub(r"(?<![\w'-])([^\W\d_][\w'-]*s)(?![\w'-])", r, text)


def apply(text, rules):
    text = " ".join(text.split())  # un seul paragraphe : les retours à la ligne font avaler des mots
    for pat, rep in rules.get("replace", []):
        text = re.sub(pat, rep, text)
    if rules.get("er_to_e"):
        text = er_to_e(text, rules.get("er_exceptions", []))
    if rules.get("silent_s"):
        text = silent_s(text, rules.get("s_exceptions", []))
    return text
