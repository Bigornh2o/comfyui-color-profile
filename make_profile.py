"""Crée un profil à partir d'un dossier de vraies photos.
Usage : python make_profile.py <dossier_photos> <nom_profil>
Exemple : python make_profile.py refs/nuit nuit   -> profiles/nuit.json"""
import os, sys
import numpy as np
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from color_core import build_profile, save_profile

EXTS = {".jpg", ".jpeg", ".png", ".webp"}
try:  # photos iPhone (HEIC) : pip install pillow-heif
    from pillow_heif import register_heif_opener
    register_heif_opener()
    EXTS |= {".heic", ".heif"}
except ImportError:
    pass

folder, name = sys.argv[1], sys.argv[2]
# extensions insensibles à la casse (.JPG des iPhone sous Linux)
files = sorted(os.path.join(folder, f) for f in os.listdir(folder)
               if os.path.splitext(f)[1].lower() in EXTS)
imgs = [np.asarray(Image.open(f).convert("RGB")).astype(np.float32) / 255 for f in files]
if not imgs:
    sys.exit("Aucune image trouvée")
out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "profiles", name + ".json")
save_profile(build_profile(imgs, name), out)
print(f"Profil '{name}' créé à partir de {len(imgs)} image(s) -> {out}")
