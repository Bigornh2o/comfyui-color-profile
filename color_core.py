"""Coeur numpy : conversion LAB, création de profil, application du profil."""
import json
import numpy as np

PCTS = [1, 5, 10, 25, 50, 75, 90, 95, 99]

# --- sRGB <-> LAB (D65), numpy pur ---------------------------------------
_M = np.array([[0.4124564, 0.3575761, 0.1804375],
               [0.2126729, 0.7151522, 0.0721750],
               [0.0193339, 0.1191920, 0.9503041]], dtype=np.float32)
_MI = np.linalg.inv(_M).astype(np.float32)
_WP = np.array([0.95047, 1.0, 1.08883], dtype=np.float32)


def _lin(c):
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def _gam(c):
    c = np.clip(c, 0, 1)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)


def rgb2lab(rgb):
    xyz = _lin(rgb) @ _M.T / _WP
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    L = 116 * f[..., 1] - 16
    a = 500 * (f[..., 0] - f[..., 1])
    b = 200 * (f[..., 1] - f[..., 2])
    return np.stack([L, a, b], -1).astype(np.float32)


def lab2rgb(lab):
    fy = (lab[..., 0] + 16) / 116
    fx = fy + lab[..., 1] / 500
    fz = fy - lab[..., 2] / 200
    f = np.stack([fx, fy, fz], -1)
    xyz = np.where(f > 0.206893, f ** 3, (f - 16 / 116) / 7.787) * _WP
    return _gam(xyz @ _MI.T).astype(np.float32)


# --- Statistiques ---------------------------------------------------------
def sticker_mask(lab):
    """Pixels d'émojis / stickers rose-magenta saturés (ex. cœurs de censure) :
    exclus des stats car aucune peau ni décor n'a cette couleur."""
    a, b = lab[..., 1], lab[..., 2]
    return (a > 30) & (b < -3) & (np.hypot(a, b) > 35)


DETAIL_WIDTH = 1000  # le niveau de détail est mesuré à cette largeur pour comparer des images de tailles différentes


def detail_level(rgb):
    """Finesse de texture : bruit haute fréquence de la luminance dans les zones unies,
    mesuré à largeur fixe. Élevé = image piquée / pores marqués ; bas = rendu lissé de smartphone."""
    from PIL import Image
    h, w = rgb.shape[:2]
    if w != DETAIL_WIDTH:
        im = Image.fromarray((np.clip(rgb, 0, 1) * 255).round().astype(np.uint8))
        im = im.resize((DETAIL_WIDTH, max(1, round(h * DETAIL_WIDTH / w))), Image.LANCZOS)
        rgb = np.asarray(im).astype(np.float32) / 255
    lab = rgb2lab(rgb)
    L = lab[..., 0]
    r = L - _blur(L, 1.0)
    sm = _blur(L, 2.0)
    gy, gx = np.gradient(sm)
    flat = (np.hypot(gx, gy) < 0.5) & ~sticker_mask(lab)
    vals = []
    for lo, hi in ((0, 40), (40, 70), (70, 100)):
        m = flat & (sm >= lo) & (sm < hi)
        if m.sum() > 500:
            vals.append(1.4826 * np.median(np.abs(r[m])))
    return float(np.mean(vals)) if vals else 0.0


def _neutral_ab(lab):
    """Dominante mesurée uniquement sur les zones quasi neutres (murs, carrelage, draps blancs/gris) :
    c'est la vraie balance des blancs, indépendante des couleurs des vêtements ou du décor."""
    L, a, b = lab[..., 0], lab[..., 1], lab[..., 2]
    # candidats assez larges pour attraper un mur blanc teinté par une dominante...
    ch = np.hypot(a, b)
    m = (ch < 25) & (L > 40) & (L < 97) & ~sticker_mask(lab)
    if m.mean() < 0.01:
        return None
    # ... puis on ne garde que les 30 % les moins colorés : les vrais neutres de la scène, pas la peau
    m &= ch <= np.percentile(ch[m], 30)
    return [float(a[m].mean()), float(b[m].mean())]


