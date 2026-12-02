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
def image_stats(rgb):
    """rgb : float32 HxWx3 dans [0,1]."""
    lab = rgb2lab(rgb)
    L, a, b = lab[..., 0], lab[..., 1], lab[..., 2]
    chroma = np.hypot(a, b)
    return {
        "L_pct": np.percentile(L, PCTS).tolist(),
        "a_mean": float(a.mean()), "b_mean": float(b.mean()),
        "chroma_mean": float(chroma.mean()),
    }


def build_profile(images, name):
    """Moyenne des stats de plusieurs images de référence."""
    st = [image_stats(i) for i in images]
    prof = {"name": name, "n_images": len(st)}
    prof["L_pct"] = np.mean([s["L_pct"] for s in st], 0).tolist()
    for k in ("a_mean", "b_mean", "chroma_mean"):
        prof[k] = float(np.mean([s[k] for s in st]))
    prof["texture"] = texture_for_brightness(prof["L_pct"][4])  # éditable à la main
    return prof


def save_profile(prof, path):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(prof, f, indent=2)


def load_profile(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


# --- Application ----------------------------------------------------------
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

    # 1) Courbe de tons : on mappe les percentiles de L vers ceux du profil
    xs = np.array([0] + src["L_pct"] + [100], dtype=np.float32)
    ys = np.array([0] + prof["L_pct"] + [100], dtype=np.float32)
    xs = np.maximum.accumulate(xs + np.arange(len(xs)) * 1e-4)
    ys = np.maximum.accumulate(ys)
    L_new = np.interp(L, xs, ys)
    t = strength * tone
    L = L + (L_new - L) * t

    # 2) Couleur : décalage de dominante (a/b) + échelle de saturation
    c = strength * color
    a = a + (prof["a_mean"] - src["a_mean"]) * c
    b = b + (prof["b_mean"] - src["b_mean"]) * c
    sat = prof["chroma_mean"] / max(src["chroma_mean"], 1e-6)
    sat = 1 + (sat - 1) * c
    a, b = a * sat, b * sat

    return lab2rgb(np.stack([L, a, b], -1))


def distance(src_stats, prof):
    """Pour le mode auto : écart entre une image et un profil."""
    dl = np.abs(np.array(src_stats["L_pct"]) - np.array(prof["L_pct"])).mean()
    db = abs(src_stats["b_mean"] - prof["b_mean"])  # chaud/froid
    return float(dl + 0.5 * db)


# --- Texture (grain capteur, accentuation téléphone, JPEG) ----------------
DEFAULT_TEXTURE = {
    "grain": 0.3,          # bruit de luminance (unités L, 0-100) dans les tons moyens
    "shadow_boost": 1.0,   # le grain est (1 + shadow_boost) fois plus fort dans les noirs
    "chroma_grain": 0.25,  # bruit coloré, surtout dans les ombres
    "sharpen": 0.12,       # accentuation façon traitement smartphone
    "jpeg_quality": 88,    # 0 = pas de compression
}


def texture_for_brightness(L_median):
    """Valeurs de texture par défaut selon la luminosité du profil :
    plus la scène est sombre, plus il y a de grain (comme un vrai capteur)."""
    dark = float(np.clip((45 - L_median) / 35, 0, 1))  # 0 = jour, 1 = quasi noir
    t = dict(DEFAULT_TEXTURE)
    t["grain"] = round(0.3 + 1.2 * dark, 2)
    t["chroma_grain"] = round(0.25 + 1.1 * dark, 2)
    t["sharpen"] = round(0.12 - 0.06 * dark, 2)   # la nuit, le téléphone lisse plus
    t["jpeg_quality"] = int(88 - 6 * dark)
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


def apply_texture(rgb, tex, amount=1.0, seed=0):
    if amount <= 0:
        return rgb
    rng = np.random.default_rng(seed)
    lab = rgb2lab(rgb)
    L, a, b = lab[..., 0], lab[..., 1], lab[..., 2]
    h, w = L.shape
    size = 0.6 * max(1.0, w / 1200)  # taille du grain relative à la résolution

    # 1) accentuation (unsharp mask sur la luminance)
    L = L + tex["sharpen"] * amount * (L - _blur(L, 1.2))

    # 2) grain de luminance, plus fort dans les ombres, nul sur les blancs cramés
    shade = np.clip(1 - L / 100, 0, 1)
    sigma = tex["grain"] * (1 + tex["shadow_boost"] * shade ** 2) * np.clip((100 - L) / 8, 0, 1)
    L = L + _noise(L.shape, rng, size) * sigma * amount

    # 3) bruit chromatique, surtout dans les ombres
    cw = tex["chroma_grain"] * shade ** 1.5 * amount
    a = a + _noise(L.shape, rng, size * 1.8) * cw
    b = b + _noise(L.shape, rng, size * 1.8) * cw

    return lab2rgb(np.stack([np.clip(L, 0, 100), a, b], -1))


def jpeg_roundtrip(rgb, quality):
    if not quality or quality >= 100:
        return rgb
    import io
    from PIL import Image
    buf = io.BytesIO()
    Image.fromarray((np.clip(rgb, 0, 1) * 255).round().astype(np.uint8)).save(
        buf, "JPEG", quality=int(quality), subsampling=2)
    buf.seek(0)
    return np.asarray(Image.open(buf).convert("RGB")).astype(np.float32) / 255
