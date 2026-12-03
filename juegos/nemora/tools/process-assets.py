#!/usr/bin/env python3
"""Convierte el arte fuente de NÉMORA en assets ligeros con transparencia."""
from pathlib import Path
from PIL import Image, ImageFilter
import json

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "assets"
OUT = SRC / "runtime"
OUT.mkdir(parents=True, exist_ok=True)


def remove_magenta(image: Image.Image) -> Image.Image:
    """Chroma key suave. Conserva los tonos teal/naranja del personaje."""
    rgba = image.convert("RGBA")
    pixels = rgba.load()
    w, h = rgba.size
    for y in range(h):
        for x in range(w):
            r, g, b, a = pixels[x, y]
            # Distancia al magenta puro y diferencia respecto al verde.
            magenta = min(r, b) - g
            red_blue = abs(r - b)
            if magenta > 56 and red_blue < 125:
                pixels[x, y] = (r, g, b, 0)
            elif magenta > 25 and red_blue < 105:
                # Borde semitransparente para no dejar flecos rosados.
                alpha = max(0, min(255, int((56 - magenta) * 255 / 31)))
                neutral = min(r, b, g + 24)
                pixels[x, y] = (neutral, g, neutral, min(a, alpha))
    return rgba


def trim_fit(image: Image.Image, size=(256, 256), baseline=246, max_w=232, max_h=242):
    alpha = image.getchannel("A").point(lambda p: 0 if p < 42 else p)
    image.putalpha(alpha)
    bbox = alpha.point(lambda p: 255 if p > 72 else 0).getbbox()
    if not bbox:
        return Image.new("RGBA", size, (0, 0, 0, 0))
    sprite = image.crop(bbox)
    sprite.thumbnail((max_w, max_h), Image.Resampling.LANCZOS)
    # Ligera limpieza de alpha después del remuestreo.
    sprite.putalpha(sprite.getchannel("A").filter(ImageFilter.GaussianBlur(0.25)))
    canvas = Image.new("RGBA", size, (0, 0, 0, 0))
    x = (size[0] - sprite.width) // 2
    y = baseline - sprite.height
    canvas.alpha_composite(sprite, (x, max(0, y)))
    return canvas


# Fondos: se recortan a 16:9 y se comprimen para WebView/móvil.
for name in ("city", "cistern", "choir", "dawn"):
    source = Image.open(SRC / f"bg-{name}.png").convert("RGB")
    target_ratio = 16 / 9
    w, h = source.size
    ratio = w / h
    if ratio > target_ratio:
        new_w = int(h * target_ratio)
        left = (w - new_w) // 2
        source = source.crop((left, 0, left + new_w, h))
    else:
        new_h = int(w / target_ratio)
        top = (h - new_h) // 2
        source = source.crop((0, top, w, top + new_h))
    source = source.resize((1920, 1080), Image.Resampling.LANCZOS)
    source.save(OUT / f"bg-{name}.webp", "WEBP", quality=86, method=6)

# Hoja de animación normalizada. Las poses individuales tienen prioridad;
# si una pose aún no existe se usa una pose cercana como base del rig 2D.
pose_dir = SRC / "poses"
pose_files = sorted(pose_dir.glob("*.png")) if pose_dir.exists() else []
pose_sprites = [trim_fit(remove_magenta(Image.open(path))) for path in pose_files]
if not pose_sprites:
    raise SystemExit("No hay poses individuales en src/assets/poses")

def pose(index):
    return pose_sprites[min(index, len(pose_sprites) - 1)]

# Índices estables para el motor. El movimiento secundario se calcula en canvas.
frame_map = [
    pose(0), pose(1), pose(2), pose(0), pose(2), pose(2), pose(0), pose(2),
    pose(0), pose(0), pose(0), pose(0), pose(0), pose(0), pose(0), pose(1),
]
runtime_sheet = Image.new("RGBA", (1024, 1024), (0, 0, 0, 0))
frames = []
for index, sprite in enumerate(frame_map):
    x, y = (index % 4) * 256, (index // 4) * 256
    runtime_sheet.alpha_composite(sprite, (x, y))
    frames.append({"x": x, "y": y, "w": 256, "h": 256})
runtime_sheet.save(OUT / "iria-sheet.webp", "WEBP", lossless=True, method=6)

# El observador se recorta como sprite independiente.
watcher = remove_magenta(Image.open(SRC / "watcher.png"))
watcher = trim_fit(watcher, size=(384, 256), baseline=238, max_w=356, max_h=228)
watcher.save(OUT / "watcher.webp", "WEBP", lossless=True, method=6)

# Retrato para diálogos y pantalla de capítulos.
portrait = Image.open(SRC / "iria-reference.png").convert("RGBA")
portrait = remove_magenta(portrait)
alpha_box = portrait.getchannel("A").point(lambda p: 255 if p > 18 else 0).getbbox()
if alpha_box:
    portrait = portrait.crop(alpha_box)
portrait.thumbnail((512, 768), Image.Resampling.LANCZOS)
portrait.save(OUT / "iria-portrait.webp", "WEBP", lossless=True, method=6)

(OUT / "sprites.json").write_text(json.dumps({"frameSize": 256, "frames": frames}, indent=2))
print("Assets generados en", OUT)
for path in sorted(OUT.iterdir()):
    print(f"  {path.name}: {path.stat().st_size / 1024:.0f} KiB")
