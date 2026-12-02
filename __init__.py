"""ComfyUI custom node : Color Profile Match
Applique un profil colorimétrique + texture (créé à partir de vraies photos) à une génération,
sans avoir besoin de l'image de référence dans le workflow.
Interface : aperçu avant/après en direct + création de profil par glisser-déposer (dossier web/)."""
import os, glob, io, re, base64, asyncio
import numpy as np
import torch
from PIL import Image

try:  # photos iPhone (HEIC) : lisibles si pillow-heif est installé (pip install pillow-heif)
    from pillow_heif import register_heif_opener
    register_heif_opener()
    HEIF_OK = True
except ImportError:
    HEIF_OK = False

import importlib, subprocess, sys, threading
from . import color_core as _color_core

NODE_DIR = os.path.dirname(os.path.abspath(__file__))
_CORE_PATH = os.path.join(NODE_DIR, "color_core.py")
_core_mtime = os.path.getmtime(_CORE_PATH)


def _cc():
    """Module de traitement, rechargé à chaud si color_core.py a changé (ex. après un git pull) :
    les améliorations du traitement s'appliquent sans redémarrer ComfyUI."""
    global _color_core, _core_mtime
    try:
        m = os.path.getmtime(_CORE_PATH)
        if m != _core_mtime:
            _color_core = importlib.reload(_color_core)
            _core_mtime = m
            print("[Color Profile Match] traitement rechargé")
    except Exception as e:
        print(f"[Color Profile Match] rechargement impossible : {e}")
    return _color_core

PROFILE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "profiles")
WEB_DIRECTORY = "./web"

PREVIEW_MAX = 768   # côté max de l'aperçu "image entière"
ZOOM_SIZE = 640     # taille du recadrage "zoom 100 %"
AUTO_NEAR = 6.0     # mode auto : écart image/profil en dessous duquel la correction est appliquée à 100 %
AUTO_FAR = 13.0     # ... et au-delà duquel elle est désactivée (seule la texture reste)
_CACHE = {}         # node_id -> {"full", "small", "stats"} : dernière image reçue par le node


def _profiles():
    names = sorted(os.path.splitext(os.path.basename(p))[0]
                   for p in glob.glob(os.path.join(PROFILE_DIR, "*.json")))
    return names or ["(aucun profil)"]


def _load_all():
    return {n: _cc().load_profile(os.path.join(PROFILE_DIR, n + ".json"))
            for n in _profiles() if n != "(aucun profil)"}


def _process(rgb, profs, profile, strength, tone, color, texture, jpeg, seed, stats=None, px_width=None,
             frame=None):
    """Pipeline complet en une passe. stats = stats de l'image entière (si rgb est un recadrage)."""
    stats = stats or _cc().image_stats(rgb)
    label = profile
    if profile == "auto":
        scene = [n for n in profs if profs[n].get("mode") != "relative"]
        generic = next((n for n in profs if profs[n].get("mode") == "relative"), None)
        name = min(scene, key=lambda n: _cc().distance(stats, profs[n])) if scene else generic
        # garde-fou : si même le profil le plus proche correspond mal à la scène (ex. soirée à la lampe
        # alors qu'il n'y a que des profils de jour), on atténue la correction lumière/couleur au lieu
        # de forcer l'image vers ce profil. La texture, elle, s'applique toujours.
        fit = float(np.clip((AUTO_FAR - _cc().distance(stats, profs[name])) / (AUTO_FAR - AUTO_NEAR), 0, 1))
        if fit < 0.5 and generic:
            # aucun profil de scène ne colle : on applique la correction générique « téléphone »
            name, fit = generic, 1.0
        strength *= fit
        label = name if fit >= 0.99 else f"{name} ({round(fit * 100)} %)"
    else:
        name = profile
    prof = profs[name]
    res = _cc().apply_profile(rgb, prof, strength, tone, color, src=stats)
    tex = {**_cc().DEFAULT_TEXTURE, **prof.get("texture", {})}
    res = _cc().apply_texture(res, tex, texture, seed, src_detail=stats.get("detail"),
                        target_detail=prof.get("detail"), px_width=px_width, frame=frame)
    if jpeg and texture > 0:
        res = _cc().jpeg_roundtrip(res, tex["jpeg_quality"])
    return res, label


