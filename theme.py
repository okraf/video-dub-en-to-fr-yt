"""
Thème visuel de la vidéo (waveform_render.py) et de la vignette (thumbnail.py).

Sans fichier : le rendu historique (fond beige, barres vert olive, titre
centré en capitales, League Spartan). Avec --theme <fichier.json> (voir
theme.example.json) : fond couleur ou image, couleurs, polices, filet
d'accent, logo, crédit, position de chaque élément. Les clés absentes du
fichier gardent la valeur par défaut. Les chemins relatifs se lisent depuis
le dossier du fichier de thème.

Couleurs : "#RRGGBB" ou "#RRGGBBAA" (transparence).
Ancres : top-left, top-right, bottom-left, bottom-right, center-left, center.
"""

import copy
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
DEFAULT_FONT = str(HERE / "fonts" / "LeagueSpartan-Bold.ttf")

DEFAULT = {
    "video": {
        "size": [1920, 1080],
        "fps": 24,
        "background": {"color": "#F0ECDC"},
        "bars": {"color": "#5D6E40", "count": 48, "width": 16, "gap": 8, "radius": 8,
                 "min_h": 16, "max_h": 416, "center": [960, 540], "mirror": False},
        "text": None,
        "logo": None,
        "credit": None,
    },
    "thumbnail": {
        "size": [1280, 720],
        "background": {"color": "#F0ECDC"},
        "text": {"anchor": "center", "align": "center", "x": 640, "y": 360, "max_width": 1080,
                 "uppercase": True,
                 "title": {"font": DEFAULT_FONT, "size": 110, "min_size": 24, "color": "#4D452B",
                           "line_height": 1.1, "fit": "shrink"},
                 "subtitle": {"font": DEFAULT_FONT, "size": 56, "min_size": 24, "color": "#5D6E40",
                              "fit": "shrink"},
                 "gap": 30, "rule": None},
        "wave": None,
        "logo": None,
        "credit": None,
    },
}


def _merge(base, over):
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def _resolve_paths(node, root):
    if isinstance(node, dict):
        for k, v in node.items():
            if k in ("font", "image") and isinstance(v, str) and not Path(v).is_absolute():
                node[k] = str((root / v).resolve())
            else:
                _resolve_paths(v, root)
    elif isinstance(node, list):
        for x in node:
            _resolve_paths(x, root)


def load(path, part):
    """part = "video" ou "thumbnail"."""
    over = {}
    if path:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        _resolve_paths(data, Path(path).resolve().parent)
        over = data.get(part, {})
    return _merge(DEFAULT[part], over)


def rgba(c):
    c = c.lstrip("#")
    if len(c) == 6:
        c += "FF"
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4, 6))


def font(spec, size=None):
    f = ImageFont.truetype(spec.get("font", DEFAULT_FONT), int(size or spec["size"]))
    if spec.get("weight"):
        try:  # police variable : graisse demandée
            f.set_variation_by_axes([spec["weight"]])
        except Exception:
            pass
    return f


def background(spec, size):
    if spec.get("image"):
        img = Image.open(spec["image"]).convert("RGBA")
        if img.size != tuple(size):
            img = img.resize(tuple(size), Image.LANCZOS)
        return img
    return Image.new("RGBA", tuple(size), rgba(spec.get("color", "#000000")))


def _anchor_xy(anchor, x, y, w, h):
    vert, _, horiz = anchor.partition("-") if "-" in anchor else (anchor, "", anchor)
    if anchor == "center":
        return x - w / 2, y - h / 2
    left = x if horiz == "left" else (x - w if horiz == "right" else x - w / 2)
    top = y if vert == "top" else (y - h if vert == "bottom" else y - h / 2)
    return left, top


def _wrap(draw, text, f, max_w):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if cur and draw.textlength(t, font=f) > max_w:
            lines.append(cur)
            cur = w
        else:
            cur = t
    if cur:
        lines.append(cur)
    return lines


def _layout_text(draw, text, spec, max_w):
    """Renvoie (police, lignes). fit = shrink (une ligne, taille réduite) ou wrap."""
    if spec.get("fit", "wrap") == "shrink":
        size = spec["size"]
        while size > spec.get("min_size", 12):
            f = font(spec, size)
            if draw.textlength(text, font=f) <= max_w:
                return f, [text]
            size -= 2
        return font(spec, spec.get("min_size", 12)), [text]
    f = font(spec)
    return f, _wrap(draw, text, f, max_w)


