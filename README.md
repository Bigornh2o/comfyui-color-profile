# Color Profile Match for ComfyUI

A ComfyUI node that makes AI generations look like real smartphone photos. It applies a **color profile** built from real photos (white balance, saturation, tone curve) and a **sensor-style texture** (grain, phone sharpening, light JPEG compression). All of it happens in a single pass, and the reference image doesn't need to be in your workflow.

It also has a built-in UI with a live before/after preview and drag-and-drop profile creation.

![UI](docs/ui.png)

## Features

- **Color profiles** – each profile stores the tone curve (luminance percentiles), color cast and saturation of one or more reference photos.
- **Generic `telephone` correction (default)** – fixes the constant flaws measured on generation vs. real-photo pairs: saturation too high (×1.13–1.32), yellow cast on neutral surfaces, over-sharp skin. It never touches exposure, so it works on any scene without a reference photo.
- **Auto mode** – uses a scene profile only when one fits the image well (built from several real photos of the same lighting); otherwise it applies the generic `telephone` correction. The applied profile shows in `profile_used`.
- **Texture** – luminance grain that gets stronger in the shadows, chroma noise, smartphone-style sharpening and light JPEG compression. Darker profiles get more grain automatically.
- **Live preview** – a before/after slider that updates as you change any setting, without re-running the workflow.
- **100 % zoom** – double-click the preview to inspect grain at full resolution.
- **Profile creation in the UI** – drop 1–5 real photos, name the profile, click *Create*.
- Pure NumPy processing, so it needs no extra dependencies.

## Installation

### Via git (recommended)

```bash
cd ComfyUI/custom_nodes
git clone https://github.com/Bigornh2o/comfyui-color-profile.git
```

Restart ComfyUI, then reload the browser page.

### Update

Click **⟳ Update node** in the node. It runs `git pull` and then:
- applies processing changes immediately (the processing module hot-reloads, no restart needed),
- reloads the page if the UI changed,
- restarts ComfyUI automatically (same command-line arguments) if the node definition changed, then reloads the page.

Manual alternative:

```bash
cd ComfyUI/custom_nodes/comfyui-color-profile
git pull
```

Processing changes apply on the next run. If `__init__.py` changed, restart ComfyUI; if `web/` changed, reload the page.

### Manual

Download the repository as a ZIP, extract it into `ComfyUI/custom_nodes/comfyui-color-profile`, restart ComfyUI and reload the page.

### Requirements

`numpy` and `Pillow` (both already shipped with ComfyUI).

Optional: `pip install pillow-heif` to build profiles from iPhone HEIC photos (restart ComfyUI afterwards).

## Usage

1. Add **Color Profile Match** (category `image/color`) between your **VAE Decode** and **Save Image** nodes.
2. Run the workflow once. This fills the preview.
3. Adjust the settings and watch the preview update live.

| Input | Description |
|---|---|
| `profile` | `auto` picks the closest profile, or choose one manually |
| `strength` | Overall strength of the color correction (0–1) |
| `tone` | Brightness / contrast correction (0–1) |
| `color` | White balance / saturation correction (0–1) |
| `texture` | Grain + sharpening amount (0 = off, 1 = profile default, 2 = double) |
| `jpeg` | Optional light JPEG compression (off by default; quality from the profile, never below 95) |
| `seed` | Grain seed (randomized after each run by default, so every image gets its own grain pattern) |

| Output | Description |
|---|---|
| `image` | Corrected image |
| `profile_used` | Name of the profile that was applied (useful in auto mode) |

## Creating profiles

Scene profiles are optional. Build them from **3–5 real photos with the same kind of light** (e.g. night in a car with neon light). A profile made from a single photo only matches that photo's scene.

**From the UI:** open *＋ New profile* in the node, drop 1–5 real photos taken in the same kind of light, name the profile and click *Create*. You can use it right away, without restarting.

**From the command line:**

```bash
cd ComfyUI/custom_nodes/comfyui-color-profile
python make_profile.py path/to/photos night
```

This creates `profiles/night.json`.

### Tips

- Make one profile per lighting situation: `day`, `evening`, `night`, `bathroom`…
- 3–5 photos per profile give more stable results than a single photo.
- Texture values are stored in the `texture` section of each profile JSON and can be edited by hand:

```json
"texture": {
  "grain": 0.3,
  "shadow_boost": 1.0,
  "chroma_grain": 0.25,
  "sharpen": 0.12,
  "jpeg_quality": 88
}
```

## How it works

1. **Tone** – the luminance (CIELAB L) percentiles of the image are remapped onto those of the profile.
2. **Color** – the a/b color cast is shifted toward the profile's, and chroma is scaled to match its saturation.
3. **Detail matching** – each profile stores the fine-detail level of its reference photos (high-frequency luminance noise in flat areas, measured at a fixed 1000 px width). If the generation is crisper than the references (typical AI pore/skin texture), it is softened just enough to match, like smartphone noise reduction. The softening is edge-aware: flat areas (skin, walls) are smoothed while eyes, lashes and hair edges stay sharp.
4. **Texture** – unsharp mask on luminance, then correlated luminance grain (stronger in the shadows) and chroma noise in the shadows. The grain fills only what is missing to reach the profile's detail level, capped by the profile's `grain` value. An optional JPEG round-trip comes last.

Pink/magenta emoji stickers (e.g. censorship hearts) on reference photos are ignored automatically when building a profile.

## Project structure

```
comfyui-color-profile/
├── __init__.py          # node + server routes (preview, list, create)
├── color_core.py        # NumPy color/texture processing
├── make_profile.py      # CLI profile builder
├── profiles/            # profile JSON files
└── web/
    └── color_profile_match.js   # node UI (preview, profile creation)
```