def _downscale(rgb, m):
    h, w = rgb.shape[:2]
    s = m / max(h, w)
    if s >= 1:
        return rgb
    im = Image.fromarray((np.clip(rgb, 0, 1) * 255).round().astype(np.uint8))
    im = im.resize((round(w * s), round(h * s)), Image.LANCZOS)
    return np.asarray(im).astype(np.float32) / 255


class ColorProfileMatch:
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "image": ("IMAGE",),
                "profile": (["auto"] + _profiles(),),
                "strength": ("FLOAT", {"default": 0.7, "min": 0.0, "max": 1.0, "step": 0.05}),
                "tone": ("FLOAT", {"default": 1.0, "min": 0.0, "max": 1.0, "step": 0.05,
                                   "tooltip": "Correction luminosité / contraste"}),
                "color": ("FLOAT", {"default": 1.0, "min": 0.0, "max": 1.0, "step": 0.05,
                                    "tooltip": "Correction balance des blancs / saturation"}),
                "texture": ("FLOAT", {"default": 1.0, "min": 0.0, "max": 2.0, "step": 0.05,
                                      "tooltip": "Grain capteur + accentuation smartphone (0 = off)"}),
                "jpeg": ("BOOLEAN", {"default": False,
                                     "tooltip": "Légère compression JPEG (qualité définie dans le profil)"}),
                "seed": ("INT", {"default": 0, "min": 0, "max": 2**31 - 1,
                                 "control_after_generate": True,
                                 "tooltip": "Graine du grain (aléatoire par défaut : un motif de grain différent par image)"}),
            },
            "hidden": {"unique_id": "UNIQUE_ID"},
        }

    RETURN_TYPES = ("IMAGE", "STRING")
    RETURN_NAMES = ("image", "profile_used")
    FUNCTION = "run"
    CATEGORY = "image/color"

    def run(self, image, profile, strength, tone, color, texture, jpeg, seed, unique_id=None):
        profs = _load_all()
        if not profs:
            return {"ui": {"cpm": [{"used": "aucun profil"}]}, "result": (image, "aucun profil trouvé")}
        out, used = [], []
        for i, img in enumerate(image):  # batch
            rgb = img.cpu().numpy().astype(np.float32)
            if i == 0:  # on garde la 1re image pour l'aperçu en direct
                entry = {"full": rgb, "small": _downscale(rgb, PREVIEW_MAX), "stats": _cc().image_stats(rgb)}
                _CACHE[str(unique_id)] = entry
                _CACHE["__last__"] = entry
            res, name = _process(rgb, profs, profile, strength, tone, color, texture, jpeg, seed + i)
            used.append(name)
            out.append(torch.from_numpy(res))
        used_s = ", ".join(used)
        return {"ui": {"cpm": [{"used": used_s}]},
                "result": (torch.stack(out).to(image.device), used_s)}


# --- Routes serveur pour l'interface ----------------------------------------
def _b64(rgb):
    buf = io.BytesIO()
    Image.fromarray((np.clip(rgb, 0, 1) * 255).round().astype(np.uint8)).save(buf, "JPEG", quality=90)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def _preview(p):
    entry = _CACHE.get(str(p.get("node_id"))) or _CACHE.get("__last__")
    if entry is None:
        return {"ok": False, "error": "no_image"}
    profs = _load_all()
    if not profs:
        return {"ok": False, "error": "no_profile"}
    profile = p.get("profile", "auto")
    if profile != "auto" and profile not in profs:
        profile = "auto"
    if p.get("zoom"):
        full = entry["full"]
        h, w = full.shape[:2]
        z = min(ZOOM_SIZE, h, w)
        cx, cy = float(p.get("cx", 0.5)) * w, float(p.get("cy", 0.35)) * h
        x0 = int(np.clip(cx - z / 2, 0, w - z))
        y0 = int(np.clip(cy - z / 2, 0, h - z))
        src = full[y0:y0 + z, x0:x0 + z]
        px_width = w
    else:
        src = entry["small"]
        px_width = src.shape[1]
    res, name = _process(src, profs, profile, float(p.get("strength", 0.7)), float(p.get("tone", 1)),
                         float(p.get("color", 1)), float(p.get("texture", 1)),
                         bool(p.get("jpeg", False)), int(p.get("seed", 0)), stats=entry["stats"],
                         px_width=px_width, frame=entry["full"])  # même force de lissage que le rendu final
    return {"ok": True, "before": _b64(src), "after": _b64(res), "used": name}