def draw_text_block(img, spec, title, subtitle=""):
    """Titre (une ou plusieurs lignes), filet d'accent, sous-titre, empilés."""
    if not spec or not title:
        return
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    if spec.get("uppercase"):
        title, subtitle = title.upper(), (subtitle or "").upper()
    max_w = spec.get("max_width", img.size[0])

    tf, tlines = _layout_text(d, title, spec["title"], max_w)
    asc, desc = tf.getmetrics()
    t_lh = int(tf.size * spec["title"].get("line_height", 1.15))
    items, h = [], 0
    for i, line in enumerate(tlines):
        items.append(("text", line, tf, spec["title"]["color"], h))
        h += t_lh if i < len(tlines) - 1 else asc
    rule = spec.get("rule")
    if rule:
        h += rule.get("gap_before", 24)
        items.append(("rule", rule, None, None, h))
        h += rule["height"] + rule.get("gap_after", 20)
    elif subtitle:
        h += spec.get("gap", 24)
    if subtitle:
        sf, slines = _layout_text(d, subtitle, spec["subtitle"], max_w)
        s_lh = int(sf.size * spec["subtitle"].get("line_height", 1.3))
        for line in slines:
            items.append(("text", line, sf, spec["subtitle"]["color"], h))
            h += s_lh
    block_w = max([d.textlength(i[1], font=i[2]) for i in items if i[0] == "text"])
    if spec.get("align", "left") == "left":
        block_w = max_w if spec.get("anchor", "top-left").endswith("left") else block_w
    x0, y0 = _anchor_xy(spec.get("anchor", "top-left"), spec["x"], spec["y"], block_w, h)

    for kind, a, f, color, dy in items:
        if kind == "text":
            w = d.textlength(a, font=f)
            x = x0 + (block_w - w) / 2 if spec.get("align") == "center" else x0
            d.text((x, y0 + dy), a, font=f, fill=rgba(color), anchor="la")
        else:
            x = x0 + (block_w - a["width"]) / 2 if spec.get("align") == "center" else x0
            d.rectangle([x, y0 + dy, x + a["width"] - 1, y0 + dy + a["height"] - 1], fill=rgba(a["color"]))
    img.alpha_composite(layer)


def draw_credit(img, spec, text):
    if not spec or not text:
        return
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    f = font(spec)
    w = d.textlength(text, font=f)
    asc, desc = f.getmetrics()
    x, y = _anchor_xy(spec.get("anchor", "bottom-right"), spec["x"], spec["y"], w, asc + desc)
    d.text((x, y), text, font=f, fill=rgba(spec["color"]), anchor="la")
    img.alpha_composite(layer)


def paste_logo(img, spec):
    if not spec or not spec.get("image"):
        return
    if not Path(spec["image"]).exists():
        print(f"[thème] logo introuvable, ignoré : {spec['image']}")
        return
    logo = Image.open(spec["image"]).convert("RGBA")
    w = int(spec["width"])
    logo = logo.resize((w, round(logo.height * w / logo.width)), Image.LANCZOS)
    x, y = _anchor_xy(spec.get("anchor", "bottom-left"), spec["x"], spec["y"], logo.width, logo.height)
    img.alpha_composite(logo, (round(x), round(y)))


def bar_geometry(spec):
    n, bw, gap = spec["count"], spec["width"], spec["gap"]
    total = n * bw + (n - 1) * gap
    cx, cy = spec["center"]
    x0 = round(cx - total / 2)
    return [x0 + i * (bw + gap) for i in range(n)], cy


def mirror_heights(values, n):
    """n barres symétriques à partir de n/2 valeurs (graves au centre)."""
    half = values[: (n + 1) // 2]
    return np.concatenate([half[::-1], half[: n // 2]])


def draw_bars_np(frame, spec, heights, xs, cy, color):
    """Barres sur un tableau numpy RGB (H, W, 3) float32, bords haut et bas
    anti-crénelés (mouvement fluide au sous-pixel), coins arrondis de
    'radius' pixels approchés par une couverture partielle."""
    bw, r = spec["width"], spec.get("radius", 0)
    a = color[3] / 255.0
    col = np.array(color[:3], dtype=np.float32)
    H = frame.shape[0]
    for x, h in zip(xs, heights):
        y0f, y1f = cy - h / 2, cy + h / 2
        yi0, yi1 = int(np.floor(y0f)), int(np.ceil(y1f))
        yi0, yi1 = max(0, yi0), min(H, yi1)
        if yi1 <= yi0:
            continue
        cov = np.ones(yi1 - yi0, dtype=np.float32)
        cov[0] = min(cov[0], 1 - (y0f - np.floor(y0f)))
        cov[-1] = min(cov[-1], 1 - (np.ceil(y1f) - y1f)) if yi1 - yi0 > 1 else cov[-1]
        sl = frame[yi0:yi1, x:x + bw]
        alpha = (cov * a)[:, None, None]
        if r and yi1 - yi0 > 2 * r and bw > 2 * r:
            alpha = np.repeat(alpha, bw, axis=1)
            for k in range(r):  # coins : couverture partielle
                c = ((k + 1) / (r + 1)) ** 0.8
                for row in (k, -1 - k):
                    for colx in range(r - k):
                        alpha[row, colx, 0] *= c
                        alpha[row, -1 - colx, 0] *= c
        sl[:] = sl * (1 - alpha) + col * alpha


def static_wave(img, spec, seed=3):
    """Forme d'onde décorative (vignette) : barres fixes, enveloppe en cloche."""
    if not spec:
        return
    n = spec["count"]
    rng = np.random.default_rng(seed)
    t = np.linspace(-1, 1, n)
    env = 0.25 + 0.75 * np.exp(-(t / 0.55) ** 2)
    vals = env * (0.45 + 0.55 * rng.random(n))
    if spec.get("mirror"):
        vals = mirror_heights(vals[n // 2:], n)
    heights = spec["min_h"] + (spec["max_h"] - spec["min_h"]) * vals
    xs, cy = bar_geometry(spec)
    arr = np.asarray(img).astype(np.float32)
    rgb = arr[:, :, :3].copy()
    draw_bars_np(rgb, spec, heights, xs, cy, rgba(spec["color"]))
    arr[:, :, :3] = rgb
    img.paste(Image.fromarray(arr.astype(np.uint8), "RGBA"))