def image_stats(rgb):
    """rgb : float32 HxWx3 dans [0,1]."""
    lab = rgb2lab(rgb)
    keep = ~sticker_mask(lab)
    if keep.mean() < 0.5:
        keep[:] = True
    L, a, b = lab[..., 0][keep], lab[..., 1][keep], lab[..., 2][keep]
    chroma = np.hypot(a, b)
    return {
        "L_pct": np.percentile(L, PCTS).tolist(),
        "a_mean": float(a.mean()), "b_mean": float(b.mean()),
        "chroma_mean": float(chroma.mean()),
        "detail": detail_level(rgb),
        "neutral_ab": _neutral_ab(lab),
        "width": int(rgb.shape[1]),
    }


def build_profile(images, name):
    """Moyenne des stats de plusieurs images de référence."""
    st = [image_stats(i) for i in images]
    prof = {"name": name, "n_images": len(st)}
    prof["L_pct"] = np.mean([s["L_pct"] for s in st], 0).tolist()
    for k in ("a_mean", "b_mean", "chroma_mean", "detail"):
        prof[k] = float(np.mean([s[k] for s in st]))
    nab = [s["neutral_ab"] for s in st if s.get("neutral_ab")]
    prof["neutral_ab"] = np.mean(nab, 0).tolist() if nab else None
    prof["texture"] = texture_for_brightness(prof["L_pct"][4])  # éditable à la main
    return prof


def save_profile(prof, path):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(prof, f, indent=2)


def load_profile(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


# --- Application ----------------------------------------------------------
TONE_MAX_SHIFT = 6.0   # écart de luminosité max appliqué par la courbe de tons (unités L, 0-100)
WB_MAX_SHIFT = 5.0     # correction max de la balance des blancs (unités a/b)
SAT_MAX_CHANGE = 0.12  # variation max de la saturation (±12 %)


def apply_profile(rgb, prof, strength=0.7, tone=1.0, color=1.0, src=None):
    """
    tone   : force de la correction luminosité/contraste (courbe de tons)
    color  : force de la correction balance des blancs + saturation
    strength : force globale (multiplie les deux)
    """
    lab = rgb2lab(rgb)
    if src is None:  # stats de l'image entière (à fournir quand rgb est un recadrage)
        src = image_stats(rgb)
    L, a, b = lab[..., 0], lab[..., 1], lab[..., 2]

    if prof.get("mode") == "relative":
        # profil générique : corrige les défauts constants du modèle, sans toucher à l'exposition de la scène
        c = strength * color
        sn = src.get("neutral_ab")
        if sn and sn[1] > 0:  # retire une partie de la dominante jaune, sans jamais bleuir l'image
            b = b - min(prof.get("wb_yellow_cut", 2.5), sn[1]) * c
        sat = 1 + (prof.get("sat_scale", 0.85) - 1) * c
        return lab2rgb(np.stack([L, a * sat, b * sat], -1))

    # 1) Courbe de tons : on mappe les percentiles de L vers ceux du profil
    xs = np.array([0] + src["L_pct"] + [100], dtype=np.float32)
    ys = np.array([0] + prof["L_pct"] + [100], dtype=np.float32)
    xs = np.maximum.accumulate(xs + np.arange(len(xs)) * 1e-4)
    ys = np.maximum.accumulate(ys)
    # décalage plafonné : les percentiles dépendent aussi du contenu (mur noir, carrelage blanc...),
    # donc on corrige le rendu sans réécrire l'exposition de la scène
    L_new = L + np.clip(np.interp(L, xs, ys) - L, -TONE_MAX_SHIFT, TONE_MAX_SHIFT)
    t = strength * tone
    L = L + (L_new - L) * t

    # 2) Couleur
    c = strength * color
    #   balance des blancs : uniquement à partir des zones neutres des deux côtés
    #   (les moyennes globales dépendent des vêtements et du décor : lingerie rouge, shorty bleu...)
    sn, pn = src.get("neutral_ab"), prof.get("neutral_ab")
    if sn and pn:
        da = float(np.clip(pn[0] - sn[0], -WB_MAX_SHIFT, WB_MAX_SHIFT))
        db = float(np.clip(pn[1] - sn[1], -WB_MAX_SHIFT, WB_MAX_SHIFT))
        a = a + da * c
        b = b + db * c
    #   saturation : ajustement léger et plafonné, pour la même raison
    sat = float(np.clip(prof["chroma_mean"] / max(src["chroma_mean"], 1e-6), 1 - SAT_MAX_CHANGE, 1 + SAT_MAX_CHANGE))
    sat = 1 + (sat - 1) * c
    a, b = a * sat, b * sat

    return lab2rgb(np.stack([L, a, b], -1))


def distance(src_stats, prof):
    """Pour le mode auto : écart entre une image et un profil (les profils génériques n'ont pas de scène)."""
    if prof.get("mode") == "relative":
        return float("inf")
    dl = np.abs(np.array(src_stats["L_pct"]) - np.array(prof["L_pct"])).mean()
    db = abs(src_stats["b_mean"] - prof["b_mean"])  # chaud/froid
    return float(dl + 0.5 * db)


# --- Texture (grain capteur, accentuation téléphone, JPEG) ----------------
DEFAULT_TEXTURE = {
    "grain": 0.3,          # bruit de luminance (unités L, 0-100) dans les tons moyens
    "shadow_boost": 1.0,   # le grain est (1 + shadow_boost) fois plus fort dans les noirs
    "chroma_grain": 0.25,  # bruit coloré, surtout dans les ombres
    "sharpen": 0.12,       # accentuation façon traitement smartphone
    "jpeg_quality": 95,    # 0 = pas de compression (minimum effectif : 95)
}


def texture_for_brightness(L_median):
    """Valeurs de texture par défaut selon la luminosité du profil :
    plus la scène est sombre, plus il y a de grain (comme un vrai capteur)."""
    dark = float(np.clip((45 - L_median) / 35, 0, 1))  # 0 = jour, 1 = quasi noir
    t = dict(DEFAULT_TEXTURE)
    t["grain"] = round(0.3 + 1.2 * dark, 2)
    t["chroma_grain"] = round(0.25 + 1.1 * dark, 2)
    t["sharpen"] = round(0.12 - 0.06 * dark, 2)   # la nuit, le téléphone lisse plus
    t["jpeg_quality"] = 95
    return t


def _blur(x, s):
    """Flou gaussien séparable (numpy pur)."""
    r = max(1, int(3 * s))
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / s) ** 2).astype(np.float32)
    k /= k.sum()
    p = np.pad(x, ((r, r), (0, 0)), mode="reflect")
    y = sum(k[i] * p[i:i + x.shape[0]] for i in range(2 * r + 1))
    p = np.pad(y, ((0, 0), (r, r)), mode="reflect")
    return sum(k[i] * p[:, i:i + x.shape[1]] for i in range(2 * r + 1))