def _create(name, blobs):
    name = re.sub(r"[^A-Za-z0-9_-]", "_", name.strip())[:40]
    if not name:
        return {"ok": False, "error": "Nom invalide"}
    imgs, heic = [], False
    for b in blobs:
        try:
            im = Image.open(io.BytesIO(b)).convert("RGB")
            im.thumbnail((1600, 1600))
            imgs.append(np.asarray(im).astype(np.float32) / 255)
        except Exception:
            heic |= b[4:12] in (b"ftypheic", b"ftypheix", b"ftypmif1", b"ftyphevc")
    if not imgs:
        if heic and not HEIF_OK:
            return {"ok": False, "error": "Photos HEIC : installe pillow-heif (pip install pillow-heif) puis redémarre ComfyUI"}
        return {"ok": False, "error": "Aucune image lisible"}
    prof = _cc().build_profile(imgs, name)
    os.makedirs(PROFILE_DIR, exist_ok=True)
    _cc().save_profile(prof, os.path.join(PROFILE_DIR, name + ".json"))
    return {"ok": True, "name": name, "n": len(imgs), "profiles": _profiles()}


def _git(*args):
    r = subprocess.run(["git", "-C", NODE_DIR, *args], capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout).strip() or "git a échoué")
    return r.stdout.strip()


def _update():
    """git pull du node. Le traitement se recharge tout seul ; indique s'il faut
    recharger la page (interface modifiée) ou redémarrer ComfyUI (node modifié)."""
    try:
        old = _git("rev-parse", "HEAD")
        _git("pull", "--ff-only")
        new = _git("rev-parse", "HEAD")
    except FileNotFoundError:
        return {"ok": False, "error": "git n'est pas installé"}
    except Exception as e:
        return {"ok": False, "error": str(e)}
    if old == new:
        return {"ok": True, "updated": False, "version": new[:7]}
    files = _git("diff", "--name-only", old, new).splitlines()
    return {"ok": True, "updated": True, "version": new[:7], "files": files,
            "restart": "__init__.py" in files,
            "reload_page": any(f.startswith("web/") for f in files)}


def _restart():
    """Redémarre ComfyUI avec les mêmes arguments (même principe que ComfyUI-Manager)."""
    print("[Color Profile Match] redémarrage de ComfyUI…")
    sys.stdout.flush()
    os.execv(sys.executable, [sys.executable] + sys.argv)


try:
    from server import PromptServer
    from aiohttp import web

    routes = PromptServer.instance.routes

    @routes.post("/color_profile/preview")
    async def _r_preview(request):
        p = await request.json()
        try:
            return web.json_response(await asyncio.to_thread(_preview, p))
        except Exception as e:
            return web.json_response({"ok": False, "error": str(e)})

    @routes.get("/color_profile/list")
    async def _r_list(request):
        return web.json_response({"profiles": _profiles()})

    @routes.post("/color_profile/create")
    async def _r_create(request):
        data = await request.post()
        name = str(data.get("name", ""))
        blobs = [f.file.read() for f in data.getall("files", []) if hasattr(f, "file")]
        try:
            return web.json_response(await asyncio.to_thread(_create, name, blobs))
        except Exception as e:
            return web.json_response({"ok": False, "error": str(e)})
    @routes.post("/color_profile/update")
    async def _r_update(request):
        return web.json_response(await asyncio.to_thread(_update))

    @routes.post("/color_profile/restart")
    async def _r_restart(request):
        threading.Timer(0.8, _restart).start()  # laisse partir la réponse avant de redémarrer
        return web.json_response({"ok": True})
except Exception as e:  # ComfyUI absent (tests) : le node marche sans l'interface
    print(f"[Color Profile Match] routes non enregistrées : {e}")


NODE_CLASS_MAPPINGS = {"ColorProfileMatch": ColorProfileMatch}
NODE_DISPLAY_NAME_MAPPINGS = {"ColorProfileMatch": "Color Profile Match"}
__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS", "WEB_DIRECTORY"]
