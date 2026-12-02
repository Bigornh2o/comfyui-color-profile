"""Crée un profil à partir d'un dossier de vraies photos.
Usage : python make_profile.py <dossier_photos> <nom_profil>
Exemple : python make_profile.py refs/nuit nuit   -> profiles/nuit.json"""
import os, sys, glob
import numpy as np
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from color_core import build_profile, save_profile

folder, name = sys.argv[1], sys.argv[2]
files = [f for e in ("jpg", "jpeg", "png", "webp")
         for f in glob.glob(os.path.join(folder, f"*.{e}"))]
imgs = [np.asarray(Image.open(f).convert("RGB")).astype(np.float32) / 255 for f in files]
if not imgs:
    sys.exit("Aucune image trouvée")
out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "profiles", name + ".json")
save_profile(build_profile(imgs, name), out)
print(f"Profil '{name}' créé à partir de {len(imgs)} image(s) -> {out}")