def _noise(shape, rng, size):
    n = rng.standard_normal(shape).astype(np.float32)
    if size > 0.3:
        n = _blur(n, size)
        n /= n.std() + 1e-6
    return n


DETAIL_CEIL = 0.32   # niveau de détail maximal visé (une ref avec un tissu très texturé fausse la mesure)
DETAIL_FLOOR = 0.28  # niveau de détail minimal visé : en dessous, le rendu paraît flou
SOFTEN_SIGMA = 1.5   # rayon du lissage, en pixels à DETAIL_WIDTH
SOFTEN_MAX = 0.6    # force maximale du lissage (au-delà, la peau devient cireuse et floue)
_SOFTEN_CACHE = {}


def _soften(L, a, b, t, sig):
    """Lissage qui préserve les contours, comme le débruitage d'un smartphone :
    il agit sur les zones unies (peau, murs) et épargne les contours (yeux, cils, mèches)."""
    Lb = _blur(L, sig)
    gy, gx = np.gradient(_blur(L, sig * 1.5))
    edge = np.hypot(gx, gy) * max(sig, 1.0)          # force du contour, indépendante de la résolution
    wgt = t * np.clip(1 - (edge - 1.5) / 3.0, 0, 1)  # 1 sur les zones unies, 0 sur les contours nets
    return (L + (Lb - L) * wgt,
            a + (_blur(a, sig * 1.5) - a) * wgt,
            b + (_blur(b, sig * 1.5) - b) * wgt)


