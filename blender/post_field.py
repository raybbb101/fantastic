"""Post-processes blender/build/field_raw.exr into assets/field.jpg (dreamy grade).

  ../bvenv/bin/python blender/post_field.py [exposure]
"""
import os
import sys

import bpy
import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def aces(x):
    a, b, c, d, e = 2.51, 0.03, 2.43, 0.59, 0.14
    return np.clip((x * (a * x + b)) / (x * (c * x + d) + e), 0, 1)


def main():
    exposure = float(sys.argv[-1]) if sys.argv[-1].replace(".", "").replace("-", "").isdigit() else 0.0
    MODE = os.environ.get("FIELD_MODE", "")
    SKY = MODE in ("sky", "sunsky")
    img = bpy.data.images.load(os.path.join(HERE, "build", MODE + "_raw.exr" if SKY else "field_raw.exr"))
    w, h = img.size
    px = np.array(img.pixels[:], dtype=np.float32).reshape(h, w, 4)[::-1]
    rgb, mist = px[..., :3], np.clip(px[..., 3], 0, 1)
    # skip the sky in mist (it reads as 1) – haze only the ground/far meadow
    lum = rgb @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    rows = np.linspace(1, -1, h)[:, None]  # +1 top, -1 bottom
    sky_band = np.clip((rows - 0.0) / 0.25, 0, 1) * (mist > 0.999)
    # atmospheric haze tinted like the low sun (warm peach) mixed with lavender
    haze_col = np.array([1.0, 0.80, 0.70], np.float32) * np.median(lum[mist > 0.999]) * 0.9 if (mist > 0.999).any() else 0.5
    k = (mist ** 1.5 * 0.45)[..., None] * (1 - sky_band[..., None])
    rgb = rgb * (1 - k) + haze_col * k
    rgb *= 2 ** exposure
    # bloom: blurred highlights, wrapped horizontally for a seamless panorama
    hi = np.clip(rgb - 0.9, 0, None)
    pad = w // 8
    hi_w = np.concatenate([hi[:, -pad:], hi, hi[:, :pad]], 1)
    bloom = np.zeros_like(hi_w)
    for s, wgt in ((w / 512, 0.5), (w / 128, 0.35), (w / 40, 0.25)):
        bloom += gaussian_filter(hi_w, sigma=(s, s, 0)) * wgt
    bloom = bloom[:, pad:-pad]
    rgb = rgb + bloom * 0.9
    # dreamy grade: lifted pastel shadows, warm highlights
    out = aces(rgb * 0.85)
    out = out ** (1 / 2.2)
    lift = np.array([0.05, 0.035, 0.06], np.float32)
    out = lift + out * (1 - lift)
    warm = np.array([1.03, 1.0, 0.95], np.float32)
    out = np.clip(out * warm, 0, 1)
    sat = 1.08
    g = out.mean(-1, keepdims=True)
    out = np.clip(g + (out - g) * sat, 0, 1)
    im = Image.fromarray((out * 255 + 0.5).astype(np.uint8), "RGB")
    os.makedirs(os.path.join(ROOT, "assets"), exist_ok=True)
    p = os.path.join(ROOT, "assets", MODE + ".jpg" if SKY else "field.jpg")
    im.save(p, quality=86, optimize=True, progressive=True)
    if not SKY:
        im.resize((1024, 512), Image.LANCZOS).save(os.path.join(ROOT, "assets", "field_small.jpg"), quality=82)
    print("wrote", p, w, h, os.path.getsize(p) // 1024, "KB")


if __name__ == "__main__":
    main()