def soften_strength(frame, target):
    """Cherche (par dichotomie) la force de lissage qui ramène le niveau de détail de `frame`
    (image entière, n'importe quelle taille) à `target`. Résultat mis en cache."""
    key = (frame.shape, round(float(frame[::37, ::37].sum()), 3), round(target, 4))
    if key in _SOFTEN_CACHE:
        return _SOFTEN_CACHE[key]
    from PIL import Image
    h, w = frame.shape[:2]
    if w != DETAIL_WIDTH:
        im = Image.fromarray((np.clip(frame, 0, 1) * 255).round().astype(np.uint8))
        frame = np.asarray(im.resize((DETAIL_WIDTH, max(1, round(h * DETAIL_WIDTH / w))), Image.LANCZOS)
                           ).astype(np.float32) / 255
    lab = rgb2lab(frame)
    L, a, b = lab[..., 0], lab[..., 1], lab[..., 2]
    if detail_level(frame) <= target:
        t = 0.0
    else:
        lo, hi = 0.0, SOFTEN_MAX
        for _ in range(7):
            mid = (lo + hi) / 2
            d = detail_level(lab2rgb(np.stack(_soften(L, a, b, mid, SOFTEN_SIGMA), -1)))
            lo, hi = (mid, hi) if d > target else (lo, mid)
        t = (lo + hi) / 2
    _SOFTEN_CACHE[key] = t
    return t


def apply_texture(rgb, tex, amount=1.0, seed=0, src_detail=None, target_detail=None, px_width=None,
                  frame=None):
    """target_detail : niveau de détail (detail_level) visé, celui du profil.
    px_width : largeur de l'image entière en pixels (utile quand rgb est un recadrage ou un aperçu).
    frame : image entière servant à calculer la force du lissage (par défaut rgb)."""
    if amount <= 0:
        return rgb
    rng = np.random.default_rng(seed)
    lab = rgb2lab(rgb)
    L, a, b = lab[..., 0], lab[..., 1], lab[..., 2]
    h, w = L.shape
    w = px_width or w
    size = 0.6 * max(1.0, w / 1200)  # taille du grain relative à la résolution

    # 0) lissage : si la génération est plus piquée que les vraies photos du profil,
    #    on retire du micro-détail (comme le débruitage d'un smartphone), jusqu'au niveau du profil
    grain, chroma_grain = tex["grain"], tex["chroma_grain"]
    if target_detail:
        # plancher : une ref très douce (capture d'écran recompressée, photo basse résolution)
        # ne doit pas rendre la génération floue
        target_detail = min(max(target_detail, DETAIL_FLOOR), DETAIL_CEIL)
        base = src_detail if src_detail is not None else target_detail
        if src_detail and src_detail > target_detail * 1.1:
            t = soften_strength(rgb if frame is None else frame, target_detail * 0.75) * min(amount, 1.0)
            if t > 0:
                L, a, b = _soften(L, a, b, t, SOFTEN_SIGMA * w / DETAIL_WIDTH)
            base = target_detail * 0.75
        # le grain complète ce qui manque pour atteindre le niveau de détail du profil
        # (les résidus s'additionnent en quadrature ; 1 unité de grain ≈ 1 unité de détail).
        # Les valeurs grain / chroma_grain du profil servent de plafond.
        need = float(np.sqrt(max(target_detail ** 2 - base ** 2, 0.0)))
        if grain > 0:
            chroma_grain = chroma_grain * min(1.0, need / grain)
        grain = min(grain, need)

    # 1) accentuation (unsharp mask sur la luminance)
    L = L + tex["sharpen"] * amount * (L - _blur(L, 1.2))

    # 2) grain de luminance, plus fort dans les ombres, nul sur les blancs cramés
    shade = np.clip(1 - L / 100, 0, 1)
    sigma = grain * (1 + tex["shadow_boost"] * shade ** 2) * np.clip((100 - L) / 8, 0, 1)
    L = L + _noise(L.shape, rng, size) * sigma * amount

    # 3) bruit chromatique, surtout dans les ombres
    cw = chroma_grain * shade ** 1.5 * amount
    a = a + _noise(L.shape, rng, size * 1.8) * cw
    b = b + _noise(L.shape, rng, size * 1.8) * cw

    return lab2rgb(np.stack([np.clip(L, 0, 100), a, b], -1))


JPEG_MIN_QUALITY = 95  # en dessous, la compression floute nettement l'image (≈ -25 % de détail à 88)


def jpeg_roundtrip(rgb, quality):
    if not quality or quality >= 100:
        return rgb
    quality = max(int(quality), JPEG_MIN_QUALITY)
    import io
    from PIL import Image
    buf = io.BytesIO()
    Image.fromarray((np.clip(rgb, 0, 1) * 255).round().astype(np.uint8)).save(
        buf, "JPEG", quality=int(quality), subsampling=2)
    buf.seek(0)
    return np.asarray(Image.open(buf).convert("RGB")).astype(np.float32) / 255
